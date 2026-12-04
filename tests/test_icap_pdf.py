"""Pruebas del fallback ICAP desde PDF (backend pypdf)."""
from __future__ import annotations

from pathlib import Path

import pytest

from sofipos.tablero import Tablero


def _tablero(valores=None):
    return Tablero(valores=valores or {}, sector={})


TEXTO_PDF_SYNTH = """
CLASIFICACIÓN DE CAPITALIZACIÓN DE LAS SOCIEDADES FINANCIERAS POPULARES
CIFRAS AL 30 DE SEPTIEMBRE DE 2026
CONSECUTIVO CLAVE CASFIM SOCIEDAD CAPITAL NETO REQUERIMIENTOS DE CAPITAL NIVEL DE CAPITALIZACIÓN CATEGORÍA FEDERACIÓN
1 027001 Uno 2,274,652,826                   191,145,150                     1,190% 1 Atlántico Pacífico
2 027002 Dos 100,000,000                   50,000,000                     200% 1 Fine
22 027034 Capital Activo 4/ -                               -                               - n.d. Fortaleza Social
Total SOFIPOS 12,641,943,558 6,643,597,007 190%
"""


class _PaginaFake:
    def __init__(self, texto):
        self._texto = texto

    def extract_text(self):
        return self._texto


class _PdfReaderFake:
    def __init__(self, paginas):
        self.pages = [_PaginaFake(t) for t in paginas]


# --- cálculo nicap_pub ---

def test_calcular_nicap_pub_normal():
    from sofipos.icap import calcular_nicap_pub

    assert calcular_nicap_pub(2_274_652_825.73, 191_145_150.02) == 1190.01


def test_calcular_nicap_pub_redondea_dos_decimales():
    from sofipos.icap import calcular_nicap_pub

    assert calcular_nicap_pub(100.0, 3.0) == 3333.33


def test_calcular_nicap_pub_denominador_cero_o_faltante():
    from sofipos.icap import calcular_nicap_pub

    assert calcular_nicap_pub(100.0, 0.0) is None
    assert calcular_nicap_pub(100.0, None) is None
    assert calcular_nicap_pub(None, 100.0) is None
    assert calcular_nicap_pub(None, None) is None


# --- nombre / correspondencia (Q1) ---

def test_yyyymm_desde_nombre():
    from sofipos.icap import yyyymm_desde_nombre

    assert yyyymm_desde_nombre(Path("ICAP_SOFIPOS_202609.pdf")) == "202609"
    assert yyyymm_desde_nombre(Path("/tmp/ICAP_SOFIPOS_202501.PDF")) == "202501"
    assert yyyymm_desde_nombre(Path("otro.pdf")) is None


def test_validacion_correspondencia_nombre_incorrecto(tmp_path):
    from sofipos.icap import validar_correspondencia_pdf

    pdf = tmp_path / "ICAP_SOFIPOS_202608.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with pytest.raises(SystemExit):
        validar_correspondencia_pdf(pdf, "202609", {"meta": {}, "filas": []})


def test_validacion_correspondencia_nombre_arbitrario_contenido_valido(tmp_path):
    from sofipos.icap import validar_correspondencia_pdf

    pdf = tmp_path / "reporte.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    datos = {"meta": {"texto_fecha": "30 de septiembre 2026"}, "filas": [{"clave_casfim": "027001"}]}
    validar_correspondencia_pdf(pdf, "202609", datos)


def test_validacion_correspondencia_nombre_arbitrario_sin_confirmacion(tmp_path):
    from sofipos.icap import validar_correspondencia_pdf

    pdf = tmp_path / "reporte.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with pytest.raises(SystemExit):
        validar_correspondencia_pdf(pdf, "202609", {"meta": {"texto_fecha": "30 de agosto 2026"}, "filas": []})


# --- parseo pypdf ---

def test_parseo_texto_sintetico_pypdf(monkeypatch, tmp_path):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(icap, "PdfReader", lambda ruta: _PdfReaderFake([TEXTO_PDF_SYNTH]))

    reporte = icap.leer_reporte_pdf(pdf)
    datos = icap.datos_desde_reporte(reporte)
    assert datos["027001"]["capital_neto"] == 2274652826.0
    assert datos["027001"]["requerimiento"] == 191145150.0
    assert datos["027002"]["capital_neto"] == 100000000.0
    assert datos["027002"]["requerimiento"] == 50000000.0


def test_parseo_027034_nd(monkeypatch, tmp_path):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(icap, "PdfReader", lambda ruta: _PdfReaderFake([TEXTO_PDF_SYNTH]))

    datos = icap.extraer_datos_pdf(pdf)
    assert datos["027034"]["capital_neto"] is None
    assert datos["027034"]["requerimiento"] is None
    assert icap.calcular_nicap_pub(datos["027034"]["capital_neto"], datos["027034"]["requerimiento"]) is None


