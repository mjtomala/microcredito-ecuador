# Datos
## Volumen de crédito (Superintendencia de Bancos)

1. Entra a <https://www.superbancos.gob.ec/estadisticas/portalestudios/volumen-de-credito/>.
2. En el explorador de archivos de la página abre **VOLUMEN DE CRÉDITO** → **Año 20XX**.
3. Descarga el reporte de **diciembre** de cada año (trae enero–diciembre) y, para el año en curso,
   el del mes más reciente. Ejemplos: `Reporte volumen de crédito DICIEMBRE 2024.zip`,
   `REPORTE VOLUMEN DE CREDITO DICIEMBRE 2025.xlsb`, `Reporte Volumen de Crédito OCTUBRE 2026.zip`.
4. Copia los archivos tal cual a `data/raw/` (no hace falta descomprimir los `.zip`).
5. Ejecuta `make data`.

Usa **un solo archivo por año**: si pones dos reportes del mismo año, los meses se duplican
(el pipeline avisa cuando pasa).

### Formato del reporte

Una hoja, con títulos en las primeras filas y la tabla desde la fila 9. Una fila por
mes × entidad × tipo de crédito × tipo y estado de operación × cantón × actividad.

| Columna original | Canónica | Notas |
|---|---|---|
| FECHA | `fecha` | último día del mes |
| SUBSISTEMA | `subsistema` | bancos privados / instituciones financieras públicas |
| ENTIDAD | `entidad` | |
| TIPO DE CREDITO | `tipo_credito` | 12 tipos; se agrupan en `segmento` |
| TIPO DE OPERACION | `tipo_operacion` | CREDITO, CONTINGENTE, FACTORING — solo CREDITO es desembolso |
| ESTADO DE LA OPERACION | `estado_operacion` | ORIGINAL, NOVADA, REESTRUCTURADA, REFINANCIADA |
| PROVINCIA, CANTON | `provincia`, `canton` | |
| SECTOR, SUBSECTOR, ACTIVIDAD | `sector`, `subsector`, `actividad` | CIIU |
| NÚMERO DE OPERACIONES | `operaciones` | |
| MONTO OTORGADO | `monto` | USD |

Si en el futuro cambia un encabezado, el pipeline te mostrará las columnas reales: agrega el
nombre normalizado como alias en `config/sources.yaml`.

## Fase 2 y 3 (pendiente)

- **Morosidad:** boletines financieros mensuales de la SB, morosidad y cobertura por segmento.
- **ENEMDU:** microdatos del INEC, <https://www.ecuadorencifras.gob.ec/estadisticas-laborales-enemdu/>.
