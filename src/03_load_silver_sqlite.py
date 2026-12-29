from pathlib import Path
import sqlite3
import pandas as pd

BOOL_COLS = ("is_exact_match", "has_unit_price", "same_ean_as_ref")
INSERT_COLS = [
    "ingested_at_utc",
    "item_order",
    "query",
    "ref_ean",
    "retailer",
    "retailer_norm",
    "offer_name",
    "brand",
    "ean",
    "format",
    "volume_total",
    "unit_size_value",
    "unit_size_unit",
    "price_eur",
    "eur_per_unit",
    "comparison_unit",
    "match_type",
    "is_exact_match",
    "has_unit_price",
    "same_ean_as_ref",
    "source_url",
]


def _find_repo_root() -> Path:
    base = Path.cwd()
    return next(
        (p for p in [base, *base.parents] if (p / "data/silver/superfudis").exists()),
        base / "MasterEvolve" if (base / "MasterEvolve/data/silver/superfudis").exists() else base,
    )


def _exec_sql_file(conn: sqlite3.Connection, sql_path: Path) -> None:
    conn.executescript(sql_path.read_text(encoding="utf-8"))


def load_silver_and_build_gold(
    silver_csv: Path,
    db_path: Path,
    sql_dir: Path,
) -> None:
    df = pd.read_csv(silver_csv)
    missing_cols = set(INSERT_COLS) - set(df.columns)
    if missing_cols:
        raise ValueError(f"Faltan columnas en Silver CSV: {sorted(missing_cols)}")

    df = df[INSERT_COLS].copy()
    # En 03_load_silver_sqlite.py: casteo seguro de flags y manejo explícito de transacción
    for col in BOOL_COLS:
        df[col] = pd.to_numeric(df[col], errors="raise").fillna(0).astype(int)

    # Normalizar NaN a None para inserción limpia en SQLite
    records = [
        tuple(None if pd.isna(v) else v for v in row)
        for row in df.itertuples(index=False, name=None)
    ]

    db_path.parent.mkdir(parents=True, exist_ok=True)
    placeholders = ", ".join(["?"] * len(INSERT_COLS))
    update_cols = [c for c in INSERT_COLS if c not in ("ingested_at_utc", "query", "retailer_norm")]
    update_clause = ", ".join(f"{c} = excluded.{c}" for c in update_cols)

    sql_upsert = (
        f"INSERT INTO silver_offers ({', '.join(INSERT_COLS)}) VALUES ({placeholders}) "
        f"ON CONFLICT (ingested_at_utc, query, retailer_norm) DO UPDATE SET {update_clause}"
    )

    with sqlite3.connect(db_path) as conn:
        _exec_sql_file(conn, sql_dir / "01_crear_tablas.sql")
        conn.executemany(sql_upsert, records)
        _exec_sql_file(conn, sql_dir / "02_generar_gold.sql")
        conn.commit()


if __name__ == "__main__":
    root = _find_repo_root()
    silver_csv = root / "data/silver/superfudis/superfudis_offers_20261207T183703Z_base.csv"
    db_path = root / "data/gold/ahorrando.sqlite"
    sql_dir = root / "sql/sqlite"

    load_silver_and_build_gold(silver_csv, db_path, sql_dir)
    print(f"SQLite actualizada en: {db_path}")