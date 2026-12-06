# Microcrédito y PyME en Ecuador 🇪🇨

> **EN:** An open, reproducible analysis of Ecuador's microcredit and SME lending market using public data from the Superintendency of Banks (SB) and the national statistics institute (INEC). Python + DuckDB pipeline, SQL-based market indicators (share, concentration, growth, ticket size), and business-oriented findings.

Análisis abierto y reproducible del mercado de microcrédito y crédito PyME en Ecuador, construido **solo con datos públicos**.

## ¿Por qué este proyecto?

El microcrédito financia a los negocios más pequeños del país y es, a la vez, uno de los segmentos con más riesgo. Los datos oficiales están publicados, pero en archivos anuales pesados y con formatos distintos (`.zip`, `.xlsx`, `.xlsb`). Este repo los junta en un pipeline reproducible y responde preguntas de negocio concretas.

## Hallazgos principales (ene 2023 – oct 2026)

> Microcrédito **bancario**: bancos privados e instituciones financieras públicas. No incluye cooperativas.

- **Poco dinero, muchos clientes.** El microcrédito es ~8 % del monto que desembolsa la banca, pero ~30 % de las operaciones.
- **2026 crece en dinero, no en clientes.** El monto de ene–oct sube ~13 % frente a 2025 con el mismo número de operaciones; desde junio las operaciones caen mes a mes frente al año anterior (−10 % en octubre). El ticket promedio pasó de ~USD 4.700 a ~USD 5.300.
- **Mercado muy concentrado.** Una entidad coloca cerca de la mitad y las cuatro primeras más del 80 %. HHI > 2.500 en todo el periodo.
- **El estrés tocó techo en 2024.** Las operaciones reestructuradas o refinanciadas llegaron a ~12 % del microcrédito desembolsado en octubre de 2024 (alivios de la JPRF y crisis energética) y hoy están entre 2 % y 4 %.

El detalle, los gráficos y las limitaciones están en [`notebooks/01_mercado_microcredito.ipynb`](notebooks/01_mercado_microcredito.ipynb).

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
│   └── 01_mercado_microcredito.ipynb
├── src/microcredito_ec/
│   ├── ingest.py            # lectura y normalización de encabezados
│   ├── transform.py         # limpieza de tipos y carga a DuckDB
│   └── metrics.py           # indicadores en SQL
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
- **DuckDB + SQL** para los indicadores: ~880 mil filas se procesan en segundos en una laptop, sin servidor.
- **Solo desembolsos.** Los indicadores parten de la vista `credito`, que excluye contingentes y factoring.
- **Los datos no se versionan.** Se descargan de la fuente oficial; el repo guarda solo el código y las instrucciones.
- **Tests con datos sintéticos** (entidades ficticias) para validar el pipeline en CI sin depender de descargas.

## Hoja de ruta

- [x] Fase 1 — Volumen de crédito: participación, concentración, crecimiento, ticket, reprogramación
- [ ] Fase 2 — Morosidad y cobertura por segmento (boletines financieros SB)
- [ ] Fase 3 — Cruce con ENEMDU (INEC): informalidad y cuenta propia por provincia
- [ ] Fase 4 — Dashboard público en GitHub Pages

## Fuentes

- Superintendencia de Bancos del Ecuador — Volumen de crédito: <https://www.superbancos.gob.ec/estadisticas/portalestudios/volumen-de-credito/>
- Junta de Política y Regulación Financiera — Resolución JPRF-F-2023-086 (segmentación de la cartera de crédito, vigente desde marzo de 2024)
- INEC — ENEMDU: <https://www.ecuadorencifras.gob.ec/estadisticas-laborales-enemdu/>

## Autora

**Martha Tomalá Méndez** — Business Scientist en banca (segmentos Micro y PyME), docente del Máster en Ciencia de Datos de ESPOL.
[LinkedIn](https://www.linkedin.com/in/<tu-perfil>)

*Proyecto personal. Usa exclusivamente información pública; no contiene datos, código ni criterios de ninguna institución financiera. Las opiniones y conclusiones son de la autora.*

## Licencia

MIT — ver [LICENSE](LICENSE).
