# Microcrédito y PyME en Ecuador 🇪🇨

> **EN:** An open, reproducible analysis of Ecuador's microcredit and SME lending market using public data from the Superintendency of Banks (SB) and the national statistics institute (INEC). Python + DuckDB pipeline, SQL-based market indicators (share, concentration, growth, ticket size), and business-oriented findings.

Análisis abierto y reproducible del mercado de microcrédito y crédito PyME en Ecuador, construido **solo con datos públicos**.

## ¿Por qué este proyecto?

El microcrédito financia a los negocios más pequeños del país y es, a la vez, uno de los segmentos con más riesgo. Los datos oficiales están publicados, pero en archivos anuales pesados y con formatos distintos (`.zip`, `.xlsx`, `.xlsb`). Este repo los junta en un pipeline reproducible y responde preguntas de negocio concretas.

## Hallazgos principales

> Microcrédito **bancario**: bancos privados e instituciones financieras públicas. No incluye cooperativas.

- **Poco dinero, muchos clientes.** El microcrédito es ~8 % del monto que desembolsa la banca, pero ~30 % de las operaciones.
- **2026 crece en dinero, no en clientes.** El monto de ene–oct sube ~13 % frente a 2025 con el mismo número de operaciones; desde junio las operaciones caen mes a mes frente al año anterior (−10 % en octubre). El ticket promedio pasó de ~USD 4.700 a ~USD 5.300.
- **Mercado muy concentrado.** Una entidad coloca cerca de la mitad y las cuatro primeras más del 80 %. HHI > 2.500 en todo el periodo.
- **Concentración en aumento.** El HHI pasó de ~2.200 (2015-16) a ~3.000 desde 2020.
- **El estrés tocó techo en 2024.** Las operaciones reestructuradas o refinanciadas llegaron a ~12 % del microcrédito desembolsado en octubre de 2024 (alivios de la JPRF y crisis energética) y hoy están entre 2 % y 4 %.

El detalle, los gráficos y las limitaciones están en [`notebooks/01_mercado_microcredito.ipynb`](notebooks/01_mercado_microcredito.ipynb).

## Pronóstico: El Niño 2026-27

[`notebooks/02_pronostico_nino.ipynb`](notebooks/02_pronostico_nino.ipynb) mide El Niño con la **temperatura del mar** (anomalía Niño 1+2 de la NOAA, frente a Ecuador) y estima cuánto microcrédito se colocará entre noviembre 2026 y junio 2027, a nivel nacional y por entidad.

- **Cada grado cuenta.** Cada +1 °C de calentamiento sostenido se asocia con 2–4 % menos microcrédito bancario. En agosto–octubre 2026, con el mar entre +3,5 y +4,7 °C, la colocación quedó 9–10 % por debajo de lo esperado sin El Niño.
- **Pronóstico central (trayectoria ENFEN): ~USD 2.200 millones** (intervalo de 80 %: 1.930–2.540 M). Sin El Niño serían ~USD 2.430 M: el evento resta **USD 130–230 millones (−6 % a −9 %)**, y hasta ~290 M si el calentamiento persiste.
- **Cae más la Sierra que la Costa.** La Costa sostiene su colocación; las entidades con más cartera en la Sierra pierden el doble (Banco de Loja −13 %) que las costeras (Banco Solidario −6 %).

**Dashboard interactivo:** [`docs/index.html`](docs/index.html): serie, tendencia, estacionalidad, temperatura del mar y pronóstico por banco. Para publicarlo, activa GitHub Pages en *Settings → Pages* con la carpeta `/docs`.

Método: SARIMAX(1,1,1)(0,1,1)₁₂ con el índice Niño 1+2 como regresor, validado con el propio evento (entrenado hasta mayo 2026), regresión Costa vs. resto del país y trayectorias del índice según el ENFEN. Ver `src/microcredito_ec/pronostico.py`. Datos del índice en `data/external/`.

## Indicadores

| Indicador | Qué responde | Función |
|---|---|---|
| Resumen anual por segmento | Peso de cada segmento en monto y operaciones | `resumen_anual_por_segmento` |
| Participación del microcrédito | Evolución mensual del peso del segmento | `participacion_microcredito` |
| Crecimiento interanual | ¿Crece por monto o por número de clientes? | `crecimiento_interanual` |
| Cuota por entidad | Quién lidera el mercado | `ranking_entidades_micro`, `cuotas_por_anio` |
| HHI | Concentración del mercado | `concentracion_hhi` |
| Banca privada vs. pública | Rol de la banca pública | `micro_por_subsistema` |
| Operaciones reprogramadas | Termómetro de estrés de pago | `reprogramacion_mensual`, `estado_operaciones_micro` |
| Sector y provincia | Destino del crédito y ticket por territorio | `micro_por_sector`, `microcredito_por_provincia` |

