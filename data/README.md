# Datos

Los archivos no se suben al repo. Descárgalos de la fuente oficial y colócalos en `data/raw/`.

## Volumen de crédito (Superintendencia de Bancos)

1. Entra a <https://www.superbancos.gob.ec> → **Estadísticas** → portal estadístico → **Volumen de crédito**.
2. Descarga los archivos mensuales (o anuales) del sistema de bancos privados y públicos.
3. Guárdalos en `data/raw/` con un nombre que empiece por `volumen_credito`, por ejemplo:
   `volumen_credito_2025_01.xlsx`, `volumen_credito_2025_02.csv`.
4. Ejecuta `make data`.

Se aceptan `.csv`, `.xlsx` y `.xls`. Si el pipeline dice que no encuentra una columna, te mostrará
los encabezados reales del archivo: agrega el nombre (normalizado, en minúsculas y con `_`) como
alias en `config/sources.yaml`.

### Columnas que usa el pipeline

| Canónica | Obligatoria | Ejemplo de encabezado original |
|---|---|---|
| `fecha` | sí | Fecha de Corte |
| `entidad` | sí | Entidad |
| `tipo_credito` | sí | Tipo de Crédito |
| `monto` | sí | Monto Otorgado |
| `operaciones` | no | Número de Operaciones |
| `provincia` | no | Provincia |
| `sector_economico` | no | Sector Económico |

Un registro se marca como microcrédito si su `tipo_credito` contiene "micro".

## Fase 2 y 3 (pendiente)

- **Morosidad:** boletines financieros mensuales de la SB, morosidad y cobertura por segmento.
- **ENEMDU:** microdatos del INEC, <https://www.ecuadorencifras.gob.ec/estadisticas-laborales-enemdu/>.
