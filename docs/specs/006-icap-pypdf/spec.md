# Spec: Reemplazar extracción ICAP PDF de Swift a pypdf — V1

## Estado

`aprobada`

## Objetivo

Reemplazar el backend de extracción del PDF ICAP (spec 005) basado en `swift`+PDFKit por `pypdf`, una dependencia Python pura. El objetivo es eliminar la dependencia de macOS/`swift`, simplificar el mantenimiento y alinear la implementación con el patrón ya usado en `ciretorres/banca-multiple-indicadores` (`banca_multiple/pdf_icap.py`).

## Contexto

- Spec 005 implementó el fallback ICAP con `scripts/extraer_icap_pdf.swift` + `subprocess` desde `sofipos/icap.py`. Funciona, pero es macOS-first y el usuario prefiere `pypdf`.
- Prueba rápida con `pypdf.extract_text()` sobre `entradas/ICAP_SOFIPOS_202609.pdf` produce filas limpias por línea, anclables por `027\d{3}`, con capital, requerimiento, NICAP, categoría y federación. El caso Capital Activo `027034` aparece como `- - - n.d.`.

## Alcance

### En alcance

1. Agregar dependencia `pypdf>=5,<7` en `pyproject.toml`.
2. Reescribir `sofipos/icap.py` para extraer con `pypdf.PdfReader` + `extract_text()` y parsear filas ancladas por `027\d{3}`. Mantener la interfaz pública usada por `main.py`: `aplicar_fallback_icap(...)`, `calcular_nicap_pub(...)`, `meses_con_hueco_icap(...)` y comportamiento observable (logs, errores `SystemExit`, reglas Q1-Q5 de spec 005).
3. Eliminar `scripts/extraer_icap_pdf.swift` y el uso de `subprocess`/`swift`.
4. Actualizar tests (`tests/test_icap_pdf.py` y cualquier otro afectado) al nuevo backend. Mantener cobertura de Q1-Q5. Incluir tests de parseo con texto sintético estilo banca-multiple y, opcionalmente, integración con el PDF real saltada si no existe.
5. Actualizar docs afectadas: `docs/specs/005-icap-fallback-pdf/spec.md`/`plan.md` solo si hace falta una nota de supersesión; `README.md`/`entradas/README.md` no deberían requerir cambio funcional. Actualizar `docs/specs/README.md`.

### Fuera de alcance

- Cambiar reglas de negocio Q1-Q5 de spec 005.
- Llenar `icap_pub`.
- Parsear otros formatos ICAP que no sean el PDF CNBV actual.
- Cambiar la salida del libro más allá de lo ya esperado por spec 005.

## Comportamiento esperado

- Misma interfaz CLI: `--pdf-icap RUTA`, auto-detección `entradas/ICAP_SOFIPOS_YYYYMM.pdf`.
- Mismas reglas: no sobrescribir tablero; llenar solo `capital_neto`, `requerimiento`, `nicap_pub`; `nicap_pub = round(capital_neto/requerimiento*100, 2)`; cap/req faltante o denom 0 => `n.d.`; Q1 validación estricta; Q4 warning + `n.d.` si falta sociedad en PDF.
- Errores claros: PDF inexistente, PDF no parseable, fecha/mes no confirmable, `pypdf` no disponible (debería estar por dependencia, pero error claro si falta).
- Portátil: funciona en macOS/Linux/Windows siempre que esté instalado `pypdf`.

## Diseño técnico

```python
from pypdf import PdfReader

def extraer_texto_pdf(ruta: Path) -> str:
    lector = PdfReader(str(ruta))
    return "\n".join((pagina.extract_text() or "") for pagina in lector.pages)
```

Parseo propuesto:
- Anclar filas por regex con `027\d{3}`.
- Extraer capital neto, requerimiento y NICAP desde tokens numéricos/`-`/`n.d.` de la fila.
- Normalizar números quitando comas; NICAP puede venir como `1,022%`.
- Derivar `nicap_pub` por cálculo Q4/005, no confiando en el redondeo visual del PDF.
- Confirmar mes por nombre `ICAP_SOFIPOS_YYYYMM.pdf` y/o texto del PDF que contenga mes/año objetivo (Q1).

## Criterios de aceptación

- [ ] `pyproject.toml` incluye `pypdf>=5,<7`.
- [ ] `sofipos/icap.py` ya no usa `subprocess`/`swift`; usa `pypdf`.
- [ ] `scripts/extraer_icap_pdf.swift` eliminado.
- [ ] `pytest` pasa; `pyflakes` limpio.
- [ ] `scripts/comparar.py` contra baseline pre-cambio produce resultado idéntico o solo diferencias ya documentadas por spec 005 (idealmente idéntico, porque el comportamiento funcional no cambia).
- [ ] El fallback ICAP sigue funcionando para `ICAP_SOFIPOS_202609.pdf` con las mismas 306 diferencias esperadas frente al baseline sin fallback.
- [ ] Tests cubren parseo sintético, Q1-Q5, y caso 027034 n.d.

## Riesgos

- `pypdf.extract_text()` puede variar por versión/PDF; mitigar con parser tolerante anclado en `027\d{3}` y tests de texto sintético.
- El texto extraído del PDF real ya se vio limpio, pero hay que confirmar robustez ante espacios múltiples y notas al pie.

## Preguntas abiertas

Ninguna, salvo confirmación del usuario para proceder con spec 006.