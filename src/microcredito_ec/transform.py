"""Limpieza de tipos y carga a DuckDB / Parquet."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from .ingest import ROOT, leer_fuente, normalizar_texto

PROCESSED_DIR = ROOT / "data" / "processed"
DB_PATH = PROCESSED_DIR / "microcredito.duckdb"


def _a_numero(serie: pd.Series) -> pd.Series:
    """Convierte montos con formato '1.234,56' o '1,234.56' a float."""
    if pd.api.types.is_numeric_dtype(serie):
        return serie.astype(float)
    texto = serie.astype(str).str.replace(r"[^\d,.\-]", "", regex=True)
    coma_decimal = texto.str.contains(r",\d{1,2}$")
    texto = texto.where(
        ~coma_decimal,
        texto.str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
    )
    texto = texto.where(coma_decimal, texto.str.replace(",", "", regex=False))
    return pd.to_numeric(texto, errors="coerce")


def limpiar_volumen_credito(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce", dayfirst=True)
    df["periodo"] = df["fecha"].dt.to_period("M").dt.to_timestamp()
    df["monto"] = _a_numero(df["monto"])
    if "operaciones" in df:
        df["operaciones"] = _a_numero(df["operaciones"]).astype("Int64")

    for col in ("entidad", "tipo_credito", "provincia", "sector_economico"):
        if col in df:
            df[col] = df[col].astype(str).str.strip().str.upper()

    clave = df["tipo_credito"].map(normalizar_texto)
    df["es_microcredito"] = clave.str.contains("micro")
    df["es_productivo_pyme"] = clave.str.contains("pymes|pyme") | (
        clave.str.contains("productivo") & clave.str.contains("empresarial")
    )

    descartadas = df["fecha"].isna() | df["monto"].isna()
    if descartadas.any():
        print(f"Aviso: descarto {int(descartadas.sum())} filas sin fecha o monto válidos")
    return df.loc[~descartadas].reset_index(drop=True)


def construir(raw_dir: Path | None = None, db_path: Path = DB_PATH) -> Path:
    """Pipeline completo: crudo -> limpio -> DuckDB + Parquet."""
    kwargs = {"raw_dir": raw_dir} if raw_dir else {}
    df = limpiar_volumen_credito(leer_fuente("volumen_credito", **kwargs))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as con:
        con.register("df", df)
        con.execute("CREATE OR REPLACE TABLE volumen_credito AS SELECT * FROM df")
        parquet = db_path.with_name("volumen_credito.parquet")
        con.execute(f"COPY volumen_credito TO '{parquet}' (FORMAT PARQUET)")
    print(f"OK: {len(df):,} filas -> {db_path.name} y volumen_credito.parquet")
    return db_path


if __name__ == "__main__":
    construir()
