# Argentina SUBE Pipeline

Pipeline batch reproducible para la ingesta, perfilado de calidad y estandarización del dataset público de transacciones diarias de transporte público **SUBE** ([datos.gob.ar](https://datos.gob.ar/)).

El proyecto está construido con un enfoque **data-first** e **idempotente**, priorizando contratos explícitos de esquema, compresión columnar y reproducibilidad total mediante `uv` y Docker.

---

## Arquitectura actual (Fase 1 — Ingesta local contenedorizada)

```text
datos.gob.ar (CSV crudo, 68 MB)
        │
        ▼
src/profile_duckdb.py   ──► Auditoría de esquema, nulos, rangos y valores centinela
        │
        ▼
src/ingest.py (Docker)  ──► Contrato explícito de tipos + estandarización + validación
        │
        ▼
data/processed/anio=YYYY/sube_YYYY.parquet (Parquet + ZSTD, 2.1 MB)
```

---

## Evidencia de ingeniería y hallazgos de calidad de datos (`2026`)

El perfilado sobre el archivo real `dat-ab-usos-2026.csv` (`2026-01-01` a `2026-12-27`) guió el diseño del pipeline antes de aprovisionar infraestructura cloud:

| Métrica / Validación | Resultado observado |
| :--- | :--- |
| **Filas procesadas** | `599,751` registros |
| **Total de viajes (`SUM(cantidad)`)** | `3,471,885,784` viajes |
| **Peso CSV crudo vs. Parquet (ZSTD)** | `68 MB` → `2.1 MB` (**~97% de reducción**, >32x más liviano) |
| **Idempotencia verificada** | Re-ejecuciones consecutivas producen exactamente `599,751` filas sin duplicados |
| **Registros preliminares (`DATO_PRELIMINAR = 'SI'`)** | `44,784` filas |
| **Nulos en `CANTIDAD` / valores negativos** | `0` nulos / `0` negativos (`19` registros en `0`, máx. `406,537`) |

### Decisiones técnicas clave

1. **Contrato de esquema explícito frente a inferencia automática:**
   Durante el perfilado inicial, la inferencia automática de DuckDB (`sample_size=20480`) clasificó `DATO_PRELIMINAR` como `BOOLEAN` porque los primeros registros de enero solo contenían `"NO"`, fallando en la línea `45,998` (`2026-02-01`) al encontrar `"SI"`. Se fijó el esquema completo de las 10 columnas en `read_csv`, forzando `LINEA` como `VARCHAR` (mezcla valores como `"1"`, `"2B"` y `"CABA_LINEA_99"`) y convirtiendo explícitamente `AMBA` y `DATO_PRELIMINAR` a `BOOLEAN` (`es_amba`, `es_dato_preliminar`).
2. **Idempotencia justificada por el dominio:**
   Al existir `44,784` filas marcadas como datos preliminares sujetos a ajustes retroactivos en el portal oficial, la carga sobrescribe de forma atómica la partición anual completa (`anio=YYYY/sube_YYYY.parquet`).
3. **Preservación fiel en la capa cruda (Raw → Processed):**
   Se detectó un `0.42%` (`2,527` filas) de valores `NULL` en `JURISDICCION`, `PROVINCIA` y `MUNICIPIO` —coincidente exactamente con las `2,527` filas de `TIPO_TRANSPORTE = 'SUBTE'`— además del valor centinela `"SD"` en `MUNICIPIO`. Estas imputaciones de negocio se difieren deliberadamente a la capa de modelado analítico (dbt) para no alterar el dato fuente en ingesta.
4. **Optimización de Docker y `uv`:**
   * Separación de dependencias de producción (`duckdb`, `pyarrow`, `requests`, `click`) y desarrollo (`--dev jupyter`).
   * Ordenamiento del `Dockerfile` copiando `pyproject.toml`, `.python-version` y `uv.lock` antes de `src/` para preservar la caché de capas con `uv sync --locked --no-dev --no-install-project`.
   * Ejecución con `--user "$(id -u):$(id -g)"` para evitar archivos propiedad de `root` en volúmenes montados en Linux.

---

## Estructura del repositorio

```text
argentina-sube-pipeline/
├── src/
│   ├── profile_duckdb.py    # Perfilado exploratorio de esquema, nulos y rangos con DuckDB
│   └── ingest.py            # CLI (click) de ingesta idempotente CSV -> Parquet (ZSTD)
├── Dockerfile               # Imagen reproducible con Python 3.13-slim y uv
├── .dockerignore
├── .gitignore               # Excluye .venv/, data/, *.csv, *.parquet, estado Terraform y llaves
├── .python-version
├── pyproject.toml
├── README.md
└── uv.lock
```

---

## Cómo ejecutarlo

### Requisitos previos
* [Docker](https://docs.docker.com/get-docker/) (recomendado) o [uv](https://docs.astral.sh/uv/) + Python 3.13.
* Descargar el CSV anual desde [datos.gob.ar](https://datos.gob.ar/) en `data/raw/dat-ab-usos-2026.csv` (o pasar la URL directa con `--url`).

### 1. Ejecución con Docker (reproducible)

```bash
# Construir imagen
docker build -t sube-ingest:v1 .

# Ejecutar ingesta desde CSV local montando ./data (mantiene permisos de usuario en Linux)
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  -v "$(pwd)/data:/app/data" \
  sube-ingest:v1 \
  --year 2026 \
  --input-csv data/raw/dat-ab-usos-2026.csv
```

*(También admite descarga directa pasando `--url "<URL_DIRECTA_CSV>"` en lugar de `--input-csv`.)*

### 2. Ejecución local con `uv`

```bash
# Sincronizar dependencias exactas del lockfile
uv sync --locked

# Perfilado de calidad
uv run python src/profile_duckdb.py

# Ingesta idempotente a Parquet
uv run python src/ingest.py --year 2026 --input-csv data/raw/dat-ab-usos-2026.csv
```

---

## Roadmap

- [x] **Fase 1:** Setup reproducible (`uv`, higiene de Git), perfilado de calidad con DuckDB, ingesta idempotente a Parquet (ZSTD) y contenedorización con Docker.
- [ ] **Fase 2:** Infraestructura como Código en GCP con Terraform (bucket GCS con *lifecycle policy* + dataset en BigQuery) y carga al Data Lake.
- [ ] **Fase 3:** Orquestación batch, modelado analítico en dbt (tests de calidad e imputación de dimensiones como `SUBTE` y `"SD"`) y capa de consumo.