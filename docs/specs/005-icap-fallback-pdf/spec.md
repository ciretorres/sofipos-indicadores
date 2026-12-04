# Spec: Fallback NICAP por PDF de ICAP — 005

Estado: aprobada

> **Nota (006):** El backend de extracción PDF fue supersedido por `docs/specs/006-icap-pypdf/` (pypdf puro, sin Swift/PDFKit). Las reglas de negocio Q1-Q5 se mantienen.

## Objective

Para `fecha=202609` el tablero CNBV (`027_datos.csv`) no trae los conceptos
`911300000000` (capital_neto), `910700000000` (requerimiento),
`27200093` (nicap_pub) ni `27200094` (icap_pub): 0 registros. Como
resultado, Capital Neto, Requerimiento y NICAP quedan `n.d.` en Datos Fuente
e Indicadores 2026, y la nota actual de `datos_fuente.py` lo reporta como
limitación del corte.

La CNBV sí publica esa información en el PDF
`entradas/ICAP_SOFIPOS_202609.pdf` ("CLASIFICACIÓN DE CAPITALIZACIÓN...",
cifras al 30 de septiembre 2026, 33 entidades). El objetivo es usar ese PDF
como fuente alternativa cuando falte la información en el tablero, sin alterar
el comportamiento actual cuando el tablero sí trae los datos.

### Decisiones aprobadas

1. **Leer el PDF del ICAP directamente** cuando falte la información en el
   tablero.
2. **Activación automática** si falta la info en tablero y existe
   `ICAP_SOFIPOS_YYYYMM.pdf` en `entradas/`; además flag CLI
   `--pdf-icap ruta/ICAP_SOFIPOS_YYYYMM.pdf`.
3. **Llenar `nicap_pub`, `capital_neto` y `requerimiento`**. Capital y
   requerimiento se cargan en pesos, como los publica el tablero;
   `nicap_pub` se carga en puntos porcentuales. **No llenar `icap_pub`**
   (concepto `27200094`, no presente en el PDF).
4. **`nicap_pub = round(capital_neto / requerimiento * 100, 2)`** (dos
   decimales, criterio actual). Si falta capital o requerimiento, o si el
   denominador es 0, el valor queda `n.d.` / sin valor numérico.

## Alcance

### En alcance

- Detectar meses seleccionados donde falten `capital_neto`,
  `requerimiento` y/o `nicap_pub` en el tablero para sociedades del
  universo de datos.
- Cargar datos desde el PDF ICAP correspondiente al mes (`YYYYMM`) para
  completar solo los campos faltantes.
- Exponer `--pdf-icap` en CLI para indicar un PDF explícito.
- Actualizar notas de Datos Fuente y comportamiento de validación para
  reflejar la fuente usada.
- Pruebas unitarias del parseo/cálculo/activación; verificación de regresión
  del libro.

### Fuera de alcance

- Llenar `icap_pub` (`27200094`) ni otros conceptos no presentes en el PDF.
- Descargar automáticamente el PDF desde la CNBV.
- Parsear PDFs ICAP de formato distinto al observado sin una actualización
  explícita de la spec.
- Reescribir históricos ya presentes en el tablero.
- Cambiar umbrales de validación de NICAP/IMOR/ICOR/ROA/ROE.

## Tech Stack

- Python ≥ 3.11; dependencias actuales del proyecto (openpyxl, pytest, pyflakes).
- Parseo de PDF: extractor **A** con `swift` + PDFKit, sin dependencia nueva.
  Es macOS-first; en otros sistemas operativos el fallback debe fallar con
  error claro que indique la limitación. La interfaz de extracción queda
  aislada en `sofipos/icap.py` para poder agregar después un extractor Python
  puro sin cambiar el contrato del módulo.
- El parseo de texto plano del PDF sale desalineado por columnas; la
  extracción debe basarse en lectura estructurada (posiciones/tabla) vía
  PDFKit.
- Sin cambios al formato de salida fuera de los datos/notas afectados por el
  fallback.

## Commands

```bash
# 1. Baseline ANTES del cambio (ver AGENTS.md)
.venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida1.txt
cp /tmp/sofi.xlsx /tmp/referencia.xlsx

# 2. Tras el cambio: corrida por defecto (debe salir exit 0)
.venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida2.txt

# 3. Comparar
.venv/bin/python scripts/comparar.py \
    --xlsx-a /tmp/referencia.xlsx --xlsx-b /tmp/sofi.xlsx \
    --stdout-a /tmp/salida1.txt --stdout-b /tmp/salida2.txt

# Corrida con PDF explícito
.venv/bin/python generar_sofipos_indicadores.py --anios 2026 \
    --pdf-icap entradas/ICAP_SOFIPOS_202609.pdf

# Pruebas y lint
.venv/bin/python -m pytest
.venv/bin/pyflakes sofipos tests generar_sofipos_indicadores.py scripts

# CLI
.venv/bin/sofipos --help   # exit 0; revisar --pdf-icap y --out
```

