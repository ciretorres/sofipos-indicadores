# Plan: 006 ICAP pypdf

## Objetivo

Reemplazar backend Swift/PDFKit por `pypdf` manteniendo comportamiento funcional de spec 005.

## Cambios

1. **`pyproject.toml`**: agregar `pypdf>=5,<7` a `dependencies`.
2. **`sofipos/icap.py`**:
   - Quitar `subprocess`, `shutil`, `_EXTRACTOR_SWIFT`, `_ejecutar_extractor`.
   - Agregar `from pypdf import PdfReader`.
   - `extraer_texto_pdf(ruta)`: lee texto con PdfReader/extract_text.
   - `parsear_reporte_icap(texto, fecha_esperada=None)`: parsea filas ancladas por `027\d{3}`; extrae clave, capital_neto, requerimiento, nicap (raw), categoría; ignora filas con cap/req faltantes para cálculo; calcula `nicap_pub = round(cap/req*100,2)`. Confirma mes por texto (`MESES[mm] YYYY`, `AL DD DE MES DE YYYY`, o `YYYYMM`).
   - `leer_reporte_pdf` devuelve estructura compatible con uso actual (`datos`, `meta` con `fecha`, `texto_fecha`/fuente). Ajustar `aplicar_fallback_icap` para usar la nueva lectura única.
   - Mantener API pública: `aplicar_fallback_icap`, `calcular_nicap_pub`, `meses_con_hueco_icap`, `fecha_de_nombre`, `validar_correspondencia_mes`.
   - Errores claros con `SystemExit` identificando PDF.
3. **Eliminar `scripts/extraer_icap_pdf.swift`**.
4. **Tests `tests/test_icap_pdf.py`**:
   - Reemplazar mocks de subprocess/leer_reporte_pdf con tests de parseo sobre texto sintético realista (basado en pypdf output).
   - Mantener tests de reglas Q1-Q5 y 027034 n.d.
   - Ajustar integración si mockeaba swift.
5. **Docs**: README de specs ya actualizado; spec 005 puede recibir nota breve de implementación supersedida por 006 (opcional, no necesaria).

## Verificación

- ` .venv/bin/python -m pytest -q`
- `.venv/bin/pyflakes sofipos tests generar_sofipos_indicadores.py scripts`
- `uv run`/venv con pypdf instalado; instalar dep en venv (`.venv/bin/pip install -e '.[dev]'` o `uv pip install pypdf`).
- `scripts/comparar.py` contra baseline actual post-005 (`/tmp/referencia.xlsx` si existe; si no, regenerar). Resultado esperado: **IDÉNTICO** al libro post-005 (comportamiento funcional igual); las 306 diffs respecto al baseline pre-005 siguen siendo las mismas.

## Riesgos

- Variación de `extract_text()`: usar parser tolerante y anclado a `027\d{3}`.
- Dependencia nueva: aceptada por usuario.