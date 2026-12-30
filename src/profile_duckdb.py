from pathlib import Path
import duckdb

CSV_PATH = Path("data/raw/dat-ab-usos-2026.csv")

con = duckdb.connect()
csv_expr = f"""read_csv(
    '{CSV_PATH.as_posix()}',
    header=true,
    delim=',',
    quote='"',
    sample_size=-1,
    types={{
        'LINEA': 'VARCHAR',
        'AMBA': 'VARCHAR',
        'DATO_PRELIMINAR': 'VARCHAR'
    }}
)"""

print("=== 1. Esquema, rangos y nulos (resumen compacto) ===")
con.sql(f"""
    SELECT
        column_name,
        column_type,
        min,
        max,
        approx_unique,
        count,
        null_percentage
    FROM (SUMMARIZE SELECT * FROM {csv_expr})
""").show(max_width=140)

print("=== 2. Valores distintos en banderas y tipo de transporte ===")
for col in ["AMBA", "TIPO_TRANSPORTE", "JURISDICCION", "DATO_PRELIMINAR"]:
    print(f"\n-- {col} --")
    con.sql(f"""
        SELECT {col}, COUNT(*) AS filas
        FROM {csv_expr}
        GROUP BY {col}
        ORDER BY filas DESC
    """).show()

print("=== 3. Chequeo de calidad en CANTIDAD ===")
con.sql(f"""
    SELECT
        COUNT(*) AS total_filas,
        COUNT(*) FILTER (WHERE CANTIDAD IS NULL) AS nulos,
        COUNT(*) FILTER (WHERE CANTIDAD <= 0) AS cero_o_negativos,
        SUM(CANTIDAD) AS total_viajes
    FROM {csv_expr}
""").show()