## Project Structure

Archivos esperados a tocar (el plan detallará el diseño):

```
sofipos/
├── config.py                # Constantes/patrón de archivo PDF ICAP si aplica.
├── icap.py                  # NUEVO: interfaz de extracción ICAP PDF, validación de
│                            # correspondencia, parseo/cálculo y fallback aislado.
├── main.py                  # Flag --pdf-icap; wiring de auto-detección/carga.
├── tablero.py               # Sin cambiar el contrato CSV; se puede inyectar
│                            # fallback en memoria si el plan lo justifica.
├── filas.py                 # Recibe/completa capital_neto, requerimiento, nicap_pub.
├── validacion_datos.py      # Comportamiento ante nicap_pub proveniente de fallback.
└── hojas/
    ├── __init__.py          # Pasa metadatos de fallback ICAP a datos_fuente si aplica.
    └── datos_fuente.py      # Nota 2026 según fuente disponible.

tests/
├── test_filas.py            # Casos de fallback/n.d. si aplica.
├── test_cli.py              # parseo/validación de --pdf-icap si aplica.
├── test_validacion_datos.py # NICAP con fuente fallback.
└── test_icap_pdf.py         # NUEVO: parseo PDF, cálculo nicap_pub, casos borde.

scripts/ (o ubicación definida en plan)
└── extraer_icap_pdf.swift   # Helper PDFKit usado por sofipos/icap.py (macOS).

entradas/
└── ICAP_SOFIPOS_YYYYMM.pdf  # Insumo opcional por mes; no se versiona como salida.
```

## Comportamiento esperado

### Auto-detección

- **Alcance general (Q2):** para cualquier mes seleccionado (`YYYYMM`) con hueco
  en tablero para `capital_neto`, `requerimiento` o `nicap_pub` en sociedades
  donde deberían existir, si existe `entradas/ICAP_SOFIPOS_YYYYMM.pdf` con el
  patrón esperado, el sistema intenta leer el PDF y completar los campos
  faltantes. No se limita a 202609.
- La auto-detección no modifica datos que ya vengan en el tablero: el tablero
  es la fuente prioritaria.
- Si el PDF no existe y falta la info en tablero, el comportamiento queda como
  hoy: campos en `n.d.`/sin valor y notas correspondientes.

### Flag CLI `--pdf-icap`

- `--pdf-icap RUTA` permite indicar explícitamente un PDF ICAP.
- La ruta puede ser absoluta o relativa al directorio de trabajo actual.
- Si se pasa `--pdf-icap`, el archivo debe existir y ser legible; de lo
  contrario, error claro (`SystemExit`) antes de generar el libro.
- **Validación estricta (Q1):** el PDF explícito debe corresponder al mes
  faltante. La correspondencia se valida por nombre `ICAP_SOFIPOS_YYYYMM.pdf`
  y/o por fecha/contenido del reporte; si no corresponde al mes objetivo, error
  claro (`SystemExit`) sin generar el libro. No se aplican datos a un mes
  incorrecto.

### Datos llenados

- `capital_neto`: pesos, valor numérico del PDF.
- `requerimiento`: pesos, valor numérico del PDF.
- `nicap_pub`: `round(capital_neto / requerimiento * 100, 2)`, en puntos
  porcentuales.
- `icap_pub`: no se llena.

### No sobrescribir tablero

- Si un campo ya tiene valor proveniente del tablero para una sociedad/mes, el
  fallback no lo reemplaza.
- El fallback solo completa vacíos; no recalcula `nicap_pub` publicado cuando
  el tablero ya lo trae.

### Logging

- La corrida debe informar cuando se usa un PDF ICAP: ruta, mes/`YYYYMM`
  detectado y cantidad de sociedades completadas.
- Si la auto-detección encuentra ausencia de datos pero no hay PDF, el mensaje
  debe ser informativo (no error), preservando el comportamiento actual.

## Formato y parseo del PDF

Referencia observada: `entradas/ICAP_SOFIPOS_202609.pdf`.

- Título: "CLASIFICACIÓN DE CAPITALIZACIÓN DE LAS SOCIEDADES FINANCIERAS
  POPULARES".
- Cifras al 30 de septiembre 2026; 33 entidades.
- Columnas observadas: CLAVE CASFIM, SOCIEDAD, CAPITAL NETO, REQUERIMIENTOS DE
  CAPITAL, NIVEL DE CAPITALIZACIÓN (NICAP), CATEGORÍA, FEDERACIÓN.
