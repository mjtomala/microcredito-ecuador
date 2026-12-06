"""Indicadores del mercado de microcrédito, calculados en SQL sobre DuckDB.

Todas las funciones parten de la vista `credito` (solo desembolsos: excluye
contingentes y factoring).
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from .transform import DB_PATH


def _query(sql: str, db_path: Path = DB_PATH) -> pd.DataFrame:
    with duckdb.connect(str(db_path), read_only=True) as con:
        return con.execute(sql).df()


def ultimo_mes(db_path: Path = DB_PATH) -> int:
    """Mes más reciente del año más reciente (para comparar periodos equivalentes)."""
    return int(
        _query(
            "SELECT month(max(periodo)) AS m FROM credito WHERE year(periodo) = "
            "(SELECT max(year(periodo)) FROM credito)",
            db_path,
        )["m"].iloc[0]
    )


def resumen_anual_por_segmento(
    db_path: Path = DB_PATH, hasta_mes: int | None = None
) -> pd.DataFrame:
    """Monto, operaciones y ticket por año y segmento.

    `hasta_mes` corta cada año en el mismo mes (p. ej. enero-octubre) para que el año
    en curso sea comparable con los anteriores.
    """
    filtro = f"WHERE month(periodo) <= {int(hasta_mes)}" if hasta_mes else ""
    return _query(
        f"""
        WITH a AS (
            SELECT year(periodo) AS anio, segmento,
                   SUM(monto) AS monto, SUM(operaciones) AS operaciones
            FROM credito {filtro}
            GROUP BY 1, 2
        )
        SELECT *,
               monto / NULLIF(operaciones, 0) AS ticket_promedio,
               monto / SUM(monto) OVER (PARTITION BY anio) AS part_monto,
               operaciones / SUM(operaciones) OVER (PARTITION BY anio) AS part_operaciones
        FROM a
        ORDER BY anio, monto DESC
        """,
        db_path,
    )


def volumen_mensual_por_tipo(db_path: Path = DB_PATH, solo_micro: bool = False) -> pd.DataFrame:
    """Monto desembolsado y operaciones por mes y tipo de crédito."""
    filtro = "WHERE es_microcredito" if solo_micro else ""
    return _query(
        f"""
        SELECT periodo, tipo_credito,
               SUM(monto) AS monto,
               SUM(operaciones) AS operaciones,
               SUM(monto) / NULLIF(SUM(operaciones), 0) AS ticket_promedio
        FROM credito {filtro}
        GROUP BY ALL
        ORDER BY periodo, tipo_credito
        """,
        db_path,
    )


def participacion_microcredito(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Peso del microcrédito sobre el total desembolsado cada mes (monto y operaciones)."""
    return _query(
        """
        SELECT periodo,
               SUM(monto) FILTER (WHERE es_microcredito) AS monto_micro,
               SUM(monto) AS monto_total,
               SUM(monto) FILTER (WHERE es_microcredito) / SUM(monto) AS participacion_micro,
               SUM(operaciones) FILTER (WHERE es_microcredito) / SUM(operaciones)
                   AS participacion_micro_ops
        FROM credito
        GROUP BY periodo
        ORDER BY periodo
        """,
        db_path,
    )


def ranking_entidades_micro(
    db_path: Path = DB_PATH, anio: int | None = None, hasta_mes: int | None = None
) -> pd.DataFrame:
    """Cuota de mercado de cada entidad en microcrédito."""
    filtros = ["es_microcredito"]
    if anio:
        filtros.append(f"year(periodo) = {int(anio)}")
    if hasta_mes:
        filtros.append(f"month(periodo) <= {int(hasta_mes)}")
    return _query(
        f"""
        SELECT entidad, any_value(subsistema) AS subsistema,
               SUM(monto) AS monto,
               SUM(operaciones) AS operaciones,
               SUM(monto) / NULLIF(SUM(operaciones), 0) AS ticket_promedio,
               SUM(monto) / SUM(SUM(monto)) OVER () AS cuota
        FROM credito
        WHERE {" AND ".join(filtros)}
        GROUP BY entidad
        ORDER BY monto DESC
        """,
        db_path,
    )


def cuotas_por_anio(db_path: Path = DB_PATH, hasta_mes: int | None = None, top: int = 8):
    """Cuota de microcrédito por entidad y año (las `top` entidades más grandes)."""
    filtro = f"AND month(periodo) <= {int(hasta_mes)}" if hasta_mes else ""
    return _query(
        f"""
        WITH c AS (
            SELECT anio, entidad, monto / SUM(monto) OVER (PARTITION BY anio) AS cuota
            FROM (
                SELECT year(periodo) AS anio, entidad, SUM(monto) AS monto
                FROM credito WHERE es_microcredito {filtro}
                GROUP BY 1, 2
            )
        ), top AS (
            SELECT entidad FROM credito WHERE es_microcredito
            GROUP BY entidad ORDER BY SUM(monto) DESC LIMIT {int(top)}
        )
        SELECT c.* FROM c JOIN top USING (entidad) ORDER BY anio, cuota DESC
        """,
        db_path,
    )


