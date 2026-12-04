# Plan: Fallback NICAP por PDF de ICAP — 005

Spec: `docs/specs/005-icap-fallback-pdf/spec.md` (aprobada; Q1-Q5 resueltas).

## Enfoque

Agregar un fallback aislado en `sofipos/icap.py` que complete `capital_neto`,
`requerimiento` y `nicap_pub` cuando falten en el tablero y exista un PDF ICAP
correspondiente. El tablero sigue siendo la fuente prioritaria: el fallback solo
rellena vacíos en memoria, nunca sobrescribe datos existentes.

Orden: baseline → extractor/interfaz ICAP → integración en `main.py`/tablero en
memoria → notas/CLI/logging → pruebas → verificación final con `comparar.py`
documentando diferencias esperadas.

## Decisiones incorporadas

- **Q1:** validación estricta de correspondencia del PDF explícito con el mes
  faltante (nombre `ICAP_SOFIPOS_YYYYMM.pdf` y/o fecha/contenido del reporte).
- **Q2:** auto-detección para cualquier `YYYYMM` seleccionado con hueco en
  tablero y PDF con patrón en `entradas/`.
- **Q3:** extractor **A** `swift` + PDFKit, sin dependencia nueva, macOS-first,
  error claro en otros OS; interfaz aislada en `sofipos/icap.py`.
- **Q4:** sociedad del universo ausente en el PDF → warning + `n.d.`, no abortar.
- **Q5:** diferencias esperadas documentadas con `scripts/comparar.py`.

## Diseño técnico

### 1. Nuevo módulo `sofipos/icap.py`

Responsabilidad única: detectar, validar, extraer y aplicar fallback ICAP desde
PDF. No escribe Excel ni parsea CLI.

#### Constantes y utilidades

```python
PATRON_ICAP = re.compile(r"ICAP_SOFIPOS_(\d{6})\.pdf$", re.I)
CAMPOS_ICAP = ("capital_neto", "requerimiento", "nicap_pub")
```

- `yyyymm_desde_nombre(ruta: Path) -> str | None`: extrae `YYYYMM` del nombre.
- `pdf_icap_esperado(dir_entradas: Path, yyyymm: str) -> Path`: devuelve
  `dir_entradas / f"ICAP_SOFIPOS_{yyyymm}.pdf"`.

#### Contrato de extracción

```python
def extraer_datos_pdf(ruta: Path) -> dict[str, dict[str, float | None]]:
    """Extrae datos ICAP por clave normalizada.

    Returns:
        {"027001": {"capital_neto": <pesos float|None>,
                    "requerimiento": <pesos float|None>}}
    """
```

- Devuelve montos en **pesos** (misma unidad que `tablero.valores`), no en miles.
- Solo extrae `capital_neto` y `requerimiento`; no extrae ni devuelve
  `icap_pub`.
- Normaliza clave CASFIM con `normalizar_clave`.
- Limpia montos: elimina espacios, comas, `$`, y trata `-`, `n.d.`, vacío como
  ausente (`None`).
- Si el PDF no puede parsearse o no contiene la tabla esperada, lanza
  `SystemExit` con ruta y causa probable.

#### Backend swift/PDFKit (Q3)

- Helper: `scripts/extraer_icap_pdf.swift`.
- `icap.py` lo localiza con
  `Path(__file__).resolve().parent.parent / "scripts" / "extraer_icap_pdf.swift"`.
- Ejecución: `subprocess.run(["swift", str(script), str(ruta_pdf)], ...)`.
- Antes de ejecutar: si `sys.platform != "darwin"` o no existe `swift` en PATH,
  `SystemExit` claro indicando que el extractor ICAP PDF es macOS-first (Q3) y
  que se requiere `swift`/PDFKit; no intenta parseo parcial.
- Contrato stdout del helper: JSON UTF-8, lista de objetos con claves de texto
  extraído, por ejemplo:

```json
[
  {
    "clave_casfim": "027001",
    "sociedad": "Fincomún ...",
    "capital_neto": "1,234,567.89",
    "requerimientos_capital": "987,654.32",
    "nicap": "125%",
    "categoria": "1",
    "federacion": "..."
  }
]
```

- El helper debe usar PDFKit con extracción estructurada por coordenadas/tabla;
  no se acepta parseo de texto plano desalineado.
- `icap.py` valida que el JSON sea una lista no vacía con filas reconocibles;
  si no, `SystemExit` claro.

#### Cálculo NICAP