- El parseo de texto plano sale desalineado por columnas; la implementación
  debe usar una extracción robusta para tablas/PDF.
- El parser debe identificar la clave CASFIM/SOFIPO y mapearla a la clave de 6
  dígitos usada por el proyecto (`027XXX` / normalización existente).
- Los valores numéricos deben limpiarse de formato de miles/moneda/espacios
  antes de convertirse.

## Regla de cálculo

- `nicap_pub = round(capital_neto / requerimiento * 100, 2)`.
- `capital_neto` y `requerimiento` se interpretan en pesos, igual que el
  tablero.
- El NICAP publicado en el PDF puede venir redondeado al entero; el valor
  cargado en `nicap_pub` se calcula con la regla anterior para mantener el
  criterio actual del proyecto.
- No se calcula ni carga `icap_pub`.

## Casos borde

- **Capital Activo 027034 en 202609**: requerimiento y NICAP aparecen como
  `-`/`n.d.` en el PDF. `capital_neto` puede estar presente, pero si falta
  requerimiento o el denominador es 0, `requerimiento` y `nicap_pub` quedan
  `n.d.`/sin valor numérico; no se divide entre cero.
- **Fincomún nota 3**: tabla muestra 125% y nota 124.5997%. Se usa la regla de
  cálculo desde capital/requerimiento del PDF; la prueba debe fijar el valor
  esperado según los datos parseados.
- **Capital Activo nota 4**: tabla muestra `-`/`n.d.`, nota menciona
  158.3960% original; como el dato operativo está en `n.d.`, el resultado
  queda `n.d.`.
- **Falta archivo PDF**: con auto-detección, no es error; se conserva `n.d.`
  y se informa. Con `--pdf-icap` explícito, es error claro.
- **PDF no parseable / formato inesperado**: error claro que identifique el
  archivo y la causa probable; no generar un libro con datos parciales
  silenciosos.
- **Entorno no macOS (Q3)**: si no está disponible `swift`/PDFKit, error claro
  indicando que el extractor ICAP PDF es macOS-first y cómo proceder; no se
  intenta parseo parcial.
- **Mes sin correspondencia (Q1)**: si el PDF indicado por `--pdf-icap` no
  corresponde al mes faltante, error claro (`SystemExit`) antes de generar el
  libro.
- **Sociedad en PDF no presente en universo**: ignorar con advertencia en log,
  sin fallar la corrida completa.
- **Sociedad del universo sin fila en PDF (Q4)**: warning + `n.d.` para los
  campos no disponibles; no abortar la corrida.

## Impacto en validación y notas

### `validacion_datos.py`

- La comparación NICAP calculado vs `nicap_pub` debe seguir funcionando
  cuando `nicap_pub` proviene del fallback. Dado que `nicap_pub` se define
  como `round(capital_neto / requerimiento * 100, 2)`, la diferencia esperada
  es 0 dentro de la tolerancia actual.
- No se agrega validación de `icap_pub`.
- Las validaciones existentes de cobertura, consistencia de tablero, BE,
  ROA/ROE, IMOR/ICOR y cartera no deben cambiar su semántica.

### `datos_fuente.py`

- La nota 2026 que hoy dice "Capital Neto / Requerimiento no se publican para
  septiembre..." debe actualizarse cuando el fallback de septiembre se haya
  aplicado: debe explicar que esos datos provienen del PDF ICAP de septiembre
  2026 y que `nicap_pub` se calcula como `round(capital_neto /
  requerimiento * 100, 2)`.
- Si el fallback no se aplicó (no hay PDF), la nota actual debe mantenerse.
- Las notas no deben afirmar que `icap_pub` fue completado.

## Code Style

- Español, claro y conciso; docstrings solo cuando aporten.
- Seguir patrones existentes de `sofipos/`: funciones pequeñas, errores con
  `SystemExit` en CLI, validaciones con reporte legible.
- No hardcodear meses/entidades en lógica central; parametrizar por `YYYYMM`,
  rutas y datos parseados.
- Mantener la separación actual: lectura/normalización de fuente, preparación
  de filas, validación y escritura de hojas.

## Testing Strategy

Framework: **pytest**. No generar el libro completo en unit tests salvo que sea
necesario; preferir fixtures pequeños y pruebas focalizadas.

