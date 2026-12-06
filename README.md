# Microcrédito y PyME en Ecuador 🇪🇨

> **EN:** An open, reproducible analysis of Ecuador's microcredit and SME lending market using public data from the Superintendency of Banks (SB) and the national statistics institute (INEC). Python + DuckDB pipeline, SQL-based market indicators (share, concentration, growth, ticket size), and business-oriented findings.

Análisis abierto y reproducible del mercado de microcrédito y crédito PyME en Ecuador, construido **solo con datos públicos**.

## ¿Por qué este proyecto?

El microcrédito financia a los negocios más pequeños del país y es, a la vez, uno de los segmentos con más riesgo. Los datos oficiales están publicados, pero dispersos y en formatos distintos según el año. Este repo los junta en un pipeline reproducible y responde preguntas de negocio concretas:

- ¿Cuánto pesa el microcrédito en el crédito total y cómo evoluciona?
- ¿Qué entidades lo colocan y qué tan concentrado está el mercado?
- ¿Cómo cambia el ticket promedio entre provincias y tipos de microcrédito?
- *(Fase 2)* ¿Dónde se deteriora la cartera y qué relación tiene con la informalidad laboral?

## Indicadores

| Indicador | Qué responde | Función |
|---|---|---|
| Volumen mensual por tipo | Evolución de desembolsos y operaciones | `volumen_mensual_por_tipo` |
| Participación del microcrédito | Peso del segmento sobre el total | `participacion_microcredito` |
| Crecimiento interanual | Aceleración o freno del segmento | `crecimiento_interanual` |
| Cuota por entidad | Quién lidera el mercado | `ranking_entidades_micro` |
| HHI | Concentración del mercado | `concentracion_hhi` |
| Ticket por provincia | Profundidad del crédito por territorio | `microcredito_por_provincia` |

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

- **Mapeo de columnas por alias.** Los archivos oficiales cambian de encabezados entre años. En vez de romperse, el pipeline normaliza nombres y busca alias definidos en `config/sources.yaml`. Si aparece una columna nueva, se agrega una línea al YAML, no se toca el código.
- **DuckDB + SQL** para los indicadores: rápido en una laptop, sin servidor, y el SQL se lee igual que en un entorno corporativo.
- **Los datos no se versionan.** Se descargan de la fuente oficial; el repo guarda solo el código y las instrucciones.
- **Tests con datos sintéticos** (entidades ficticias) para validar el pipeline en CI sin depender de descargas.

## Hoja de ruta

- [x] Fase 1 — Volumen de crédito: participación, concentración, crecimiento, ticket
- [ ] Fase 2 — Morosidad y cobertura por segmento (boletines financieros SB)
- [ ] Fase 3 — Cruce con ENEMDU (INEC): informalidad y cuenta propia por provincia
- [ ] Fase 4 — Dashboard público en GitHub Pages

## Fuentes

- Superintendencia de Bancos del Ecuador — portal estadístico: <https://www.superbancos.gob.ec>
- INEC — ENEMDU: <https://www.ecuadorencifras.gob.ec/estadisticas-laborales-enemdu/>

## Autora

**Martha Tomalá Méndez** — Business Scientist en banca (segmentos Micro y PyME), docente del Máster en Ciencia de Datos de ESPOL.
[LinkedIn](https://www.linkedin.com/in/<tu-perfil>)

*Proyecto personal. Usa exclusivamente información pública; no contiene datos, código ni criterios de ninguna institución financiera. Las opiniones y conclusiones son de la autora.*

## Licencia

MIT — ver [LICENSE](LICENSE).
