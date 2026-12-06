"""Lectura y normalización de los archivos crudos descargados de fuentes oficiales."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "sources.yaml"
RAW_DIR = ROOT / "data" / "raw"

EXT_EXCEL = {".xlsx", ".xlsb", ".xls"}
EXTENSIONES = EXT_EXCEL | {".csv", ".zip"}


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


def _fila_encabezado(preview: pd.DataFrame, marcadores: list[str]) -> int:
    """Índice de la primera fila que contiene todos los marcadores (ya normalizados)."""
    for i, fila in preview.iterrows():
        valores = {normalizar_texto(v) for v in fila.dropna()}
        if all(m in valores for m in marcadores):
            return int(i)
    return -1


def _leer_tabla(fuente, nombre: str, marcadores: list[str]) -> pd.DataFrame:
    """Lee un CSV o Excel (ruta o buffer) ubicando la fila de encabezado."""
    ext = Path(nombre).suffix.lower()
    if ext == ".csv":
        if isinstance(fuente, (bytes, bytearray)):
            fuente = io.BytesIO(fuente)
        for encoding in ("utf-8", "latin-1"):
            try:
                if hasattr(fuente, "seek"):
                    fuente.seek(0)
                return pd.read_csv(fuente, sep=None, engine="python", encoding=encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError(f"No pude leer {nombre} ni en UTF-8 ni en Latin-1")

    if isinstance(fuente, (bytes, bytearray)):
        fuente = io.BytesIO(fuente)
    # Algunos años vienen repartidos en varias hojas (límite de filas de Excel):
    # se leen todas las hojas que contengan la tabla.
    libro = pd.ExcelFile(fuente, engine="calamine")
    partes = []
    for hoja in libro.sheet_names:
        preview = libro.parse(hoja, header=None, nrows=30)
        if preview.empty:
            continue
        fila = _fila_encabezado(preview, marcadores) if marcadores else 0
        if fila < 0:
            continue
        partes.append(libro.parse(hoja, header=fila))
    if not partes:
        raise ValueError(f"No encontré la fila de encabezado {marcadores} en {nombre}")
    return pd.concat(partes, ignore_index=True)


def leer_archivo(path: Path, marcadores: list[str] | None = None) -> pd.DataFrame:
    """Lee un archivo crudo. Los .zip se abren en memoria (sin descomprimir a disco)."""
    marcadores = marcadores or []
    if path.suffix.lower() != ".zip":
        return _leer_tabla(path, path.name, marcadores)
    partes = []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if Path(info.filename).suffix.lower() in EXT_EXCEL | {".csv"}:
                partes.append(_leer_tabla(z.read(info), info.filename, marcadores))
    if not partes:
        raise ValueError(f"{path.name} no contiene archivos de datos")
    return pd.concat(partes, ignore_index=True)


def listar_archivos(config: dict, raw_dir: Path = RAW_DIR) -> list[Path]:
    patron = config["patron_nombre"]
    return sorted(
        p
        for p in raw_dir.iterdir()
        if p.is_file() and p.suffix.lower() in EXTENSIONES and patron in normalizar_texto(p.stem)
    )


def leer_fuente(fuente: str = "volumen_credito", raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Lee y concatena todos los archivos crudos de una fuente."""
    config = cargar_config(fuente)
    archivos = listar_archivos(config, raw_dir)
    if not archivos:
        raise FileNotFoundError(
            f"No hay archivos que contengan '{config['patron_nombre']}' en {raw_dir}. "
            "Revisa data/README.md para saber cómo descargarlos."
        )
    marcadores = config.get("marcadores_encabezado", [])
    partes = []
    for path in archivos:
        print(f"Leyendo {path.name} ...")
        df = mapear_columnas(leer_archivo(path, marcadores), config["columnas"])
        df["archivo_origen"] = path.name
        partes.append(df)
    return pd.concat(partes, ignore_index=True)