| Área | Cobertura mínima |
|---|---|
| Parseo PDF | Extrae filas válidas del PDF 202609 (fixture/copia controlada); mapea clave CASFIM; limpia montos. |
| Cálculo | `nicap_pub = round(capital_neto / requerimiento * 100, 2)`; denominador 0/`-` → `n.d.`. |
| Activación | Auto-detección solo cuando falta dato en tablero y existe PDF; no sobrescribe tablero. |
| CLI | `--pdf-icap` con ruta válida/inexistente; error claro en inexistente. |
| Integración de filas | `preparar_filas`/flujo equivalente llena capital_neto, requerimiento, nicap_pub; no llena `icap_pub`. |
| Validación | `validacion_datos` sigue OK con nicap_pub calculado por fallback. |
| Regresión | `pytest`, `pyflakes`, corrida default, y `comparar.py` documentando diferencias esperadas si el libro cambia (Q5: diferencias esperadas aceptadas y documentadas). |

## Boundaries

- **Always:** no sobrescribir datos del tablero; no llenar `icap_pub`; errores
  claros ante PDF explícito inválido/no parseable; `pytest` y `pyflakes`
  limpios antes de cerrar implementación; documentar diferencias del libro.
- **Ask first:** agregar dependencias externas nuevas para PDF; cambiar el
  criterio de `nicap_pub` a otro redondeo; aceptar PDFs con formato distinto
  mediante heurísticas frágiles sin pruebas; modificar umbrales de validación.
- **Never:** inventar valores faltantes; dividir entre cero; usar `icap_pub`
  desde el PDF; hacer commit/push.

## Success Criteria

1. Con `entradas/ICAP_SOFIPOS_202609.pdf` presente y faltando en tablero
   `capital_neto`, `requerimiento` y `nicap_pub` de 202609, la corrida
   default completa esos campos para las entidades con datos en el PDF.
2. `nicap_pub` se calcula como `round(capital_neto / requerimiento * 100, 2)`
   en puntos porcentuales; `icap_pub` permanece sin llenar.
3. Para Capital Activo 027034 en 202609 (req/NICAP `-`/`n.d.`), no hay
   división entre cero y los campos no disponibles quedan en `n.d.`.
4. Si el tablero ya trae alguno de esos campos, el PDF no lo sobrescribe.
5. `--pdf-icap RUTA` usa el archivo indicado; ruta inexistente o PDF no
   parseable produce `SystemExit` claro antes de escribir un libro inválido.
6. `validacion_datos` no reporta DIF espuria de NICAP por el fallback; la
   corrida default termina en exit 0 y «Validación general: OK», salvo
   observaciones ajenas no relacionadas.
7. La nota de Datos Fuente 2026 describe correctamente la fuente usada para
   septiembre 2026 (PDF ICAP si se aplicó; limitación actual si no).
8. `pytest` verde y `pyflakes` limpio.
9. `comparar.py` contra baseline previo al cambio se ejecuta; cualquier
   diferencia se documenta con causa (esperada: llenado de capital/requerimiento/
   NICAP de septiembre 2026 y nota asociada).

## Out of Scope (Deferred)

- Soporte general para todos los PDFs históricos ICAP.
- Descarga/actualización automática de insumos CNBV.
- Completar `icap_pub` desde otra fuente.
- Reconciliación contable de notas al pie del PDF más allá de los casos
  definidos.

## Open Questions

No hay preguntas abiertas pendientes. Las preguntas originales se resolvieron
con las decisiones Q1-Q5.

## Decisiones aprobadas

1. Leer el PDF del ICAP directamente cuando falte en el tablero.
2. Activación automática si falta la info en tablero y existe
   `ICAP_SOFIPOS_YYYYMM.pdf` en `entradas/`; además flag CLI
   `--pdf-icap ruta/ICAP_SOFIPOS_YYYYMM.pdf`.
3. Llenar `nicap_pub`, `capital_neto` y `requerimiento`; no llenar
   `icap_pub`.
4. `nicap_pub = round(capital_neto / requerimiento * 100, 2)`; si falta
   capital/requerimiento o denominador es 0, queda `n.d.`/sin valor.
5. **Q1 - Correspondencia PDF explícito:** validación estricta. El PDF de
   `--pdf-icap` debe corresponder al mes faltante, por nombre
   `ICAP_SOFIPOS_YYYYMM.pdf` y/o fecha/contenido del reporte. Si no
   corresponde, `SystemExit` claro.
6. **Q2 - Alcance auto-detección:** aplica a cualquier `YYYYMM` seleccionado
   con hueco en tablero y `ICAP_SOFIPOS_YYYYMM.pdf` existente con el patrón.
7. **Q3 - Parseo:** extractor **A** `swift` + PDFKit, sin dependencia nueva,
   macOS-first, error claro en otros OS. Interfaz aislada en `sofipos/icap.py`
   para poder agregar después un extractor Python puro.
8. **Q4 - Sociedad del universo ausente en PDF:** warning + `n.d.` para los
   campos no disponibles; no abortar.
9. **Q5 - Regresión:** se aceptan diferencias esperadas documentadas con
   `scripts/comparar.py`.