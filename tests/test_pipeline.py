"""Tests del pipeline con un archivo SINTÉTICO (entidades ficticias, montos aleatorios).

El fixture solo sirve para probar el código: no representa el mercado real.
"""

import io
import shutil
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from microcredito_ec import metrics
from microcredito_ec.ingest import leer_archivo, mapear_columnas, normalizar_texto
from microcredito_ec.transform import _a_numero, construir

FIXTURE = Path(__file__).parent / "fixtures" / "volumen_de_credito_sintetico.csv"


def test_normalizar_texto():
    assert normalizar_texto(" Tipo de Crédito ") == "tipo_de_credito"
    assert normalizar_texto("NÚMERO DE OPERACIONES") == "numero_de_operaciones"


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


def test_lee_excel_dentro_de_zip_con_titulo_encima(tmp_path):
    """Imita el formato SB: título en las primeras filas y encabezado más abajo."""
    buffer = io.BytesIO()
    cuerpo = pd.DataFrame({"FECHA": ["2025-01-31"], "ENTIDAD": ["BANCO X"], "MONTO": [10]})
    with pd.ExcelWriter(buffer, engine="openpyxl") as w:
        pd.DataFrame([["SERIE MENSUAL"], ["(en dólares)"]]).to_excel(w, index=False, header=False)
        cuerpo.to_excel(w, index=False, startrow=4)
    zip_path = tmp_path / "Reporte volumen de crédito 2025.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("REPORTE 2025.xlsx", buffer.getvalue())
    df = leer_archivo(zip_path, ["fecha", "entidad"])
    assert list(df.columns) == ["FECHA", "ENTIDAD", "MONTO"]
    assert df["ENTIDAD"].iloc[0] == "BANCO X"


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw")
    shutil.copy(FIXTURE, raw / FIXTURE.name)
    return construir(raw_dir=raw, db_path=tmp_path_factory.mktemp("proc") / "test.duckdb")


def test_excluye_contingentes(db):
    total = metrics.resumen_anual_por_segmento(db)["monto"].sum()
    crudo = pd.read_csv(FIXTURE, sep=";")
    esperado = crudo.loc[crudo["TIPO DE OPERACION"] == "CREDITO", "MONTO OTORGADO"].sum()
    assert total == pytest.approx(esperado)


def test_participacion_en_rango(db):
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


def test_reprogramacion_en_rango(db):
    rep = metrics.reprogramacion_mensual(db)
    assert rep["part_reprogramada"].between(0, 1).all()
    assert metrics.ultimo_mes(db) == 12


def test_regresor_nino_solo_calentamiento():
    """El regresor ignora el enfriamiento y promedia 3 meses."""
    from microcredito_ec import pronostico as p

    anom = pd.Series([-1.0, 2.0, 4.0, 3.0], index=pd.date_range("2026-01-01", periods=4, freq="MS"))
    x = p.regresor(anom)
    assert pd.isna(x.iloc[1])
    assert x.iloc[2] == pytest.approx((0 + 2 + 4) / 3)
    assert x.iloc[3] == pytest.approx((2 + 4 + 3) / 3)


def test_trayectorias_completas_y_ordenadas():
    """Cada trayectoria cubre dic 2026 - jun 2027 y la persistente es la más caliente."""
    from microcredito_ec import pronostico as p

    for t in p.TRAYECTORIAS.values():
        assert len(t["valores"]) == len(p.MESES_TRAYECTORIA)
    tray = {k: sum(v["valores"]) for k, v in p.TRAYECTORIAS.items()}
    assert tray["persistente"] > tray["central"] > tray["rapido"]
    anom = p.anomalia_con_trayectoria("central")
    assert anom.index.is_monotonic_increasing and not anom.index.duplicated().any()
    assert anom["2027-02-01"] == p.TRAYECTORIAS["central"]["valores"][2]
    assert (p.anomalia_con_trayectoria(None)["2026-12-01":] == 0).all()