```python
def calcular_nicap_pub(capital_neto: float | None, requerimiento: float | None) -> float | None:
    if capital_neto is None or requerimiento is None or requerimiento == 0:
        return None
    return round(capital_neto / requerimiento * 100, 2)
```

- El NICAP del PDF puede venir redondeado al entero; el valor almacenado en
  `nicap_pub` se recalcula siempre con esta regla. El NICAP del PDF puede usarse
  solo para diagnóstico/pruebas, no como valor final.

#### Validación estricta de correspondencia (Q1)

```python
def validar_correspondencia_pdf(ruta: Path, yyyymm_esperado: str, datos: ...) -> None:
```

Regla propuesta (estricta, determinista):

1. **Nombre:** si el archivo se llama `ICAP_SOFIPOS_YYYYMM.pdf`, el `YYYYMM`
   extraído debe ser igual a `yyyymm_esperado`; si no, `SystemExit`.
2. **Nombre arbitrario con `--pdf-icap`:** se permite solo si el contenido
   confirma el mes objetivo. La confirmación mínima es que el texto/metadata
   extraída del PDF identifique el mes y año esperados (por ejemplo "30 de
   septiembre 2026" para `202609` o `09/2026`/`202609` según lo que exponga el
   helper). Si no se puede confirmar, `SystemExit` claro.
3. El PDF nunca se aplica a un mes distinto al confirmado.

El helper swift debe incluir metadatos útiles para esta validación, por ejemplo
`{"meta": {"texto_fecha": "...", "paginas": 1}, "filas": [...]}` o campos
equivalentes; el plan deja el formato exacto a la implementación, pero el
contrato debe permitir validar mes/año.

#### Detección de huecos y aplicación

```python
def meses_con_hueco_icap(tablero: Tablero, universo_datos: list[dict], anios_sel: dict[int, tuple[int, ...]]) -> set[str]:
```

- Recorre los meses seleccionados (`fecha_mes(anio, mes)`).
- Considera hueco si, para alguna sociedad del universo de datos donde el
  tablero tiene fila o se espera dato, falta `capital_neto`, `requerimiento` o
  `nicap_pub`.
- Regla práctica: si el campo no está en `tablero.valores[(clave, fecha)]` para
  las claves del universo de datos con presencia esperada en el mes, el mes es
  candidato. Para evitar falsos positivos, solo se activa cuando el patrón del
  PDF existe o se pasó `--pdf-icap` para ese mes; y el llenado sigue siendo
  campo por campo.
- No marca hueco por `icap_pub` (fuera de alcance).

```python
def aplicar_fallback_icap(
    tablero: Tablero,
    universo_datos: list[dict],
    anios_sel: dict[int, tuple[int, ...]],
    dir_entradas: Path,
    pdf_explicito: Path | None = None,
) -> dict[str, dict]:
```

Flujo:

1. Calcula meses candidatos por hueco en tablero.
2. Resuelve PDF por mes:
   - auto-detección: `entradas/ICAP_SOFIPOS_YYYYMM.pdf` (Q2).
   - explícito: solo se usa para su `YYYYMM` confirmado (Q1); si se pasó y no
     corresponde a ningún mes candidato/seleccionado, `SystemExit` claro.
3. Extrae datos con `extraer_datos_pdf`.
4. Valida correspondencia estricta.
5. Inyecta en `tablero.valores[(clave, fecha)]` **solo campos faltantes**:
   - no crea ni reemplaza `capital_neto`/`requerimiento` si ya existen.
   - calcula `nicap_pub` solo cuando se dispone de capital y requerimiento
     finales utilizables y `nicap_pub` falta.
   - nunca escribe `icap_pub`.
6. Si una sociedad del universo no aparece en el PDF, registra warning y deja
   `n.d.`/ausente (Q4).
7. Si una sociedad del PDF no está en el universo, warning informativo; no aborta.
8. Devuelve metadata por `YYYYMM` aplicado: ruta, número de sociedades
   completadas, sociedades sin fila, fuente (`auto`/`explicito`).

El retorno permite logging en `main.py` y notas en `datos_fuente.py`.

### 2. Integración en `main.py`

- Agregar argumento CLI:

```python
parser.add_argument(
    "--pdf-icap",
    type=Path,
    default=None,
    help="Ruta del PDF ICAP (ICAP_SOFIPOS_YYYYMM.pdf) para completar datos faltantes",
)
```

