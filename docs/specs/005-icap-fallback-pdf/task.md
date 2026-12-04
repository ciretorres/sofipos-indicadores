# Tareas: Fallback NICAP por PDF de ICAP — 005

Spec: `docs/specs/005-icap-fallback-pdf/spec.md` (aprobada)
Plan: `docs/specs/005-icap-fallback-pdf/plan.md`

Orden por dependencia: T001 → T008. Marca `[x]` solo cuando la verificación de
la tarea pasa. No hacer commit/push.

Convención de verificación rápida durante implementación:

```bash
.venv/bin/python -m pytest
.venv/bin/pyflakes sofipos tests generar_sofipos_indicadores.py scripts
```

## Tareas

- [x] **T001 — Baseline y contexto de regresión**
  - Depende de: —
  - Archivos: ninguno (artefactos en `/tmp`).
  - Aceptación: existe baseline generado con el código actual antes del cambio;
    se conserva para `comparar.py`. Se identifica si
    `entradas/ICAP_SOFIPOS_202609.pdf` está presente para documentar el escenario
    de diferencias esperadas (Q5).
  - Verificación:
    ```bash
    .venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida1.txt
    cp /tmp/sofi.xlsx /tmp/referencia.xlsx
    ls entradas/ICAP_SOFIPOS_202609.pdf || true
    ```
  - Nota: baseline en `/tmp/referencia.xlsx` y `/tmp/salida1.txt`. Existe
    `entradas/ICAP_SOFIPOS_202609.pdf` (114489 bytes), por lo que la corrida
    default post-cambio tendrá diferencias esperadas (Q5).

- [x] **T002 — Módulo `sofipos/icap.py`: contrato y lógica pura**
  - Depende de: T001
  - Archivos: `sofipos/icap.py` (nuevo), `sofipos/config.py` (solo si hace
    falta constante compartida; preferir mantener patrón en `icap.py`).
  - Aceptación:
    - Define interfaz aislada para extracción ICAP (Q3), con funciones claras:
      parseo de `YYYYMM` desde nombre, cálculo `calcular_nicap_pub`, validación
      estricta de correspondencia (Q1), detección de huecos y aplicación de
      fallback.
    - `calcular_nicap_pub = round(capital_neto / requerimiento * 100, 2)`;
      devuelve `None` si falta capital/requerimiento o denominador es 0.
    - Normaliza claves con `normalizar_clave` y montos en pesos; ignora/limpia
      `-`, `n.d.`, vacíos.
    - No sobrescribe campos presentes en `tablero.valores`; solo completa
      faltantes.
    - No llena `icap_pub`.
    - Sociedades del universo ausentes en PDF: warning + `n.d.`/ausente, sin
      abortar (Q4).
    - Errores claros (`SystemExit`) en PDF no parseable, correspondencia
      inválida, o backend no disponible.
  - Verificación:
    ```bash
    .venv/bin/python -m pytest tests/test_icap_pdf.py -k "nicap_pub or correspondencia or no_sobrescribe or ausente"
    .venv/bin/pyflakes sofipos/icap.py
    ```

- [x] **T003 — Helper `scripts/extraer_icap_pdf.swift` y backend macOS-first**
  - Depende de: T002
  - Archivos: `scripts/extraer_icap_pdf.swift` (nuevo), `sofipos/icap.py`.
  - Aceptación:
    - El helper usa PDFKit para extracción estructurada por coordenadas/tabla;
      no parseo de texto plano desalineado.
    - Contrato stdout: JSON UTF-8 con metadatos suficientes para validar mes
      (Q1) y filas con clave CASFIM, sociedad, capital neto, requerimientos de
      capital, NICAP/categoría/federación según estén disponibles.
    - `icap.py` ejecuta `swift` vía `subprocess.run`, valida salida JSON y mapea
      a `{"027XXX": {"capital_neto": pesos|None, "requerimiento": pesos|None}}`.
    - En OS no macOS o sin `swift`, error claro y temprano (Q3); no parseo
      parcial.
    - La interfaz de `icap.py` permite sustituir el backend por extractor Python
      puro después sin cambiar callers.
  - Verificación:
    ```bash
    .venv/bin/python -m pytest tests/test_icap_pdf.py -k "extractor or macos or json"
    .venv/bin/pyflakes sofipos/icap.py
    ```

- [x] **T004 — Integración CLI/main y aplicación en tablero**
  - Depende de: T002, T003
  - Archivos: `sofipos/main.py`, `sofipos/icap.py`, `sofipos/tablero.py` (solo
    si se requiere ajuste mínimo; preferir no cambiar contrato CSV), `README.md`
    o help/uso si aplica.
  - Aceptación:
    - Agrega `--pdf-icap RUTA` a CLI; ruta inexistente/ilegible da `SystemExit`
      claro antes de generar libro.
    - Auto-detección Q2: para cualquier `YYYYMM` seleccionado con hueco y
      `entradas/ICAP_SOFIPOS_YYYYMM.pdf` presente, intenta fallback.
    - Validación Q1: PDF explícito debe corresponder al mes faltante; si no,
      `SystemExit` claro.
    - Fallback se aplica después de `leer_tablero` y antes de
      `preparar_filas`; inyecta solo campos faltantes en `tablero.valores`.
    - Logging informa ruta, `YYYYMM`, cantidad de sociedades completadas;
      hueco sin PDF es informativo.
    - `--help` muestra `--pdf-icap`.
  - Verificación:
    ```bash
    .venv/bin/python generar_sofipos_indicadores.py --help
    .venv/bin/python -m pytest tests/test_cli.py -k pdf_icap
    .venv/bin/pyflakes sofipos/main.py sofipos/icap.py
    ```