def concentracion_hhi(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Índice Herfindahl-Hirschman mensual del microcrédito (0-10.000).

    Referencia usual: < 1.500 poco concentrado, 1.500-2.500 moderado, > 2.500 alto.
    """
    return _query(
        """
        WITH cuotas AS (
            SELECT periodo, entidad,
                   SUM(monto) / SUM(SUM(monto)) OVER (PARTITION BY periodo) AS cuota
            FROM credito
            WHERE es_microcredito
            GROUP BY periodo, entidad
        )
        SELECT periodo, SUM(POWER(cuota * 100, 2)) AS hhi, COUNT(*) AS entidades,
               MAX(cuota) AS cuota_lider
        FROM cuotas
        GROUP BY periodo
        ORDER BY periodo
        """,
        db_path,
    )


def crecimiento_interanual(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Variación del monto de microcrédito frente al mismo mes del año anterior."""
    return _query(
        """
        WITH m AS (
            SELECT periodo, SUM(monto) AS monto, SUM(operaciones) AS operaciones
            FROM credito WHERE es_microcredito
            GROUP BY periodo
        )
        SELECT a.periodo, a.monto, b.monto AS monto_anio_anterior,
               a.monto / b.monto - 1 AS var_interanual,
               a.operaciones / b.operaciones - 1 AS var_interanual_ops
        FROM m a
        LEFT JOIN m b ON b.periodo = a.periodo - INTERVAL 1 YEAR
        ORDER BY a.periodo
        """,
        db_path,
    )


def estado_operaciones_micro(db_path: Path = DB_PATH, hasta_mes: int | None = None):
    """Mezcla de desembolsos de microcrédito por estado (original, novada, reprogramada).

    Una mayor proporción de operaciones reestructuradas o refinanciadas suele anticipar
    estrés de pago en la cartera.
    """
    filtro = f"AND month(periodo) <= {int(hasta_mes)}" if hasta_mes else ""
    return _query(
        f"""
        SELECT *, monto / SUM(monto) OVER (PARTITION BY anio) AS part_monto
        FROM (
            SELECT year(periodo) AS anio, estado_operacion, SUM(monto) AS monto
            FROM credito WHERE es_microcredito {filtro}
            GROUP BY 1, 2
        )
        ORDER BY anio, monto DESC
        """,
        db_path,
    )


def reprogramacion_mensual(db_path: Path = DB_PATH) -> pd.DataFrame:
    """% del monto desembolsado que corresponde a operaciones reprogramadas, por segmento."""
    return _query(
        """
        SELECT periodo, segmento,
               SUM(monto) FILTER (WHERE es_reprogramada) / SUM(monto) AS part_reprogramada
        FROM credito
        WHERE segmento IN ('MICROCREDITO', 'PRODUCTIVO PYMES', 'CONSUMO')
        GROUP BY ALL
        ORDER BY periodo, segmento
        """,
        db_path,
    )


def micro_por_subsistema(db_path: Path = DB_PATH, hasta_mes: int | None = None):
    """Microcrédito de banca privada frente a banca pública, por año."""
    filtro = f"AND month(periodo) <= {int(hasta_mes)}" if hasta_mes else ""
    return _query(
        f"""
        SELECT *,
               monto / NULLIF(operaciones, 0) AS ticket_promedio,
               monto / SUM(monto) OVER (PARTITION BY anio) AS part_monto,
               operaciones / SUM(operaciones) OVER (PARTITION BY anio) AS part_operaciones
        FROM (
            SELECT year(periodo) AS anio, subsistema,
                   SUM(monto) AS monto, SUM(operaciones) AS operaciones
            FROM credito WHERE es_microcredito {filtro}
            GROUP BY 1, 2
        )
        ORDER BY anio, subsistema
        """,
        db_path,
    )


def micro_por_sector(db_path: Path = DB_PATH, anio: int | None = None, top: int = 10):
    """Sectores económicos que más microcrédito reciben."""
    filtro = f"AND year(periodo) = {int(anio)}" if anio else ""
    return _query(
        f"""
        SELECT sector,
               SUM(monto) AS monto, SUM(operaciones) AS operaciones,
               SUM(monto) / NULLIF(SUM(operaciones), 0) AS ticket_promedio,
               SUM(monto) / SUM(SUM(monto)) OVER () AS part_monto
        FROM credito WHERE es_microcredito {filtro}
        GROUP BY sector
        ORDER BY monto DESC
        LIMIT {int(top)}
        """,
        db_path,
    )


def microcredito_por_provincia(db_path: Path = DB_PATH, anio: int | None = None):
    """Monto y ticket promedio de microcrédito por provincia."""
    filtro = f"AND year(periodo) = {int(anio)}" if anio else ""
    return _query(
        f"""
        SELECT provincia,
               SUM(monto) AS monto,
               SUM(operaciones) AS operaciones,
               SUM(monto) / NULLIF(SUM(operaciones), 0) AS ticket_promedio,
               SUM(monto) / SUM(SUM(monto)) OVER () AS part_monto
        FROM credito
        WHERE es_microcredito AND provincia IS NOT NULL {filtro}
        GROUP BY provincia
        ORDER BY monto DESC
        """,
        db_path,
    )