- Validación temprana: si se pasa, `expanduser().resolve()`, debe existir y ser
  archivo legible; si no, `SystemExit` claro antes de leer tablero/generar libro.
- Después de `tablero = leer_tablero(...)` y antes de `preparar_filas(...)`,
  llamar `aplicar_fallback_icap(...)`.
- Guardar metadata de fallback (`meses_icap` o estructura) para:
  - logging final/resumen;
  - pasarla a `escribir_xlsx`/`datos_fuente`.
- Logging:
  - al aplicar: `ICAP fallback YYYYMM: <ruta> · N sociedades completadas`.
  - si hay hueco sin PDF en auto-detección: mensaje informativo, no error.
  - warnings Q4 por sociedad ausente en PDF.

### 3. Integración en `tablero`/`filas`

- **No cambiar contrato CSV** de `leer_tablero`.
- El fallback inyecta en el objeto `Tablero` en memoria. Como `Tablero` es
  dataclass mutable y `valores` es dict, no requiere cambio estructural.
- `preparar_filas` ya lee `v.get("capital_neto")`, `v.get("requerimiento")`,
  `v.get("nicap_pub")`; no requiere cambio de lógica salvo que se quiera
  documentar el origen. La inyección previa hace que convierta a miles y copie
  `nicap_pub` igual que hoy.
- `nicap_pub` no se recalcula en `preparar_filas` cuando ya viene del tablero;
  el fallback lo establece explícitamente antes, por lo que la fila lo recibe tal
  cual.

### 4. `config.py`

Agregar solo constantes necesarias, sin hardcodear meses:

```python
PATRON_PDF_ICAP = "ICAP_SOFIPOS_{yyyymm}.pdf"
```

o dejar el patrón en `icap.py`. Preferir `icap.py` para no dispersar lógica;
`config.py` solo si se reutiliza en varios módulos.

### 5. `validacion_datos.py`

- No cambiar semántica de validaciones existentes.
- La comparación NICAP usa `crudo(f)` desde `tablero.valores` y `f["nicap_pub"]`.
  Como el fallback inyecta ambos en tablero y `preparar_filas` copia `nicap_pub`,
  la diferencia debe ser 0 dentro de tolerancia.
- No agregar validación de `icap_pub`.
- Revisar si el mensaje/flujo necesita saber que la fuente fue PDF: no
  necesario para pasar; solo si ayuda a diagnóstico. Mantener simple.

### 6. `hojas/datos_fuente.py` y `hojas/__init__.py`

- Cambiar firma:

```python
def escribir_datos_fuente(..., icap_fallback_meses: set[str] | None = None) -> None:
```

- `escribir_xlsx` recibe `icap_fallback_meses: set[str] | None = None` y lo pasa
  a `escribir_datos_fuente`.
- Lógica de nota 2026:
  - si `icap_fallback_meses` contiene `202609`, reemplazar la nota actual de
    septiembre por una nota que indique que Capital Neto, Requerimiento y NICAP
    de septiembre 2026 se completaron desde `ICAP_SOFIPOS_202609.pdf`; que
    `nicap_pub` se calcula como `round(capital_neto / requerimiento * 100, 2)`;
    y que `icap_pub` no se completa desde ese PDF.
  - si no, conservar la nota actual.
- Mantener el resto de notas sin cambios byte a byte.

### 7. Logging y UX de CLI

- `--help` debe mostrar `--pdf-icap`.
- Mensajes claros con `SystemExit` antes de generar libro en: archivo explícito
  inexistente, PDF no parseable, correspondencia inválida, OS no soportado para
  extractor swift.
- Auto-detección sin PDF: informativo, no error.

### 8. Pruebas

No generar libro completo en unit tests. Usar fixtures pequeños y mocks.

#### `tests/test_icap_pdf.py` (nuevo)

- `test_calcular_nicap_pub_normal`: round a 2 decimales.
- `test_calcular_nicap_pub_denominador_cero_o_faltante`: None.
- `test_yyyymm_desde_nombre`: acepta patrón válido, rechaza otros.
- `test_extraer_datos_pdf_normaliza_claves_y_montos`: con JSON de helper mockeado
  o fixture de salida, verifica claves 027XXX y montos en pesos.
- `test_validacion_correspondencia_nombre_incorrecto`: SystemExit.
- `test_validacion_correspondencia_nombre_arbitrario_contenido_valido`: OK si el
  contenido confirma mes.
- `test_aplicar_fallback_no_sobrescribe_tablero`: tablero con valor existente se
  conserva.
