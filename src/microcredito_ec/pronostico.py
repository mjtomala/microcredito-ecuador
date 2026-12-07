"""Pronóstico de colocación de microcrédito con El Niño 2026-27 medido por la temperatura del mar.

Metodología (detalle en notebooks/02_pronostico_nino.ipynb):

1. Índice: anomalía mensual de temperatura superficial del mar en la región Niño 1+2
   (frente a Ecuador y Perú), NOAA CPC. Se usa el promedio móvil de 3 meses de su parte
   positiva (solo calentamiento), en °C.
2. Modelo: SARIMAX(1,1,1)(0,1,1)12 sobre el log del monto mensual de microcrédito
   desembolsado, con el índice como regresor y dummies de COVID y de la transición
   BNF -> BanEcuador. El coeficiente del índice es el efecto % por cada +1 °C.
3. Validación del efecto con el propio evento: modelo entrenado hasta mayo 2026 y
   comparado con lo ocurrido de junio a octubre 2026.
4. Escenarios: trayectorias del índice dic 2026 - jun 2027 según los comunicados del ENFEN,
   combinadas con la elasticidad estimada por el modelo o la observada en 2026.
5. Por entidad: cuota de los últimos 12 meses, con un efecto por °C que depende de su
   exposición a la Costa (la Costa resiste más que el resto del país).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.tsa.statespace.sarimax import SARIMAX

from .ingest import ROOT
from .transform import DB_PATH

INDICE_PATH = ROOT / "data" / "external" / "noaa_sstoi_anomalias.csv"
ORDEN = (1, 1, 1)
ORDEN_ESTACIONAL = (0, 1, 1, 12)
HORIZONTE = "2027-06-01"

# Anomalía Niño 1+2 (°C) prevista por mes. Categorías ENFEN (ICEN): extraordinario > 3,0;
# fuerte 1,7-3,0; moderado 1,0-1,7. Comunicado ENFEN N° 21-2026 (30 nov 2026): magnitud
# extraordinaria hasta febrero 2027, fuerte hasta mayo y debilitamiento hasta julio.
TRAYECTORIAS = {
    "central": {
        "nombre": "ENFEN (central)",
        "descripcion": "Extraordinario hasta febrero, fuerte hasta mayo, se debilita en junio.",
        "valores": [5.4, 4.8, 4.0, 3.0, 2.4, 1.9, 1.3],
    },
    "persistente": {
        "nombre": "Persistente",
        "descripcion": "El calentamiento cede más lento: sigue sobre +3 °C hasta abril.",
        "valores": [5.8, 5.6, 5.2, 4.5, 3.6, 2.8, 2.0],
    },
    "rapido": {
        "nombre": "Declive rápido",
        "descripcion": "El mar se enfría antes: baja de +3 °C en febrero y casi normal en junio.",
        "valores": [5.0, 3.8, 2.8, 2.0, 1.4, 0.9, 0.5],
    },
}
MESES_TRAYECTORIA = pd.date_range("2026-12-01", "2027-06-01", freq="MS")

# Elasticidad observada durante el propio evento (ago-oct 2026), calculada en el notebook 02
# con un modelo entrenado hasta mayo 2026. Se usa como cota menos severa.
ELASTICIDAD_OBSERVADA = -0.022


@dataclass(frozen=True)
class Escenario:
    clave: str
    nombre: str
    descripcion: str
    trayectoria: str | None  # None = contrafactual sin El Niño desde dic 2026
    elasticidad: str  # "modelo" u "observada"


ESCENARIOS = [
    Escenario("sin_nino", "Sin El Niño", "Contrafactual: el mar vuelve a lo normal desde "
              "diciembre. Sirve para medir el efecto.", None, "modelo"),
    Escenario("central_obs", "ENFEN · efecto observado", "Trayectoria central del ENFEN con "
              "el efecto por °C visto en ago-oct 2026 (−2,2 % por °C).", "central", "observada"),
    Escenario("central", "ENFEN · efecto del modelo", "Trayectoria central del ENFEN con el "
              "efecto estimado por el modelo 2015-2026.", "central", "modelo"),
    Escenario("persistente", "Persistente · efecto del modelo", "El calentamiento dura más; "
              "efecto del modelo.", "persistente", "modelo"),
]  # fmt: skip


def _query(sql: str, db_path: Path) -> pd.DataFrame:
    with duckdb.connect(str(db_path), read_only=True) as con:
        return con.execute(sql).df()


def serie_nacional(db_path: Path = DB_PATH) -> pd.Series:
    """Monto mensual de microcrédito desembolsado (USD), todas las entidades."""
    df = _query(
        "SELECT periodo, SUM(monto) AS monto FROM credito WHERE es_microcredito "
        "GROUP BY 1 ORDER BY 1",
        db_path,
    )
    serie = df.set_index("periodo")["monto"]
    serie.index = pd.DatetimeIndex(serie.index, freq="MS")
    return serie


def cargar_indice(path: Path = INDICE_PATH) -> pd.DataFrame:
    """Anomalías mensuales NOAA (°C): Niño 1+2 y Niño 3.4."""
    df = pd.read_csv(path, comment="#")
    df.index = pd.DatetimeIndex(
        pd.to_datetime({"year": df["anio"], "month": df["mes"], "day": 1}), freq="MS"
    )
    return df[["nino12_anom", "nino34_anom"]]


def regresor(anomalia: pd.Series) -> pd.Series:
    """Promedio móvil de 3 meses de la parte positiva de la anomalía (°C)."""
    return anomalia.clip(lower=0).rolling(3).mean()


def anomalia_con_trayectoria(clave: str | None, indice: pd.DataFrame | None = None):
    """Anomalía Niño 1+2 observada + trayectoria futura (0 desde dic 2026 si clave es None)."""
    indice = cargar_indice() if indice is None else indice
    obs = indice["nino12_anom"][: MESES_TRAYECTORIA[0] - pd.offsets.MonthBegin()]
    valores = [0.0] * len(MESES_TRAYECTORIA) if clave is None else TRAYECTORIAS[clave]["valores"]
    fut = pd.Series(valores, index=MESES_TRAYECTORIA)
    return pd.concat([obs, fut]).asfreq("MS")


def _ventana(idx: pd.DatetimeIndex, inicio: str, fin: str) -> np.ndarray:
    return ((idx >= inicio) & (idx <= fin)).astype(float)


def _exog(idx: pd.DatetimeIndex, x: pd.Series) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "covid": _ventana(idx, "2020-03-01", "2020-06-01"),
            "bnf": _ventana(idx, "2016-01-01", "2016-05-01"),
            "nino": x.reindex(idx).values,
        },
        index=idx,
    )


def ajustar(serie: pd.Series, x: pd.Series, elasticidad_fija: float | None = None):
    """SARIMAX sobre log(monto). Con `elasticidad_fija` se fija el coeficiente del índice."""
    modelo = SARIMAX(
        np.log(serie), exog=_exog(serie.index, x), order=ORDEN, seasonal_order=ORDEN_ESTACIONAL
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if elasticidad_fija is None:
            return modelo.fit(disp=False)
        return modelo.fit_constrained({"nino": elasticidad_fija}, disp=False)


def pronosticar(ajuste, x: pd.Series, desde: pd.Timestamp, hasta: str = HORIZONTE, alpha=0.2):
    idx = pd.date_range(desde, hasta, freq="MS")
    f = ajuste.get_forecast(len(idx), exog=_exog(idx, x))
    ic = np.exp(f.conf_int(alpha=alpha))
    return pd.DataFrame(
        {"media": np.exp(f.predicted_mean), "inf": ic.iloc[:, 0], "sup": ic.iloc[:, 1]},
        index=idx,
    )


def prueba_evento(serie: pd.Series, corte: str = "2026-05-01") -> tuple[pd.DataFrame, dict]:
    """Entrena hasta `corte` y compara con lo ocurrido después (con y sin el índice real)."""
    x = regresor(cargar_indice()["nino12_anom"])
    train = serie[:corte]
    real = serie[pd.Timestamp(corte) + pd.offsets.MonthBegin() :]
    cero = x * 0
    sin = pronosticar(ajustar(train, cero, elasticidad_fija=0.0), cero, real.index[0],
                      real.index[-1])["media"]  # fmt: skip
    con_ajuste = ajustar(train, x)
    con = pronosticar(con_ajuste, x, real.index[0], real.index[-1])["media"]
    tabla = pd.DataFrame(
        {"real": real, "pronostico_sin_nino": sin, "pronostico_con_indice": con,
         "indice_nino12": x.reindex(real.index)}
    )  # fmt: skip
    tabla["desvio_vs_sin_nino"] = tabla["real"] / tabla["pronostico_sin_nino"] - 1
    fuertes = tabla[tabla["indice_nino12"] >= 3]
    elasticidad = float(np.log(fuertes["real"] / fuertes["pronostico_sin_nino"]).sum()
                        / fuertes["indice_nino12"].sum())  # fmt: skip
    resumen = {
        "elasticidad_modelo_hasta_corte": float(con_ajuste.params["nino"]),
        "p_valor": float(con_ajuste.pvalues["nino"]),
        "elasticidad_observada": elasticidad,
        "meses_fuertes": [d.strftime("%Y-%m") for d in fuertes.index],
    }
    return tabla, resumen


def backtest(serie: pd.Series, cortes=("2024-10-01", "2025-10-01"), h: int = 12) -> pd.DataFrame:
    """Error a 12 meses del modelo con índice (usando el índice observado) y del ingenuo."""
    x = regresor(cargar_indice()["nino12_anom"])
    filas = []
    for corte in cortes:
        train = serie[:corte]
        real = serie[pd.Timestamp(corte) + pd.offsets.MonthBegin() :][:h]
        pred = pronosticar(ajustar(train, x), x, real.index[0], real.index[-1])["media"]
        ingenuo = pd.Series(train[-12:].values[: len(real)], index=real.index)
        filas.append(
            {
                "corte": corte,
                "mape_modelo": np.mean(np.abs(pred.values - real.values) / real.values),
                "error_total_modelo": pred.sum() / real.sum() - 1,
                "mape_ingenuo": np.mean(np.abs(ingenuo - real) / real),
                "error_total_ingenuo": ingenuo.sum() / real.sum() - 1,
            }
        )
    return pd.DataFrame(filas)


def datos_regionales(db_path: Path = DB_PATH) -> pd.DataFrame:
    df = _query(
        """
        SELECT periodo,
               SUM(monto) FILTER (WHERE es_costa) AS costa,
               SUM(monto) FILTER (WHERE NOT es_costa) AS resto
        FROM credito WHERE es_microcredito AND provincia IS NOT NULL
        GROUP BY 1 ORDER BY 1
        """,
        db_path,
    ).set_index("periodo")
    idx = pd.DatetimeIndex(df.index, freq="MS")
    df.index = idx
    df["x"] = regresor(cargar_indice()["nino12_anom"]).reindex(idx)
    df["mes"] = idx.month
    df["t"] = np.arange(len(df))
    df["covid"] = _ventana(idx, "2020-03-01", "2020-06-01")
    df["terremoto"] = _ventana(idx, "2016-04-01", "2016-06-01")
    df["bnf"] = _ventana(idx, "2016-01-01", "2016-05-01")
    df["log_costa"] = np.log(df["costa"])
    df["log_resto"] = np.log(df["resto"])
    df["log_nacional"] = np.log(df["costa"] + df["resto"])
    df["brecha"] = df["log_costa"] - df["log_resto"]
    return df


def efectos_regionales(db_path: Path = DB_PATH, hasta: str | None = None) -> pd.DataFrame:
    """Efecto % por +1 °C del índice en Costa, resto, nacional y brecha (MCO con HAC)."""
    df = datos_regionales(db_path)
    if hasta:
        df = df[:hasta]
    filas = {}
    for y in ["log_costa", "log_resto", "log_nacional", "brecha"]:
        m = smf.ols(f"{y} ~ C(mes) + bs(t, df=5) + covid + terremoto + bnf + x", data=df).fit(
            cov_type="HAC", cov_kwds={"maxlags": 3}
        )
        ic = m.conf_int().loc["x"]
        filas[y] = {"efecto_por_grado": m.params["x"], "ic95_inf": ic[0], "ic95_sup": ic[1],
                    "p_valor": m.pvalues["x"]}  # fmt: skip
    return pd.DataFrame(filas).T


def exposicion_entidades(db_path: Path = DB_PATH, meses: int = 12) -> pd.DataFrame:
    """Cuota de mercado y % de la colocación en la Costa de cada entidad (últimos meses)."""
    return _query(
        f"""
        WITH ult AS (SELECT max(periodo) AS fin FROM credito)
        SELECT entidad, any_value(subsistema) AS subsistema,
               SUM(monto) AS monto,
               SUM(monto) / SUM(SUM(monto)) OVER () AS cuota,
               SUM(monto) FILTER (WHERE es_costa) / SUM(monto) AS exposicion_costa
        FROM credito, ult
        WHERE es_microcredito AND periodo > fin - INTERVAL {int(meses)} MONTH
        GROUP BY entidad
        ORDER BY monto DESC
        """,
        db_path,
    )


def escenarios_nacionales(db_path: Path = DB_PATH, serie: pd.Series | None = None):
    """Pronóstico mensual nov 2026 - jun 2027 por escenario (USD), con intervalo de 80 %."""
    serie = serie_nacional(db_path) if serie is None else serie
    indice = cargar_indice()
    x_obs = regresor(indice["nino12_anom"])
    ajustes = {"modelo": ajustar(serie, x_obs),
               "observada": ajustar(serie, x_obs, ELASTICIDAD_OBSERVADA)}  # fmt: skip
    desde = serie.index[-1] + pd.offsets.MonthBegin()
    salida = {}
    for esc in ESCENARIOS:
        x = regresor(anomalia_con_trayectoria(esc.trayectoria, indice))
        salida[esc.clave] = pronosticar(ajustes[esc.elasticidad], x, desde)
    # Contrafactual sin El Niño de cada ajuste: el efecto de un escenario se mide contra el
    # contrafactual de su misma elasticidad.
    x0 = regresor(anomalia_con_trayectoria(None, indice))
    for nombre, ajuste in ajustes.items():
        salida[f"_sin_nino_{nombre}"] = pronosticar(ajuste, x0, desde)
    elasticidades = {k: float(a.params["nino"]) for k, a in ajustes.items()}
    return salida, elasticidades


def resumen_escenarios(escenarios: dict, serie: pd.Series) -> pd.DataFrame:
    """Totales por escenario, efecto frente a su contrafactual y comparación con 2026."""
    h1_2026 = serie["2026-01-01":"2026-06-01"].sum()
    filas = []
    for esc in ESCENARIOS:
        f = escenarios[esc.clave]
        contra = escenarios[f"_sin_nino_{esc.elasticidad}"]["media"].sum()
        filas.append(
            {
                "escenario": esc.nombre,
                "total": f["media"].sum(),
                "inf80": f["inf"].sum(),
                "sup80": f["sup"].sum(),
                "efecto_nino": f["media"].sum() - contra,
                "efecto_nino_pct": f["media"].sum() / contra - 1,
                "ene_jun_2027_vs_2026": f["media"]["2027-01-01":].sum() / h1_2026 - 1,
            }
        )
    return pd.DataFrame(filas).set_index("escenario")


def pesos_regionales(db_path: Path = DB_PATH) -> tuple[float, float]:
    """Efecto relativo por °C de Costa y resto (normalizado a que el promedio nacional = 1)."""
    ef = efectos_regionales(db_path)["efecto_por_grado"]
    costa, resto = ef["log_costa"], ef["log_resto"]
    expo = exposicion_entidades(db_path)
    peso_costa = float((expo["cuota"] * expo["exposicion_costa"].fillna(0)).sum())
    nacional = peso_costa * costa + (1 - peso_costa) * resto
    return costa / nacional, resto / nacional


def escenarios_por_entidad(
    escenarios: dict, elasticidades: dict, db_path: Path = DB_PATH, top: int = 8
) -> pd.DataFrame:
    """Reparte cada escenario nacional entre entidades según cuota y exposición a la Costa."""
    expo = exposicion_entidades(db_path)
    k_costa, k_resto = pesos_regionales(db_path)
    principales = expo.head(top)[["entidad", "cuota", "exposicion_costa"]].copy()
    resto = expo.iloc[top:]
    otras = {
        "entidad": "OTRAS ENTIDADES",
        "cuota": resto["cuota"].sum(),
        "exposicion_costa": (resto["cuota"] * resto["exposicion_costa"].fillna(0)).sum()
        / max(resto["cuota"].sum(), 1e-9),
    }
    ent = pd.concat([principales, pd.DataFrame([otras])], ignore_index=True)
    ent["k"] = ent["exposicion_costa"] * k_costa + (1 - ent["exposicion_costa"]) * k_resto
    indice = cargar_indice()
    filas = []
    for esc in ESCENARIOS:
        nacional = escenarios[esc.clave]["media"]
        base = escenarios[f"_sin_nino_{esc.elasticidad}"]["media"]
        beta = elasticidades[esc.elasticidad]
        x = regresor(anomalia_con_trayectoria(esc.trayectoria, indice)).reindex(nacional.index)
        x0 = regresor(anomalia_con_trayectoria(None, indice)).reindex(nacional.index)
        dx = (x - x0).fillna(0)
        bruto = pd.DataFrame(
            {e["entidad"]: e["cuota"] * base * np.exp(e["k"] * beta * dx)
             for _, e in ent.iterrows()}
        )  # fmt: skip
        ajustado = bruto.mul(nacional / bruto.sum(axis=1), axis=0)
        for entidad in ajustado.columns:
            for periodo, v in ajustado[entidad].items():
                filas.append({"escenario": esc.clave, "entidad": entidad, "periodo": periodo,
                              "monto": v})  # fmt: skip
    return pd.DataFrame(filas)