def test_pdf_no_parseable_error_claro(monkeypatch, tmp_path):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(icap, "PdfReader", lambda ruta: _PdfReaderFake(["sin filas utiles"]))

    with pytest.raises(SystemExit) as exc:
        icap.leer_reporte_pdf(pdf)
    assert "no contiene filas reconocibles" in str(exc.value)


def test_pdf_inexistente_o_ilegible_error_claro(monkeypatch, tmp_path):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"no pdf")

    def _boom(ruta):
        raise RuntimeError("boom")

    monkeypatch.setattr(icap, "PdfReader", _boom)
    with pytest.raises(SystemExit) as exc:
        icap.leer_reporte_pdf(pdf)
    assert "No se pudo leer el PDF ICAP" in str(exc.value)


def test_falta_pypdf_da_error_claro(monkeypatch, tmp_path):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(icap, "PdfReader", None)

    with pytest.raises(SystemExit) as exc:
        icap.extraer_texto_pdf(pdf)
    assert "pypdf" in str(exc.value)
    assert "pip install pypdf" in str(exc.value)

    with pytest.raises(SystemExit) as exc:
        icap.leer_reporte_pdf(pdf)
    assert "pypdf" in str(exc.value)


# --- aplicación / no sobrescribe / ausente (Q2, Q4, Q5) ---

def test_aplicar_fallback_no_sobrescribe_tablero(tmp_path, monkeypatch):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    tablero = _tablero({
        ("027001", "202609"): {"capital_neto": 999.0, "requerimiento": 10.0},
    })
    universo = [{"clave": "027001", "consecutivo": 1, "nombre": "Uno"}]

    reporte = {
        "meta": {"texto_fecha": "30 de septiembre 2026"},
        "filas": [{"clave_casfim": "027001", "capital_neto": 111.0, "requerimientos_capital": 22.0}],
    }
    monkeypatch.setattr(icap, "leer_reporte_pdf", lambda r: reporte)

    meta = icap.aplicar_fallback_icap(tablero, universo, {2026: (9,)}, tmp_path)
    assert tablero.valores[("027001", "202609")]["capital_neto"] == 999.0
    assert tablero.valores[("027001", "202609")]["requerimiento"] == 10.0
    # nicap_pub falta, debe calcularse con valores finales existentes
    assert tablero.valores[("027001", "202609")]["nicap_pub"] == 9990.0
    assert "202609" in meta


def test_aplicar_fallback_sociedad_ausente_en_pdf_warning_nd(tmp_path, monkeypatch, capsys):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    tablero = _tablero({("027001", "202609"): {}, ("027002", "202609"): {}})
    universo = [
        {"clave": "027001", "consecutivo": 1, "nombre": "Uno"},
        {"clave": "027002", "consecutivo": 2, "nombre": "Dos"},
    ]

    reporte = {
        "meta": {"texto_fecha": "30 de septiembre 2026"},
        "filas": [{"clave_casfim": "027001", "capital_neto": 100.0, "requerimientos_capital": 50.0}],
    }
    monkeypatch.setattr(icap, "leer_reporte_pdf", lambda r: reporte)

    icap.aplicar_fallback_icap(tablero, universo, {2026: (9,)}, tmp_path)
    captured = capsys.readouterr()
    assert "027002" in captured.out
    assert "ausente" in captured.out.lower()
    assert tablero.valores[("027002", "202609")].get("capital_neto") is None


def test_aplicar_fallback_sociedad_en_pdf_no_en_universo_warning(tmp_path, monkeypatch, capsys):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    tablero = _tablero({("027001", "202609"): {"capital_neto": None, "requerimiento": None, "nicap_pub": None}})
    universo = [{"clave": "027001", "consecutivo": 1, "nombre": "Uno"}]

    reporte = {
        "meta": {"texto_fecha": "30 de septiembre 2026"},
        "filas": [
            {"clave_casfim": "027001", "capital_neto": 100.0, "requerimientos_capital": 50.0},
            {"clave_casfim": "027999", "capital_neto": 200.0, "requerimientos_capital": 100.0},
        ],
    }
    monkeypatch.setattr(icap, "leer_reporte_pdf", lambda r: reporte)

    metas = icap.aplicar_fallback_icap(tablero, universo, {2026: (9,)}, tmp_path)
    captured = capsys.readouterr()
    assert "027999" in captured.out
    assert "no está en universo" in captured.out
    assert "se ignora" in captured.out
    assert "202609" in metas
    assert tablero.valores[("027001", "202609")]["nicap_pub"] == 200.0


