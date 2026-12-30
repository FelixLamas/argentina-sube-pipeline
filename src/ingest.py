from pathlib import Path
import click
import duckdb
import requests


def download_csv(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with dest.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)


@click.command()
@click.option("--year", required=True, type=int, help="Año del dataset SUBE (ej. 2026).")
@click.option("--url", default=None, type=str, help="URL directa del CSV en datos.gob.ar.")
@click.option(
    "--input-csv",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Ruta a un CSV local ya descargado (omite la descarga).",
)
@click.option(
    "--output-dir",
    default="data",
    type=click.Path(path_type=Path),
    help="Directorio base donde se guardan raw/ y processed/.",
)
def main(year: int, url: str | None, input_csv: Path | None, output_dir: Path) -> None:
    if not url and not input_csv:
        raise click.UsageError("Debés especificar --url o --input-csv.")

    if input_csv is not None:
        raw_csv = input_csv
        click.echo(f"[1/3] Usando CSV local: {raw_csv}")
    else:
        raw_csv = output_dir / "raw" / f"dat-ab-usos-{year}.csv"
        click.echo(f"[1/3] Descargando CSV de {year} desde {url}...")
        download_csv(url, raw_csv)

    out_dir = output_dir / "processed" / f"anio={year}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_parquet = out_dir / f"sube_{year}.parquet"

    click.echo("[2/3] Validando esquema y escribiendo Parquet (ZSTD)...")
    con = duckdb.connect()

    query = f"""
        COPY (
            SELECT
                DIA_TRANSPORTE AS fecha,
                EXTRACT(YEAR FROM DIA_TRANSPORTE)::INTEGER AS anio,
                EXTRACT(MONTH FROM DIA_TRANSPORTE)::INTEGER AS mes,
                TRIM(NOMBRE_EMPRESA) AS nombre_empresa,
                TRIM(LINEA) AS linea,
                (UPPER(TRIM(AMBA)) = 'SI') AS es_amba,
                TRIM(TIPO_TRANSPORTE) AS tipo_transporte,
                TRIM(JURISDICCION) AS jurisdiccion,
                TRIM(PROVINCIA) AS provincia,
                TRIM(MUNICIPIO) AS municipio,
                CANTIDAD AS cantidad,
                (UPPER(TRIM(DATO_PRELIMINAR)) = 'SI') AS es_dato_preliminar
            FROM read_csv(
                '{raw_csv.as_posix()}',
                header=true,
                delim=',',
                quote='"',
                columns={{
                    'DIA_TRANSPORTE': 'DATE',
                    'NOMBRE_EMPRESA': 'VARCHAR',
                    'LINEA': 'VARCHAR',
                    'AMBA': 'VARCHAR',
                    'TIPO_TRANSPORTE': 'VARCHAR',
                    'JURISDICCION': 'VARCHAR',
                    'PROVINCIA': 'VARCHAR',
                    'MUNICIPIO': 'VARCHAR',
                    'CANTIDAD': 'BIGINT',
                    'DATO_PRELIMINAR': 'VARCHAR'
                }}
            )
            WHERE DIA_TRANSPORTE IS NOT NULL
        ) TO '{out_parquet.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);
    """
    con.execute(query)

    rows, total_viajes = con.execute(
        f"SELECT COUNT(*), SUM(cantidad) FROM read_parquet('{out_parquet.as_posix()}')"
    ).fetchone()

    if rows == 0:
        raise RuntimeError("El archivo Parquet resultó vacío (0 filas).")

    click.echo(f"[3/3] OK -> {out_parquet} | {rows:,} filas | {total_viajes:,} viajes.")


if __name__ == "__main__":
    main()