Todas las comparaciones anuales cortan cada año en el mismo mes (`hasta_mes`) para que el año en curso sea comparable.

## Estructura

```
├── config/sources.yaml      # fuentes y mapeo flexible de columnas
├── data/
│   ├── raw/                 # archivos oficiales descargados (no se versionan)
│   └── processed/           # DuckDB + Parquet generados
├── notebooks/
│   ├── 01_mercado_microcredito.ipynb
│   └── 02_pronostico_nino.ipynb
├── src/microcredito_ec/
│   ├── ingest.py            # lectura y normalización de encabezados
│   ├── transform.py         # limpieza de tipos y carga a DuckDB
│   ├── metrics.py           # indicadores en SQL
│   └── pronostico.py        # línea base SARIMA y escenarios de El Niño
└── tests/                   # tests con datos sintéticos
```

## Cómo correrlo

```bash
git clone https://github.com/<tu-usuario>/microcredito-ecuador.git
cd microcredito-ecuador
python -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
make install

# 1. Descarga los archivos oficiales a data/raw/ (ver data/README.md)
# 2. Procesa
make data
# 3. Abre el notebook
jupyter lab notebooks/01_mercado_microcredito.ipynb
```

Sin `make` (Windows): `pip install -e ".[dev]"` y `python -m microcredito_ec.transform`.

## Decisiones de diseño

- **Lectura directa de los archivos oficiales.** Abre `.zip`, `.xlsx` y `.xlsb` sin descomprimir a disco y ubica sola la fila de encabezado (los reportes traen títulos encima de la tabla).
- **Mapeo de columnas por alias.** Los archivos oficiales cambian de encabezados entre años. En vez de romperse, el pipeline normaliza nombres y busca alias definidos en `config/sources.yaml`. Si aparece una columna nueva, se agrega una línea al YAML, no se toca el código.
- **DuckDB + SQL** para los indicadores: 2,7 millones de filas (2015–2026) en una laptop, sin servidor.
- **Nombres armonizados.** Entidades que cambiaron de nombre (p. ej. BNF → BanEcuador) y provincias escritas distinto entre años se unifican en `config/sources.yaml`.
- **Solo desembolsos.** Los indicadores parten de la vista `credito`, que excluye contingentes y factoring.
- **Los datos no se versionan.** Se descargan de la fuente oficial; el repo guarda solo el código y las instrucciones.
- **Tests con datos sintéticos** (entidades ficticias) para validar el pipeline en CI sin depender de descargas.

## Hoja de ruta

- [x] Fase 1 — Volumen de crédito: participación, concentración, crecimiento, ticket, reprogramación
- [x] Pronóstico de colocación con El Niño 2026-27 medido por la temperatura del mar (NOAA Niño 1+2)
- [x] Dashboard interactivo (GitHub Pages)
- [ ] Fase 2 — Morosidad y cobertura por segmento (boletines financieros SB)
- [ ] Fase 3 — Cruce con ENEMDU (INEC): informalidad y cuenta propia por provincia

## Fuentes

- Superintendencia de Bancos del Ecuador — Volumen de crédito: <https://www.superbancos.gob.ec/estadisticas/portalestudios/volumen-de-credito/>
- Junta de Política y Regulación Financiera — Resolución JPRF-F-2023-086 (segmentación de la cartera de crédito, vigente desde marzo de 2024)
- NOAA Climate Prediction Center — anomalías de temperatura del mar (`sstoi.indices`): <https://www.cpc.ncep.noaa.gov/data/indices/sstoi.indices>
- ENFEN — comunicados oficiales sobre El Niño costero: <https://enfen.imarpe.gob.pe/comunicados/>
- INEC — ENEMDU: <https://www.ecuadorencifras.gob.ec/estadisticas-laborales-enemdu/>

## Autora

**Martha Tomalá Méndez** — Business Scientist en banca (segmentos Micro y PyME), docente del Máster en Ciencia de Datos de ESPOL.
[LinkedIn](https://www.linkedin.com/in/<tu-perfil>)

*Proyecto personal. Usa exclusivamente información pública; no contiene datos, código ni criterios de ninguna institución financiera. Las opiniones y conclusiones son de la autora.*

## Licencia

MIT — ver [LICENSE](LICENSE).