- `test_aplicar_fallback_sociedad_ausente_en_pdf_warning_nd`: Q4.
- `test_aplicar_fallback_auto_detecta_patron`: Q2, usando tmp dir con PDF dummy y
  extracción mockeada.
- `test_extractor_no_macos_error_claro`: monkeypatch `sys.platform` o `shutil.which`.

No depender del PDF real en unit tests por defecto; mockear subprocess/extractor.
Opcionalmente una prueba de integración local marcada o condicionada a macOS +
`swift` + archivo presente.

#### `tests/test_cli.py`

- Parseo de `--pdf-icap` válido (Path).
- `--pdf-icap` inexistente: `SystemExit` claro.

#### `tests/test_filas.py`

- Fila con fallback inyectado en tablero produce `capital_neto`, `requerimiento`
  y `nicap_pub` esperados; `icap_pub` no aparece como campo llenado (no existe
  en fila actual, solo `nicap_pub`).

#### `tests/test_validacion_datos.py`

- Caso con `nicap_pub` calculado por fallback (inyectado en tablero/fila) no
  genera DIF espuria.

#### Regresión/estilo

- `pytest` completo verde.
- `pyflakes sofipos tests generar_sofipos_indicadores.py scripts` limpio.

### 9. Verificación con `comparar.py` (Q5)

Antes de implementar, tomar baseline:

```bash
.venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida1.txt
cp /tmp/sofi.xlsx /tmp/referencia.xlsx
```

Después del cambio:

```bash
.venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida2.txt
.venv/bin/python scripts/comparar.py \
  --xlsx-a /tmp/referencia.xlsx --xlsx-b /tmp/sofi.xlsx \
  --stdout-a /tmp/salida1.txt --stdout-b /tmp/salida2.txt
```

Se aceptan diferencias esperadas documentadas (Q5). Diferencias esperadas
probables con `entradas/ICAP_SOFIPOS_202609.pdf` presente:

- `Datos Fuente 2026`: columnas T/U/V/W? No: T Capital Neto, U Requerimiento,
  V NICAP fórmula ya existe; cambian valores de celdas T/U/V en filas de
  septiembre 2026 donde antes era `n.d.`.
- `Indicadores 2026`: NICAP y dependientes pueden cambiar de `n.d.` a valor.
- Nota 2026 en `Datos Fuente 2026`.
- stdout: líneas de logging ICAP fallback.
- Propiedades/celdas afectadas solo por esos datos/notas.

Si el PDF no está presente, el resultado debería ser `IDÉNTICO`.

La verificación final debe ejecutar ambos escenarios o al menos documentar el
escenario usado.

## Riesgos y mitigación

| Riesgo | Impacto | Mitigación |
|---|---|---|
| PDFKit/swift no disponible o salida cambia | Alto | Error claro Q3; contrato JSON versionable/simple; tests mockean subprocess. |
| Parseo de tabla frágil por layout PDF | Alto | Usar coordenadas/encabezados; validar columnas esperadas y conteo mínimo de filas; `SystemExit` en formato inesperado. |
| Correspondencia mes incorrecta | Alto | Validación estricta Q1 por nombre + contenido; no aplicar si no confirma. |
| Sobrescribir datos de tablero | Alto | Inyección campo por campo solo si falta; test explícito. |
| Sociedad ausente en PDF | Medio | Q4 warning + `n.d.`; no abortar. |
| Diferencias de baseline no documentadas | Medio | Q5: correr `comparar.py`, listar diffs esperadas en task de verificación/PR. |
| Cambio de firma `escribir_xlsx`/`escribir_datos_fuente` rompe callers | Bajo | Param opcional con default `None`; grep de llamadas. |

## Verificación

```bash
# Baseline antes de cambios
.venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida1.txt
cp /tmp/sofi.xlsx /tmp/referencia.xlsx

# Después de cambios
.venv/bin/python -m pytest
.venv/bin/pyflakes sofipos tests generar_sofipos_indicadores.py scripts
.venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida2.txt
.venv/bin/python scripts/comparar.py \
  --xlsx-a /tmp/referencia.xlsx --xlsx-b /tmp/sofi.xlsx \
  --stdout-a /tmp/salida1.txt --stdout-b /tmp/salida2.txt
.venv/bin/python generar_sofipos_indicadores.py --help
```

Criterio: pruebas/lint limpios; `comparar.py` ejecutado y diferencias, si las hay,
documentadas como esperadas por Q5.