- [x] **T005 — Notas de Datos Fuente y propagación de metadata**
  - Depende de: T004
  - Archivos: `sofipos/hojas/datos_fuente.py`, `sofipos/hojas/__init__.py`,
    `sofipos/main.py` (paso de metadata).
  - Aceptación:
    - `escribir_datos_fuente` y `escribir_xlsx` aceptan metadata opcional de
      fallback ICAP (default `None`) sin romper callers existentes.
    - Si se aplicó fallback para `202609`, la nota 2026 explica fuente PDF ICAP
      de septiembre 2026 y regla `nicap_pub = round(capital_neto /
      requerimiento * 100, 2)`; no afirma que `icap_pub` fue completado.
    - Si no se aplicó fallback, la nota actual se mantiene.
    - Otras notas/años quedan sin cambios innecesarios.
  - Verificación:
    ```bash
    .venv/bin/python -m pytest tests/test_icap_pdf.py -k nota or datos_fuente
    .venv/bin/pyflakes sofipos/hojas/datos_fuente.py sofipos/hojas/__init__.py sofipos/main.py
    ```

- [x] **T006 — Pruebas unitarias del fallback ICAP**
  - Depende de: T002, T003
  - Archivos: `tests/test_icap_pdf.py` (nuevo), fixtures pequeñas bajo
    `tests/fixtures/` solo si aportan.
  - Aceptación:
    - Cubre cálculo NICAP, denominador 0/`-`/faltante, normalización de clave y
      montos.
    - Cubre validación estricta Q1 (nombre y contenido/mes).
    - Cubre auto-detección Q2 y no sobrescritura de tablero.
    - Cubre Q4: sociedad del universo ausente en PDF → warning + `n.d.`, no
      aborta.
    - Cubre error claro en OS no macOS/sin `swift` y PDF no parseable.
    - No depende del PDF real del repo para pasar en CI/local; usa mocks o
      fixture JSON controlada.
  - Verificación:
    ```bash
    .venv/bin/python -m pytest tests/test_icap_pdf.py
    .venv/bin/pyflakes tests/test_icap_pdf.py
    ```

- [x] **T007 — Pruebas de integración focalizadas y regresión de validaciones**
  - Depende de: T004, T005, T006
  - Archivos: `tests/test_cli.py`, `tests/test_filas.py`,
    `tests/test_validacion_datos.py`, opcional `tests/test_datos_fuente.py`.
  - Aceptación:
    - `test_cli.py`: `--pdf-icap` existente/inexistente, error claro.
    - `test_filas.py`: valores inyectados por fallback llegan a
      `capital_neto`, `requerimiento`, `nicap_pub`; `icap_pub` no se llena.
    - `test_validacion_datos.py`: NICAP con fuente fallback no produce DIF
      espuria; tolerancias existentes se mantienen.
    - Suite completa verde.
  - Verificación:
    ```bash
    .venv/bin/python -m pytest tests/test_cli.py tests/test_filas.py tests/test_validacion_datos.py tests/test_icap_pdf.py
    .venv/bin/python -m pytest
    ```

- [x] **T008 — Verificación final y documentación de diferencias esperadas**
  - Depende de: T007
  - Archivos: ninguno de código salvo ajustes menores si la verificación revela
    un problema; actualizar `docs/specs/005-icap-fallback-pdf/task.md` con
    checks marcados y notas de verificación.
  - Aceptación:
    - `pytest` verde y `pyflakes` limpio.
    - `--help` muestra `--pdf-icap`.
    - Se ejecuta `comparar.py` contra baseline de T001.
    - Si hay diferencias, se documentan como esperadas (Q5) con causa: llenado
      de capital/requerimiento/NICAP de 202609 desde PDF ICAP, nota asociada y
      stdout de logging; no hay diferencias inesperadas.
    - Si el PDF no está presente en el escenario de prueba, se documenta que el
      libro queda idéntico.
  - Verificación:
    ```bash
    .venv/bin/python -m pytest
    .venv/bin/pyflakes sofipos tests generar_sofipos_indicadores.py scripts
    .venv/bin/python generar_sofipos_indicadores.py --help
    .venv/bin/python generar_sofipos_indicadores.py --out /tmp/sofi.xlsx > /tmp/salida2.txt
    .venv/bin/python scripts/comparar.py \
      --xlsx-a /tmp/referencia.xlsx --xlsx-b /tmp/sofi.xlsx \
      --stdout-a /tmp/salida1.txt --stdout-b /tmp/salida2.txt
    ```
  - Nota de cierre: registrar en la entrega el resultado de `comparar.py`
    (`IDÉNTICO` o diferencias esperadas documentadas) y el escenario usado
    (con/sin `ICAP_SOFIPOS_202609.pdf`).
  - Verificación (2026-12-03, escenario con `entradas/ICAP_SOFIPOS_202609.pdf`):
    - `pytest -q`: 68 passed.
    - `pyflakes sofipos tests generar_sofipos_indicadores.py scripts`: limpio.
    - `--help`: muestra `--pdf-icap`.
    - `comparar.py` baseline T001 vs post-cambio: 306 diferencias, todas esperadas (Q5):
      65 celdas en `Datos Fuente 2026` (64 celdas T/U capital/requerimiento llenadas para
      32 sociedades en 202609; 027034 Capital Activo permanece en n.d. por tener cap/req
      ausentes en PDF; 1 nota 2026 actualizada a fuente ICAP). Stdout agrega 2 líneas
      informativas de fallback ICAP y el desplazamiento de líneas resultante. Sin diferencias
      en otras hojas.