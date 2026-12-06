"""Limpieza de tipos y carga a DuckDB / Parquet."""

from __future__ import annotations

import unicodedata
from pathlib import Path

import duckdb
import pandas as pd
import yaml

from .ingest import CONFIG_PATH, ROOT, leer_fuente, normalizar_texto

PROCESSED_DIR = ROOT / "data" / "processed"
DB_PATH = PROCESSED_DIR / "microcredito.duckdb"

COLUMNAS_TEXTO = (
    "subsistema", "entidad", "tipo_credito", "tipo_operacion", "estado_operacion",
    "provincia", "canton", "sector", "subsector", "actividad",
)  # fmt: skip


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


def _sin_tildes(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def _segmento(tipo_credito: pd.Series) -> pd.Series:
    """Agrupa los tipos de crédito oficiales en segmentos de análisis."""
    clave = tipo_credito.map(normalizar_texto)
    return (
        pd.Series(pd.NA, index=tipo_credito.index, dtype="string")
        .mask(clave.str.contains("micro"), "MICROCREDITO")
        .mask(clave.str.contains("pyme"), "PRODUCTIVO PYMES")
        .mask(clave.str.contains("empresarial|corporativo"), "PRODUCTIVO EMPRESARIAL Y CORPORATIVO")
        .mask(clave.str.contains("consumo"), "CONSUMO")
        .fillna("OTROS")
    )


def limpiar_volumen_credito(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if not pd.api.types.is_datetime64_any_dtype(df["fecha"]):
        df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce", dayfirst=True)
    df["periodo"] = df["fecha"].dt.to_period("M").dt.to_timestamp()
    df["monto"] = _a_numero(df["monto"])
    if "operaciones" in df:
        df["operaciones"] = _a_numero(df["operaciones"]).astype("Int64")

    for col in COLUMNAS_TEXTO:
        if col in df:
            df[col] = df[col].astype("string").str.strip().str.upper()
    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if "entidad" in df:
        df["entidad"] = df["entidad"].replace(config.get("entidades", {}))
    if "provincia" in df:
        # Años antiguos usan "DEL GUAYAS", "DE PICHINCHA" y a veces tildes; se unifican.
        df["provincia"] = (
            df["provincia"]
            .map(_sin_tildes, na_action="ignore")
            .str.replace(r"^(DEL|DE)\s+", "", regex=True)
            .replace(config.get("provincias", {}))
        )
        df["es_costa"] = df["provincia"].isin(config.get("costa", []))

    df["segmento"] = _segmento(df["tipo_credito"])
    df["es_microcredito"] = df["segmento"].eq("MICROCREDITO")
    # Desembolso efectivo: excluye contingentes y factoring cuando el archivo los distingue.
    if "tipo_operacion" in df:
        df["es_desembolso"] = df["tipo_operacion"].isna() | df["tipo_operacion"].eq("CREDITO")
    else:
        df["es_desembolso"] = True
    if "estado_operacion" in df:
        df["es_reprogramada"] = df["estado_operacion"].isin(["REESTRUCTURADA", "REFINANCIADA"])
    else:
        df["es_reprogramada"] = False

    descartadas = df["fecha"].isna() | df["monto"].isna()
    if descartadas.any():
        print(f"Aviso: descarto {int(descartadas.sum())} filas sin fecha o monto válidos")
    df = df.loc[~descartadas]

    repetidos = df.groupby("periodo")["archivo_origen"].nunique()
    if (repetidos > 1).any():
        print(
            f"Aviso: meses presentes en más de un archivo: {list(repetidos[repetidos > 1].index)}"
        )
    return df.reset_index(drop=True)


def construir(raw_dir: Path | None = None, db_path: Path = DB_PATH) -> Path:
    """Pipeline completo: crudo -> limpio -> DuckDB + Parquet.

    Crea la tabla `volumen_credito` (todo) y la vista `credito` (solo desembolsos),
    que es la base de todos los indicadores.
    """
    kwargs = {"raw_dir": raw_dir} if raw_dir else {}
    df = limpiar_volumen_credito(leer_fuente("volumen_credito", **kwargs))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as con:
        con.register("df", df)
        con.execute("CREATE OR REPLACE TABLE volumen_credito AS SELECT * FROM df")
        con.execute(
            "CREATE OR REPLACE VIEW credito AS SELECT * FROM volumen_credito WHERE es_desembolso"
        )
        parquet = db_path.with_name("volumen_credito.parquet")
        con.execute(f"COPY volumen_credito TO '{parquet.as_posix()}' (FORMAT PARQUET)")
    meses = df["periodo"].nunique()
    print(f"OK: {len(df):,} filas, {meses} meses -> {db_path.name} y volumen_credito.parquet")
    return db_path


if __name__ == "__main__":
    construir()
