"""Pruebas del selector de años ``parse_anios`` de la CLI."""

import pytest

from sofipos.config import ANIOS
from sofipos.main import parse_anios


def test_sin_texto_devuelve_todos_los_anios():
    """Devuelve la configuración completa cuando no se especifican años."""
    assert parse_anios(None) == ANIOS


def test_anio_unico():
    """Devuelve el año indicado con los meses definidos en la configuración."""
    assert parse_anios("2026") == {2026: ANIOS[2026]}


def test_rango_de_anios():
    """Devuelve todos los años, inclusive, dentro del rango indicado."""
    assert parse_anios("2024-2026") == {
        anio: ANIOS[anio] for anio in (2024, 2025, 2026)
    }


def test_anio_fuera_de_la_config():
    """Lanza ``SystemExit`` si el año no está definido en ``ANIOS``."""
    with pytest.raises(SystemExit):
        parse_anios("2027")


def test_formato_invalido():
    """Lanza ``SystemExit`` si el texto no tiene un formato de año válido."""
    with pytest.raises(SystemExit):
        parse_anios("dieciséis")


def test_pdf_icap_inexistente_da_systemexit(tmp_path, monkeypatch):
    """--pdf-icap inexistente debe fallar con error claro antes de generar."""
    from sofipos import main

    inexistente = tmp_path / "no_existe.pdf"
    monkeypatch.setattr("sys.argv", ["prog", "--pdf-icap", str(inexistente)])
    with pytest.raises(SystemExit) as exc:
        main.main()
    assert "pdf-icap" in str(exc.value).lower() or "no existe" in str(exc.value).lower()


def test_help_muestra_pdf_icap(capsys):
    """--help debe documentar --pdf-icap."""
    from sofipos import main

    import sys
    old_argv = sys.argv
    sys.argv = ["prog", "--help"]
    try:
        with pytest.raises(SystemExit) as exc:
            main.main()
        assert exc.value.code == 0
    finally:
        sys.argv = old_argv
    out = capsys.readouterr().out
    assert "--pdf-icap" in out


def test_pdf_icap_existente_pasa_validacion_temprana(tmp_path, monkeypatch):
    """Un --pdf-icap existente no debe fallar por existencia; falla después por entradas faltantes."""
    from sofipos import main

    pdf = tmp_path / "ICAP_SOFIPOS_202609.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    entradas = tmp_path / "entradas_vacias"
    entradas.mkdir()
    monkeypatch.setattr("sys.argv", ["prog", "--pdf-icap", str(pdf), "--entradas", str(entradas)])
    with pytest.raises(SystemExit) as exc:
        main.main()
    msg = str(exc.value).lower()
    assert "pdf-icap" not in msg
    assert "faltan archivos" in msg or "no existe" not in msg
