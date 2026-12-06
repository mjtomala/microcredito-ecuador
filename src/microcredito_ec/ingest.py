"""Lectura y normalización de los archivos crudos descargados de fuentes oficiales."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "sources.yaml"
RAW_DIR = ROOT / "data" / "raw"

EXTENSIONES = {".csv", ".xlsx", ".xls"}


def normalizar_texto(valor: str) -> str:
    """'Tipo de Crédito ' -> 'tipo_de_credito'."""
    sin_tildes = unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode()
    limpio = re.sub(r"[^a-z0-9]+", "_", sin_tildes.strip().lower())
    return limpio.strip("_")


def cargar_config(fuente: str, path: Path = CONFIG_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if fuente not in config:
        raise KeyError(f"La fuente '{fuente}' no está en {path.name}")
    return config[fuente]


def mapear_columnas(df: pd.DataFrame, columnas: dict) -> pd.DataFrame:
    """Renombra las columnas del archivo a los nombres canónicos del config."""
    df = df.rename(columns={c: normalizar_texto(c) for c in df.columns})
    renombres, faltantes = {}, []
    for canonica, spec in columnas.items():
        encontrada = next((a for a in spec["alias"] if a in df.columns), None)
        if encontrada:
            renombres[encontrada] = canonica
        elif spec.get("requerida"):
            faltantes.append(canonica)
    if faltantes:
        raise ValueError(
            f"No encontré las columnas requeridas {faltantes}. "
            f"Columnas del archivo: {list(df.columns)}. "
            "Agrega el nombre real como alias en config/sources.yaml."
        )
    return df[list(renombres)].rename(columns=renombres)


def leer_archivo(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        for encoding in ("utf-8", "latin-1"):
            try:
                return pd.read_csv(path, sep=None, engine="python", encoding=encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError(f"No pude leer {path.name} ni en UTF-8 ni en Latin-1")
    return pd.read_excel(path)


def leer_fuente(fuente: str = "volumen_credito", raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Lee y concatena todos los archivos crudos de una fuente."""
    config = cargar_config(fuente)
    archivos = sorted(
        p for p in raw_dir.glob(config["patron_archivos"]) if p.suffix.lower() in EXTENSIONES
    )
    if not archivos:
        raise FileNotFoundError(
            f"No hay archivos '{config['patron_archivos']}' en {raw_dir}. "
            "Revisa data/README.md para saber cómo descargarlos."
        )
    partes = []
    for path in archivos:
        df = mapear_columnas(leer_archivo(path), config["columnas"])
        df["archivo_origen"] = path.name
        partes.append(df)
    return pd.concat(partes, ignore_index=True)
