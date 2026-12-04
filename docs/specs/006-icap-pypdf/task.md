# Tareas: 006 ICAP pypdf

- [x] **T001** Agregar `pypdf>=5,<7` a `pyproject.toml` e instalar en `.venv`.
  - Aceptación: `import pypdf` funciona en `.venv`.
  - Verificación: `.venv/bin/python -c "from pypdf import PdfReader; print('ok')"`.
  - Archivos: `pyproject.toml`.

- [x] **T002** Reescribir `sofipos/icap.py` para usar `pypdf`.
  - Aceptación: sin `subprocess`/swift; extrae texto con pypdf; parsea filas `027\d{3}`; mantiene API pública y reglas Q1-Q5; 027034 queda n.d.
  - Verificación: `pytest tests/test_icap_pdf.py -q` (tras T003).
  - Archivos: `sofipos/icap.py`.

- [x] **T003** Actualizar tests ICAP a backend pypdf.
  - Aceptación: tests cubren parseo sintético, Q1-Q5, 027034, auto-detección, no sobrescritura, nombre arbitrario con contenido confirmado.
  - Verificación: `.venv/bin/python -m pytest tests/test_icap_pdf.py -q`.
  - Archivos: `tests/test_icap_pdf.py`.

- [x] **T004** Eliminar `scripts/extraer_icap_pdf.swift` y referencias muertas.
  - Aceptación: no hay referencias a swift extractor; script eliminado.
  - Verificación: `git status`; `grep -rn extraer_icap_pdf.swift sofipos tests scripts docs/specs/006-icap-pypdf`.
  - Archivos: `scripts/extraer_icap_pdf.swift`, posibles refs.

- [x] **T005** Verificación completa.
  - Aceptación: pytest/pyflakes pasan; comparar.py idéntico al libro post-005 o diffs esperadas 005 documentadas.
  - Verificación: `.venv/bin/python -m pytest -q`; `.venv/bin/pyflakes sofipos tests generar_sofipos_indicadores.py scripts`; `comparar.py`.
  - Archivos: todos los tocados.
