"""Pronóstico de colocación de microcrédito con escenarios de El Niño 2026-27.

Metodología (detalle en notebooks/02_pronostico_nino.ipynb):

1. Línea base: SARIMA(1,1,1)(0,1,1)12 sobre el log del monto mensual de microcrédito
   desembolsado (todas las entidades), con variables indicadoras para el choque del
   COVID (mar-jun 2020) y la transición BNF -> BanEcuador (ene-may 2016).
2. Efecto de episodios: regresión del log del monto por región (Costa vs. resto) con
   estacionalidad, tendencia flexible y una indicadora por episodio. Sirve para calibrar
   los escenarios, no se usa directamente en la línea base.
3. Escenarios: un choque sobre la parte costera de la colocación, con un perfil mensual
   que sigue el calendario de lluvias previsto (pico feb-mar 2027), y un rebote posterior.
4. Por entidad: cuota de los últimos 12 meses x línea base nacional, ajustada por la
   exposición de cada entidad a la Costa.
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

from .transform import DB_PATH

ORDEN = (1, 1, 1)
ORDEN_ESTACIONAL = (0, 1, 1, 12)

# Ventanas de episodios usadas para calibrar (inicio, fin inclusive).
EPISODIOS = {
    "nino_2016": ("2016-01-01", "2016-03-01"),  # El Niño muy fuerte 2015-16, lluvias ene-mar
    "terremoto_2016": ("2016-04-01", "2016-06-01"),  # terremoto de Manabí/Esmeraldas
    "reconstruccion_2016": ("2016-07-01", "2016-12-01"),
    "costero_2017": ("2017-01-01", "2017-05-01"),  # Niño costero 2017
    "costero_2023": ("2023-03-01", "2023-06-01"),  # Niño costero 2023
    "nino_2024": ("2024-01-01", "2024-04-01"),  # El Niño 2023-24, temporada de lluvias
    "covid": ("2020-03-01", "2020-06-01"),
}

# Perfil de intensidad del choque por mes: lluvias dic 2026 - abr 2027, pico feb-mar
# (pronóstico ERFEN, dic 2026). 1 = intensidad máxima.
PERFIL_NINO = {
    "2026-12-01": 0.25,
    "2027-01-01": 0.50,
    "2027-02-01": 1.00,
    "2027-03-01": 1.00,
    "2027-04-01": 0.75,
    "2027-05-01": 0.25,
}


@dataclass(frozen=True)
class Escenario:
    nombre: str
    descripcion: str
    choque_costa: float  # variación de la colocación costera en el mes de máxima intensidad
    rebote_costa: float  # variación en la fase de reconstrucción (may-jun 2027)


ESCENARIOS = [
    Escenario(
        "A · Sin efecto material",
        "Como los Niños costeros de 2017 y 2023 y El Niño 2015-16 en la banca privada: "
        "la colocación sigue su tendencia.",
        0.0,
        0.0,
    ),
    Escenario(
        "B · Niño fuerte",
        "La Costa cae ~10 % en el pico de lluvias, como el microcrédito costero en ene-mar "
        "2016, y rebota ~7 % en la reconstrucción.",
        -0.10,
        0.07,
    ),
    Escenario(
        "C · Niño extraordinario",
        "Evento destructivo: la Costa cae ~17 % en el pico, como tras el terremoto de 2016, "
        "y rebota ~7 %.",
        -0.17,
        0.07,
    ),
]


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


def _ventana(idx: pd.DatetimeIndex, nombre: str) -> np.ndarray:
    inicio, fin = EPISODIOS[nombre]
    return ((idx >= inicio) & (idx <= fin)).astype(float)


def _exog(idx: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "covid": _ventana(idx, "covid"),
            "bnf": ((idx >= "2016-01-01") & (idx <= "2016-05-01")).astype(float),
        },
        index=idx,
    )


def ajustar_linea_base(serie: pd.Series):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return SARIMAX(
            np.log(serie), exog=_exog(serie.index), order=ORDEN, seasonal_order=ORDEN_ESTACIONAL
        ).fit(disp=False)


def pronostico_base(serie: pd.Series, hasta: str = "2027-06-01", alpha: float = 0.2):
    """Pronóstico mensual con intervalo (por defecto 80 %)."""
    modelo = ajustar_linea_base(serie)
    idx = pd.date_range(serie.index[-1] + pd.offsets.MonthBegin(), hasta, freq="MS")
    f = modelo.get_forecast(len(idx), exog=_exog(idx))
    ic = np.exp(f.conf_int(alpha=alpha))
    return pd.DataFrame(
        {"base": np.exp(f.predicted_mean), "inf": ic.iloc[:, 0], "sup": ic.iloc[:, 1]},
        index=idx,
    )


def backtest(serie: pd.Series, cortes=("2024-10-01", "2025-10-01"), h: int = 12) -> pd.DataFrame:
    """Error del modelo si se hubiera usado en cortes anteriores (pronóstico a 12 meses)."""
    filas = []
    for corte in cortes:
        train = serie[:corte]
        real = serie[pd.Timestamp(corte) + pd.offsets.MonthBegin() :][:h]
        modelo = ajustar_linea_base(train)
        f = modelo.get_forecast(len(real), exog=_exog(real.index))
        pred = np.exp(f.predicted_mean)
        modelo_ingenuo = pd.Series(train[-12:].values[: len(real)], index=real.index)
        filas.append(
            {
                "corte": corte,
                "mape_modelo": np.mean(np.abs(pred.values - real.values) / real.values),
                "error_total_modelo": pred.sum() / real.sum() - 1,
                "mape_ingenuo": np.mean(np.abs(modelo_ingenuo - real) / real),
                "error_total_ingenuo": modelo_ingenuo.sum() / real.sum() - 1,
            }
        )
    return pd.DataFrame(filas)


def efectos_episodios(db_path: Path = DB_PATH, solo_privados: bool = False) -> pd.DataFrame:
    """Efecto (log-puntos ~ %) de cada episodio en la colocación de la Costa y del resto."""
    filtro = "AND subsistema = 'BANCOS PRIVADOS'" if solo_privados else ""
    df = _query(
        f"""
        SELECT periodo,
               SUM(monto) FILTER (WHERE es_costa) AS costa,
               SUM(monto) FILTER (WHERE NOT es_costa) AS resto
        FROM credito WHERE es_microcredito AND provincia IS NOT NULL {filtro}
        GROUP BY 1 ORDER BY 1
        """,
        db_path,
    ).set_index("periodo")
    idx = pd.DatetimeIndex(df.index)
    df["mes"] = idx.month
    df["t"] = np.arange(len(df))
    for nombre in EPISODIOS:
        df[nombre] = _ventana(idx, nombre)
    df["brecha"] = np.log(df["costa"]) - np.log(df["resto"])
    df["log_costa"] = np.log(df["costa"])
    df["log_resto"] = np.log(df["resto"])
    terminos = " + ".join(EPISODIOS)
    filas = {}
    for y in ["log_costa", "log_resto", "brecha"]:
        m = smf.ols(f"{y} ~ C(mes) + bs(t, df=5) + {terminos}", data=df).fit(
            cov_type="HAC", cov_kwds={"maxlags": 3}
        )
        tabla = m.summary2().tables[1].loc[list(EPISODIOS)]
        filas[y] = tabla["Coef."]
        filas[y + "_p"] = tabla["P>|z|"]
    return pd.DataFrame(filas).drop(index="covid")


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


def _ajuste(idx: pd.DatetimeIndex, esc: Escenario) -> pd.Series:
    perfil = pd.Series(PERFIL_NINO, dtype=float)
    perfil.index = pd.DatetimeIndex(perfil.index)
    ajuste = perfil.reindex(idx, fill_value=0.0) * esc.choque_costa
    if esc.rebote_costa:
        for mes, peso in [("2027-05-01", 0.5), ("2027-06-01", 1.0)]:
            if pd.Timestamp(mes) in ajuste.index:
                ajuste[mes] += esc.rebote_costa * peso
    return ajuste


def escenarios_por_entidad(
    base: pd.DataFrame, entidades: pd.DataFrame, top: int = 8
) -> pd.DataFrame:
    """Pronóstico mensual por entidad y escenario (USD)."""
    ent = entidades.copy()
    principales = ent.head(top)
    resto = ent.iloc[top:]
    otras = pd.DataFrame(
        [
            {
                "entidad": "OTRAS ENTIDADES",
                "cuota": resto["cuota"].sum(),
                "exposicion_costa": (resto["cuota"] * resto["exposicion_costa"].fillna(0)).sum()
                / max(resto["cuota"].sum(), 1e-9),
            }
        ]
    )
    ent = pd.concat([principales[["entidad", "cuota", "exposicion_costa"]], otras])
    filas = []
    for esc in ESCENARIOS:
        ajuste = _ajuste(base.index, esc)
        for _, e in ent.iterrows():
            valores = base["base"] * e["cuota"] * (1 + ajuste * e["exposicion_costa"])
            for periodo, v in valores.items():
                filas.append(
                    {"escenario": esc.nombre, "entidad": e["entidad"], "periodo": periodo,
                     "monto": v}
                )  # fmt: skip
    return pd.DataFrame(filas)


def escenarios_nacionales(base: pd.DataFrame, entidades: pd.DataFrame) -> pd.DataFrame:
    """Suma por escenario de los pronósticos por entidad (consistente con la línea base)."""
    det = escenarios_por_entidad(base, entidades, top=len(entidades))
    tabla = det.pivot_table(index="periodo", columns="escenario", values="monto", aggfunc="sum")
    return base.join(tabla)
