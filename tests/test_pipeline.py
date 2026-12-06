"""Tests del pipeline con un archivo SINTÉTICO (entidades ficticias, montos aleatorios).

El fixture solo sirve para probar el código: no representa el mercado real.
"""

import shutil
from pathlib import Path

import pandas as pd
import pytest

from microcredito_ec import metrics
from microcredito_ec.ingest import mapear_columnas, normalizar_texto
from microcredito_ec.transform import _a_numero, construir

FIXTURE = Path(__file__).parent / "fixtures" / "volumen_credito_sintetico.csv"


def test_normalizar_texto():
    assert normalizar_texto(" Tipo de Crédito ") == "tipo_de_credito"
    assert normalizar_texto("Número de Operaciones") == "numero_de_operaciones"


def test_mapear_columnas_falla_con_mensaje_util():
    df = pd.DataFrame({"otra": [1]})
    spec = {"monto": {"requerida": True, "alias": ["monto"]}}
    with pytest.raises(ValueError, match="sources.yaml"):
        mapear_columnas(df, spec)


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("$ 2500", 2500.0),
        ("1.000.000,00", 1_000_000.0),
    ],
)
def test_a_numero(texto, esperado):
    assert _a_numero(pd.Series([texto])).iloc[0] == pytest.approx(esperado)


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw")
    shutil.copy(FIXTURE, raw / FIXTURE.name)
    return construir(raw_dir=raw, db_path=tmp_path_factory.mktemp("proc") / "test.duckdb")


def test_pipeline_marca_microcredito(db):
    part = metrics.participacion_microcredito(db)
    assert len(part) == 24
    assert part["participacion_micro"].between(0, 1).all()


def test_cuotas_suman_uno(db):
    ranking = metrics.ranking_entidades_micro(db, anio=2025)
    assert ranking["cuota"].sum() == pytest.approx(1.0)


def test_hhi_en_rango(db):
    hhi = metrics.concentracion_hhi(db)
    assert hhi["hhi"].between(10_000 / hhi["entidades"].max() - 1, 10_000).all()


def test_interanual_solo_desde_segundo_anio(db):
    yoy = metrics.crecimiento_interanual(db)
    assert yoy.loc[yoy["periodo"].dt.year == 2024, "var_interanual"].isna().all()
    assert yoy.loc[yoy["periodo"].dt.year == 2025, "var_interanual"].notna().all()
