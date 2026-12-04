"""Fallback de datos ICAP desde PDFs publicados por la CNBV."""
from __future__ import annotations

import re
from pathlib import Path

try:
    from pypdf import PdfReader
except Exception:  # pragma: no cover - dependencia requerida en runtime
    PdfReader = None

from .tablero import Tablero
from .utilidades import fecha_mes, normalizar_clave

PATRON_ICAP = re.compile(r"ICAP_SOFIPOS_(\d{6})\.pdf$", re.I)
CAMPOS_ICAP = ("capital_neto", "requerimiento", "nicap_pub")

_MESES_ES = {
    "01": "enero", "02": "febrero", "03": "marzo", "04": "abril",
    "05": "mayo", "06": "junio", "07": "julio", "08": "agosto",
    "09": "septiembre", "10": "octubre", "11": "noviembre", "12": "diciembre",
}

# Fila: consecutivo, clave 027xxx, nombre, cap, req, nicap%, categoría, federación.
_RE_FILA = re.compile(
    r"^\s*\d+\s+(?P<clave>027\d{3})\s+(?P<nombre>.+?)\s+"
    r"(?P<cap>-|[\d,]+(?:\.\d+)?)\s+"
    r"(?P<req>-|[\d,]+(?:\.\d+)?)\s+"
    r"(?P<nicap>-|n\.d\.|[\d,]+(?:\.\d+)?%)\s+"
    r"(?P<cat>-|n\.d\.|\d+)\s+"
    r"(?P<fed>.+?)\s*$",
    re.I,
)


def yyyymm_desde_nombre(ruta: Path) -> str | None:
    m = PATRON_ICAP.search(ruta.name)
    return m.group(1) if m else None


fecha_de_nombre = yyyymm_desde_nombre


def pdf_icap_esperado(dir_entradas: Path, yyyymm: str) -> Path:
    return dir_entradas / f"ICAP_SOFIPOS_{yyyymm}.pdf"


def calcular_nicap_pub(capital_neto: float | None, requerimiento: float | None) -> float | None:
    if capital_neto is None or requerimiento is None or requerimiento == 0:
        return None
    return round(capital_neto / requerimiento * 100, 2)