def test_aplicar_fallback_auto_detecta_patron(tmp_path, monkeypatch):
    import sofipos.icap as icap

    (tmp_path / "ICAP_SOFIPOS_202609.pdf").write_bytes(b"%PDF-1.4")
    tablero = _tablero({("027001", "202609"): {"capital_neto": None, "requerimiento": None, "nicap_pub": None}})
    universo = [{"clave": "027001", "consecutivo": 1, "nombre": "Uno"}]

    reporte = {
        "meta": {"texto_fecha": "30 de septiembre 2026"},
        "filas": [{"clave_casfim": "027001", "capital_neto": 100.0, "requerimientos_capital": 50.0}],
    }
    monkeypatch.setattr(icap, "leer_reporte_pdf", lambda r: reporte)

    metas = icap.aplicar_fallback_icap(tablero, universo, {2026: (9,)}, tmp_path)
    assert "202609" in metas
    assert tablero.valores[("027001", "202609")]["nicap_pub"] == 200.0


# --- explícito / Q1 ---

def test_pdf_explicito_patron_valido_mes_seleccionado_sin_huecos(tmp_path):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    tablero = _tablero({
        ("027001", "202609"): {
            "capital_neto": 100.0,
            "requerimiento": 50.0,
            "nicap_pub": 200.0,
        },
    })
    universo = [{"clave": "027001", "consecutivo": 1, "nombre": "Uno"}]

    with pytest.raises(SystemExit) as exc:
        icap.aplicar_fallback_icap(tablero, universo, {2026: (9,)}, tmp_path, pdf_explicito=pdf)
    assert "no hay huecos ICAP" in str(exc.value)


def test_pdf_explicito_patron_valido_mes_no_seleccionado(tmp_path):
    import sofipos.icap as icap

    pdf = tmp_path / "ICAP_SOFIPOS_202608.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    tablero = _tablero({
        ("027001", "202609"): {
            "capital_neto": None,
            "requerimiento": None,
            "nicap_pub": None,
        },
    })
    universo = [{"clave": "027001", "consecutivo": 1, "nombre": "Uno"}]

    with pytest.raises(SystemExit) as exc:
        icap.aplicar_fallback_icap(tablero, universo, {2026: (9,)}, tmp_path, pdf_explicito=pdf)
    assert "no está entre los meses seleccionados" in str(exc.value)


# --- notas datos fuente (comportamiento existente) ---

def test_nota_datos_fuente_2026_con_fallback(tmp_path):
    from openpyxl import Workbook
    from sofipos.hojas.datos_fuente import escribir_datos_fuente

    wb = Workbook()
    wb.remove(wb.active)
    filas = []
    for mes in ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre"]:
        filas.append({
            "no": 1, "sofipo": "X", "anio": 2026, "mes": mes, "trimestre": "T1",
            "activos": None, "cartera_e12": None, "cartera_e3": None, "estimaciones": None,
            "ingresos_int": None, "gastos_int": None, "gastos_adm": None, "resultado_neto": None,
            "captacion": None, "captacion_prev": None, "cartera_total_prev": None,
            "capital_neto": None, "requerimiento": None, "rn_12m": None,
            "activo_prom_12m": None, "capital_prom_12m": None,
        })
    escribir_datos_fuente(wb, filas, 2026, 1, icap_fallback_meses={"202609"})
    ws = wb["Datos Fuente 2026"]
    textos = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
    joined = "\n".join(textos)
    assert "ICAP_SOFIPOS_202609.pdf" in joined
    assert "round(capital_neto / requerimiento * 100, 2)" in joined
    assert "icap_pub no se completa" in joined


def test_nota_datos_fuente_2026_sin_fallback():
    from openpyxl import Workbook
    from sofipos.hojas.datos_fuente import escribir_datos_fuente

    wb = Workbook()
    wb.remove(wb.active)
    filas = [{
        "no": 1, "sofipo": "X", "anio": 2026, "mes": "Septiembre", "trimestre": "T3",
        "activos": None, "cartera_e12": None, "cartera_e3": None, "estimaciones": None,
        "ingresos_int": None, "gastos_int": None, "gastos_adm": None, "resultado_neto": None,
        "captacion": None, "captacion_prev": None, "cartera_total_prev": None,
        "capital_neto": None, "requerimiento": None, "rn_12m": None,
        "activo_prom_12m": None, "capital_prom_12m": None,
    }]
    escribir_datos_fuente(wb, filas, 2026, 1, icap_fallback_meses=None)
    ws = wb["Datos Fuente 2026"]
    textos = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
    joined = "\n".join(textos)
    assert "Capital Neto / Requerimiento no se publican para" in joined
    assert "ICAP_SOFIPOS_202609.pdf" not in joined
