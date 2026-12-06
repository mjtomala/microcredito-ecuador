"""Indicadores del mercado de microcrédito, calculados en SQL sobre DuckDB."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from .transform import DB_PATH


def _query(sql: str, db_path: Path = DB_PATH) -> pd.DataFrame:
    with duckdb.connect(str(db_path), read_only=True) as con:
        return con.execute(sql).df()


def volumen_mensual_por_tipo(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Monto desembolsado y operaciones por mes y tipo de crédito."""
    return _query(
        """
        SELECT periodo, tipo_credito,
               SUM(monto) AS monto,
               SUM(operaciones) AS operaciones,
               SUM(monto) / NULLIF(SUM(operaciones), 0) AS ticket_promedio
        FROM volumen_credito
        GROUP BY ALL
        ORDER BY periodo, tipo_credito
        """,
        db_path,
    )


def participacion_microcredito(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Peso del microcrédito sobre el total desembolsado cada mes."""
    return _query(
        """
        SELECT periodo,
               SUM(monto) FILTER (WHERE es_microcredito) AS monto_micro,
               SUM(monto) AS monto_total,
               SUM(monto) FILTER (WHERE es_microcredito) / SUM(monto) AS participacion_micro
        FROM volumen_credito
        GROUP BY periodo
        ORDER BY periodo
        """,
        db_path,
    )


def ranking_entidades_micro(db_path: Path = DB_PATH, anio: int | None = None) -> pd.DataFrame:
    """Cuota de mercado de cada entidad en microcrédito."""
    filtro = f"AND year(periodo) = {int(anio)}" if anio else ""
    return _query(
        f"""
        SELECT entidad,
               SUM(monto) AS monto,
               SUM(operaciones) AS operaciones,
               SUM(monto) / SUM(SUM(monto)) OVER () AS cuota
        FROM volumen_credito
        WHERE es_microcredito {filtro}
        GROUP BY entidad
        ORDER BY monto DESC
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
            FROM volumen_credito
            WHERE es_microcredito
            GROUP BY periodo, entidad
        )
        SELECT periodo, SUM(POWER(cuota * 100, 2)) AS hhi, COUNT(*) AS entidades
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
            SELECT periodo, SUM(monto) AS monto
            FROM volumen_credito WHERE es_microcredito
            GROUP BY periodo
        )
        SELECT a.periodo, a.monto, b.monto AS monto_anio_anterior,
               a.monto / b.monto - 1 AS var_interanual
        FROM m a
        LEFT JOIN m b ON b.periodo = a.periodo - INTERVAL 1 YEAR
        ORDER BY a.periodo
        """,
        db_path,
    )


def microcredito_por_provincia(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Monto y ticket promedio de microcrédito por provincia (si el archivo trae provincia)."""
    return _query(
        """
        SELECT provincia,
               SUM(monto) AS monto,
               SUM(operaciones) AS operaciones,
               SUM(monto) / NULLIF(SUM(operaciones), 0) AS ticket_promedio
        FROM volumen_credito
        WHERE es_microcredito AND provincia IS NOT NULL
        GROUP BY provincia
        ORDER BY monto DESC
        """,
        db_path,
    )