def _a_monto(valor) -> float | None:
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip()
    if not s or s.lower() in {"-", "n.d.", "nd"}:
        return None
    s = s.replace(",", "").replace("$", "").replace(" ", "").replace("%", "")
    if s in {"", "-"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def extraer_texto_pdf(ruta: Path) -> str:
    if PdfReader is None:
        raise SystemExit(
            "Falta la dependencia 'pypdf' para leer PDFs ICAP. "
            "Instálala con: pip install pypdf"
        )
    try:
        lector = PdfReader(str(ruta))
    except Exception as e:
        raise SystemExit(f"No se pudo leer el PDF ICAP {ruta}: {e}") from e
    partes = []
    for pagina in lector.pages:
        try:
            partes.append(pagina.extract_text() or "")
        except Exception as e:
            raise SystemExit(f"No se pudo extraer texto del PDF ICAP {ruta}: {e}") from e
    return "\n".join(partes)


def _mes_confirmado_en_texto(texto: str, yyyymm_esperado: str) -> bool:
    t = (texto or "").lower()
    if yyyymm_esperado in t:
        return True
    anio = yyyymm_esperado[:4]
    mes = _MESES_ES.get(yyyymm_esperado[4:6], "")
    if mes and anio in t and mes in t:
        return True
    m = re.search(r"\b(\d{2})[/-](20\d{2})\b", t)
    if m and f"{m.group(2)}{m.group(1)}" == yyyymm_esperado:
        return True
    return False


def _parsear_filas(texto: str) -> list[dict]:
    filas = []
    for linea in texto.splitlines():
        m = _RE_FILA.match(linea)
        if not m:
            continue
        cap = _a_monto(m.group("cap"))
        req = _a_monto(m.group("req"))
        nicap_raw = _a_monto(m.group("nicap"))
        filas.append({
            "clave_casfim": m.group("clave"),
            "sociedad": m.group("nombre").strip(),
            "capital_neto": cap,
            "requerimientos_capital": req,
            "nicap_raw": nicap_raw,
            "categoria": m.group("cat").strip(),
            "federacion": m.group("fed").strip(),
        })
    return filas


def leer_reporte_pdf(ruta: Path) -> dict:
    """Lee el PDF ICAP con pypdf y devuelve reporte con metadatos y filas."""
    texto = extraer_texto_pdf(ruta)
    filas = _parsear_filas(texto)
    if not filas:
        raise SystemExit(f"El PDF ICAP no contiene filas reconocibles: {ruta}")
    meta = {"texto": texto, "texto_fecha": texto}
    # Intenta extraer fecha visible para validación Q1.
    m_fecha = re.search(
        r"CIFRAS\s+AL\s+\d{1,2}\s+DE\s+([A-ZÁÉÍÓÚÑ]+)\s+DE\s+(20\d{2})",
        texto,
        re.I,
    )
    if m_fecha:
        meta["texto_fecha"] = f"{m_fecha.group(1)} {m_fecha.group(2)}"
    return {"meta": meta, "filas": filas, "texto": texto}


def datos_desde_reporte(reporte: dict) -> dict[str, dict[str, float | None]]:
    filas = reporte.get("filas") or []
    datos: dict[str, dict[str, float | None]] = {}
    for fila in filas:
        if not isinstance(fila, dict):
            continue
        clave_raw = fila.get("clave_casfim") or fila.get("clave") or fila.get("institucion")
        if clave_raw is None:
            continue
        clave = normalizar_clave(clave_raw)
        if not clave or clave == "000000":
            continue
        capital = _a_monto(fila.get("capital_neto"))
        req = _a_monto(fila.get("requerimientos_capital", fila.get("requerimiento")))
        datos[clave] = {"capital_neto": capital, "requerimiento": req}
    if not datos:
        raise SystemExit("El PDF ICAP no produjo datos reconocibles de capital/requerimiento")
    return datos


def extraer_datos_pdf(ruta: Path) -> dict[str, dict[str, float | None]]:
    return datos_desde_reporte(leer_reporte_pdf(ruta))


def extraer_metadatos_pdf(ruta: Path) -> dict:
    return leer_reporte_pdf(ruta).get("meta") or {}


def validar_correspondencia_pdf(ruta: Path, yyyymm_esperado: str, datos: dict | None = None) -> None:
    nombre_ym = yyyymm_desde_nombre(ruta)
    if nombre_ym is not None:
        if nombre_ym != yyyymm_esperado:
            raise SystemExit(
                f"El PDF ICAP {ruta} corresponde a {nombre_ym}, no al mes esperado {yyyymm_esperado}."
            )
        return

    reporte = datos or {}
    meta = reporte.get("meta") if isinstance(reporte, dict) else {}
    meta = meta if isinstance(meta, dict) else {}
    textos = [str(meta.get(k, "")) for k in ("texto_fecha", "fecha", "titulo", "texto")]
    textos.append(" ".join(str(x) for x in meta.values() if isinstance(x, (str, int, float))))
    if any(_mes_confirmado_en_texto(tx, yyyymm_esperado) for tx in textos):
        return
    raise SystemExit(
        f"No se pudo confirmar que el PDF ICAP {ruta} corresponda al mes {yyyymm_esperado}. "
        "Usa un nombre ICAP_SOFIPOS_YYYYMM.pdf o un PDF cuyo contenido identifique el mes."
    )


validar_correspondencia_mes = validar_correspondencia_pdf


def meses_con_hueco_icap(
    tablero: Tablero,
    universo_datos: list[dict],
    anios_sel: dict[int, tuple[int, ...]],
) -> set[str]:
    candidatos: set[str] = set()
    for anio, meses in anios_sel.items():
        for mes in meses:
            yyyymm = fecha_mes(anio, mes)
            for reg in universo_datos:
                clave = reg["clave"]
                v = tablero.valores.get((clave, yyyymm))
                if v is None:
                    continue
                if any(v.get(c) is None for c in CAMPOS_ICAP):
                    candidatos.add(yyyymm)
                    break
    return candidatos


def aplicar_fallback_icap(
    tablero: Tablero,
    universo_datos: list[dict],
    anios_sel: dict[int, tuple[int, ...]],
    dir_entradas: Path,
    pdf_explicito: Path | None = None,
) -> dict[str, dict]:
    candidatos = meses_con_hueco_icap(tablero, universo_datos, anios_sel)
    if not candidatos and pdf_explicito is None:
        return {}

    metas: dict[str, dict] = {}
    universo_claves = {r["clave"] for r in universo_datos}
    meses_sel = {fecha_mes(a, m) for a, ms in anios_sel.items() for m in ms}
    meses_objetivo = set(candidatos)

    explicito_ym = None
    explicito_reporte = None
    explicito_datos = None
    if pdf_explicito is not None:
        explicito_ym = yyyymm_desde_nombre(pdf_explicito)
        if explicito_ym is not None:
            if explicito_ym not in meses_sel:
                raise SystemExit(
                    f"El PDF ICAP explícito {pdf_explicito} corresponde a {explicito_ym}, "
                    "que no está entre los meses seleccionados."
                )
            if explicito_ym not in candidatos:
                raise SystemExit(
                    f"El PDF ICAP explícito {pdf_explicito} corresponde a {explicito_ym}, "
                    "pero no hay huecos ICAP en tablero para ese mes."
                )
            meses_objetivo.add(explicito_ym)
        else:
            try:
                explicito_reporte = leer_reporte_pdf(pdf_explicito)
                explicito_datos = datos_desde_reporte(explicito_reporte)
            except SystemExit:
                raise
            except Exception as e:
                raise SystemExit(f"No se pudo procesar el PDF ICAP {pdf_explicito}: {e}") from e
            confirmado = None
            for ym in sorted(meses_sel):
                try:
                    validar_correspondencia_pdf(pdf_explicito, ym, explicito_reporte)
                    confirmado = ym
                    break
                except SystemExit:
                    continue
            if confirmado is None:
                raise SystemExit(
                    f"No se pudo confirmar que el PDF ICAP {pdf_explicito} corresponda a un mes seleccionado."
                )
            if confirmado not in candidatos:
                raise SystemExit(
                    f"El PDF ICAP explícito {pdf_explicito} corresponde a {confirmado}, "
                    "pero no hay huecos ICAP en tablero para ese mes."
                )
            meses_objetivo.add(confirmado)
            explicito_ym = confirmado

    for yyyymm in sorted(meses_objetivo):
        ruta = None
        if pdf_explicito is not None and explicito_ym == yyyymm:
            ruta = pdf_explicito
        if ruta is None:
            esperado = pdf_icap_esperado(dir_entradas, yyyymm)
            if esperado.exists():
                ruta = esperado
        if ruta is None:
            continue

        # Una sola lectura por PDF.
        if ruta == pdf_explicito and explicito_datos is not None and explicito_reporte is not None:
            reporte = explicito_reporte
            datos = explicito_datos
        else:
            try:
                reporte = leer_reporte_pdf(ruta)
                datos = datos_desde_reporte(reporte)
            except SystemExit:
                raise
            except Exception as e:
                raise SystemExit(f"No se pudo procesar el PDF ICAP {ruta}: {e}") from e

        validar_correspondencia_pdf(ruta, yyyymm, reporte)

        completadas = 0
        ausentes = []
        for reg in universo_datos:
            clave = reg["clave"]
            v = tablero.valores.get((clave, yyyymm))
            if v is None:
                continue
            faltaba = any(v.get(c) is None for c in CAMPOS_ICAP)
            fila_pdf = datos.get(clave)
            if fila_pdf is None:
                if faltaba:
                    ausentes.append(clave)
                continue
            if v.get("capital_neto") is None and fila_pdf.get("capital_neto") is not None:
                v["capital_neto"] = fila_pdf["capital_neto"]
            if v.get("requerimiento") is None and fila_pdf.get("requerimiento") is not None:
                v["requerimiento"] = fila_pdf["requerimiento"]
            if v.get("nicap_pub") is None:
                nicap = calcular_nicap_pub(v.get("capital_neto"), v.get("requerimiento"))
                if nicap is not None:
                    v["nicap_pub"] = nicap
            if faltaba and not any(v.get(c) is None for c in CAMPOS_ICAP):
                completadas += 1

        for clave in ausentes:
            print(f"  ADVERTENCIA ICAP {yyyymm}: {clave} ausente en PDF {ruta.name}; se conserva n.d.")

        for clave_pdf in datos:
            if clave_pdf not in universo_claves:
                print(f"  ADVERTENCIA ICAP {yyyymm}: {clave_pdf} en PDF no está en universo; se ignora.")

        metas[yyyymm] = {
            "ruta": str(ruta),
            "completadas": completadas,
            "ausentes": ausentes,
        }
        print(f"  ICAP fallback {yyyymm}: {ruta} · {completadas} sociedades completadas")

    sin_pdf = sorted(ym for ym in candidatos if ym not in metas)
    if sin_pdf:
        muestra = ", ".join(sin_pdf[:6])
        suf = "" if len(sin_pdf) <= 6 else f", ... (+{len(sin_pdf)-6})"
        print(f"  ICAP fallback: sin PDF para {muestra}{suf}; se conserva n.d.")

    if pdf_explicito is not None:
        nombre_ym = yyyymm_desde_nombre(pdf_explicito)
        if nombre_ym and nombre_ym not in metas:
            sel = {fecha_mes(a, m) for a, ms in anios_sel.items() for m in ms}
            if nombre_ym not in sel:
                raise SystemExit(
                    f"El PDF ICAP explícito {pdf_explicito} corresponde a {nombre_ym}, "
                    "que no está entre los meses seleccionados."
                )

    return metas
