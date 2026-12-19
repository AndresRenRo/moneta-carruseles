#!/usr/bin/env python3
"""País Lector · revisar las reglas de cada pieza, sin IA.

Corre antes que el Revisor (Agente 2) sobre las filas de la Hoja maestra de producción en «Por verificar»
y valida las reglas que ya están escritas en las páginas de los agentes. Escribe el resultado en la columna
«Reglas»: «OK (fecha)» o «Falla (fecha): …». Si falla, agrega el motivo a «Notas». No cambia el Estado:
el Revisor no pasa a Propuesta ninguna fila cuya columna Reglas no diga OK.

Reglas:
  1. Título de 3 a 7 palabras, con mayúscula inicial y sin punto final.
  2. La portada (primera lámina) no empieza con una fecha ni con el nombre del autor del cierre.
  3. Láminas de texto propio de 45 palabras o menos (las de verso y la del texto que pega Andrés no cuentan).
  4. Cero rayas largas (—).
  5. Cero hashtags en Texto y Caption.
  6. Nada de «¿sabías que…?».
  7. Cierre con «Mándaselo a…» (solo piezas Automáticas; Literatura en pantalla cierra solo con el logo, como Ozymandias).
  8. «Fuentes:» con al menos un enlace en Notas (sin contar las líneas «Reglas: …» que deja este script).
  9. Número de láminas según el molde de su sección (Agente 1, «Moldes»): poema y versos de 3 a 6; Lee esto
     de 12 a 16; Literatura en pantalla de 10 a 13; Explainers, Cartas y diarios y Biografía de 5 a 15.
  10. Sección automática sin molde ganador (Citas, Palabras con autor, Prohibido, Mi primera chamba,
      Primeras líneas, Perdido en la traducción): falla.
Avisos (no frenan): «comenta PALABRA y te lo mando» (solo vale para un regalo real que pida Andrés).
El lugar del texto completo que pega Andrés ([TEXTO COMPLETO: lo pega Andrés]) no es falla: se anota como aviso.

Uso:
  python3 publicar/revisar.py                 revisa las filas en «Por verificar» y escribe en Notion
  python3 publicar/revisar.py --seco          solo imprime
  python3 publicar/revisar.py --estado Propuesta   revisa otro estado
  python3 publicar/revisar.py --archivo f.json     revisa filas de un JSON local (lista de objetos con
                                                    Título, Texto, Caption, Notas y Autoría), sin Notion
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import unicodedata

MAX_PALABRAS = 45
PLACEHOLDER = "[TEXTO COMPLETO: lo pega Andrés]"
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
# Láminas por sección, copiadas de los ganadores de 2026 (Agente 1, «Moldes»).
LAMINAS = {"Recomendación de poema": (3, 6), "Versos": (3, 6), "Lee esto": (12, 16), "Literatura en pantalla": (10, 13),
           "Explainers (sin nombre)": (5, 15), "Cartas y diarios": (5, 15), "Biografía": (5, 15)}
SIN_MANDASELO = {"Literatura en pantalla"}     # el molde de Ozymandias cierra solo con el logo
SIN_MOLDE = {"Citas", "Palabras con autor", "Prohibido", "Mi primera chamba", "Primeras líneas", "Perdido en la traducción"}
ARTICULOS = {"el", "la", "los", "las", "un", "una", "lo", "mi", "tu", "su", "por", "para", "si", "no", "y", "a", "de", "en"}


def sin_acentos(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def laminas(texto):
    return [x.strip() for x in re.split(r"\n\s*---\s*\n?", "\n" + (texto or "") + "\n") if x.strip()]


def es_verso(lam):
    """Una lámina de poema: 3 o más renglones de largo de verso. Admite versos largos como los de Whitman
    (promedio de hasta 90 caracteres, ninguno de más de 140); un párrafo de prosa no pasa."""
    renglones = [r for r in lam.splitlines() if r.strip()]
    if len(renglones) < 3:
        return False
    return sum(len(r) for r in renglones) / len(renglones) <= 90 and max(len(r) for r in renglones) <= 140


def autor_del_cierre(ultima):
    """«Antonio Machado, «Proverbios…», 1912.» → «Antonio Machado»."""
    primera = (ultima or "").strip().splitlines()[0] if (ultima or "").strip() else ""
    m = re.match(r"([^,«\"]+),", primera)
    return m.group(1).strip() if m else ""


def sin_reglas(notas):
    """Notas sin las líneas «Reglas: …» que escribió este script en corridas anteriores."""
    return "\n".join(ln for ln in (notas or "").splitlines() if not ln.strip().startswith("Reglas:")).strip()


def revisar(f):
    """f: dict con Título, Texto, Caption, Notas, Autoría y, opcional, Sección. Devuelve (fallas, avisos)."""
    fallas, avisos = [], []
    titulo = (f.get("Título") or "").strip()
    palabras = titulo.split()
    if not 3 <= len(palabras) <= 7:
        fallas.append(f"el título tiene {len(palabras)} palabras (van de 3 a 7)")
    if titulo and not titulo[0].isupper() and not titulo[0] in "¿¡«\"":
        fallas.append("el título no empieza con mayúscula")
    if titulo.endswith("."):
        fallas.append("el título termina en punto")

    lams = laminas(f.get("Texto"))
    if not lams:
        fallas.append("Texto vacío")
        return fallas, avisos
    portada = lams[0]
    p0 = sin_acentos(portada)
    if re.match(r"^\s*(en\s+)?(\d{1,2}\s+de\s+(" + "|".join(MESES) + r")|\d{3,4}\b)", p0):
        fallas.append("la portada empieza con una fecha")
    autor = autor_del_cierre(lams[-1]) if len(lams) > 1 else ""
    if autor:
        primeras = " ".join(p0.split()[:3])
        apellido = sin_acentos(autor.split()[-1])
        if apellido and len(apellido) > 2 and apellido in primeras:
            fallas.append(f"la portada empieza con el nombre del autor ({autor})")
    else:
        w = portada.split()
        if len(w) >= 2 and w[0][:1].isupper() and w[1][:1].isupper() and sin_acentos(w[0]) not in ARTICULOS:
            avisos.append("la portada parece empezar con un nombre propio")

    for i, lam in enumerate(lams[1:], 2):
        if PLACEHOLDER.lower() in lam.lower():
            avisos.append(f"lámina {i}: falta el texto completo que pega Andrés")
            continue
        if es_verso(lam):
            continue
        n = len(re.findall(r"\w+", lam))
        if n > MAX_PALABRAS:
            fallas.append(f"lámina {i} tiene {n} palabras (máximo {MAX_PALABRAS})")

    todo = "\n".join([f.get("Texto") or "", f.get("Caption") or "", titulo])
    if "—" in todo:
        fallas.append("tiene rayas largas (—)")
    if re.search(r"(^|\s)#\w", (f.get("Texto") or "") + "\n" + (f.get("Caption") or "")):
        fallas.append("tiene hashtags")
    if "sabias que" in sin_acentos(todo):
        fallas.append("usa «¿sabías que…?»")
    if (f.get("Autoría") or "Automática") == "Automática" and f.get("Sección") not in SIN_MANDASELO and "mandaselo" not in sin_acentos(lams[-1] + "\n" + (lams[-2] if len(lams) > 1 else "")):
        fallas.append("el cierre no tiene «Mándaselo a…»")
    notas = sin_reglas(f.get("Notas"))
    if "fuentes" not in sin_acentos(notas) or "http" not in notas:
        fallas.append("Notas no tiene «Fuentes:» con enlaces")
    seccion = f.get("Sección")
    if seccion and (f.get("Autoría") or "Automática") == "Automática":
        if seccion in SIN_MOLDE:
            fallas.append(f"«{seccion}» no tiene molde ganador en 2026 (ver Agente 1, «Moldes»)")
        elif seccion in LAMINAS:
            lo, hi = LAMINAS[seccion]
            if not lo <= len(lams) <= hi:
                fallas.append(f"tiene {len(lams)} láminas ({seccion}: de {lo} a {hi})")
    if re.search(r"(?i:\bcomenta)\s+(?:[«\"“'][^»\"”'\n]{2,20}[»\"”']|[A-ZÁÉÍÓÚÑ]{3,}\b)", (f.get("Texto") or "") + "\n" + (f.get("Caption") or "")):
        avisos.append("pide «comenta PALABRA»: solo vale si Andrés lo pidió para un regalo real")
    return fallas, avisos


def texto_resultado(fallas, avisos, hoy):
    if fallas:
        r = f"Falla ({hoy}): " + "; ".join(fallas) + "."
    else:
        r = f"OK ({hoy})."
    if avisos:
        r += " Avisos: " + "; ".join(avisos) + "."
    return r


# ------------------------------------------------------------------ Notion
def con_notion(estado, seco):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import publicar as base  # noqa: E402
    import paislector as pl  # noqa: E402
    hoy = dt.datetime.now(base.TZ).strftime("%Y-%m-%d")
    filtro = {"property": "Estado", "status": {"equals": estado}}
    filas, cursor = [], None
    while True:
        cuerpo = {"filter": filtro, "page_size": 100}
        if cursor:
            cuerpo["start_cursor"] = cursor
        r = base.n_req("POST", f"/data_sources/{pl.DATA_SOURCE}/query", json=cuerpo)
        filas += r.get("results", [])
        if not r.get("has_more"):
            break
        cursor = r["next_cursor"]
    base.log(f"{len(filas)} filas en «{estado}».")
    malas = 0
    for p in filas:
        a = (p["properties"].get("Autoría") or {}).get("select")
        sec = (p["properties"].get("Sección") or {}).get("select")
        f = {k: base.texto_prop(p, k) for k in ("Título", "Texto", "Caption", "Notas")}
        f["Autoría"] = a["name"] if a else "Automática"
        f["Sección"] = sec["name"] if sec else None
        fallas, avisos = revisar(f)
        res = texto_resultado(fallas, avisos, hoy)
        malas += bool(fallas)
        base.log(f"{pl.titulo(p)}: {res}")
        if seco:
            continue
        props = {"Reglas": {"rich_text": [{"type": "text", "text": {"content": res[:1900]}}]}}
        previo = sin_reglas(f["Notas"])          # la línea «Reglas:» se reemplaza, nunca se acumula
        nota = previo + ("\n" if previo and fallas else "") + ("Reglas: " + res if fallas else "")
        if nota != (f["Notas"] or "").strip():
            props["Notas"] = {"rich_text": [{"type": "text", "text": {"content": nota[i:i + 1900]}} for i in range(0, len(nota), 1900)][:100]}
        base.n_req("PATCH", f"/pages/{p['id']}", json={"properties": props})
    base.log(f"Con fallas: {malas} de {len(filas)}.")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--estado", default="Por verificar")
    ap.add_argument("--archivo")
    a = ap.parse_args()
    if a.archivo:
        hoy = dt.date.today().isoformat()
        filas = json.loads(pathlib.Path(a.archivo).read_text(encoding="utf-8"))
        malas = 0
        for f in filas:
            fallas, avisos = revisar(f)
            malas += bool(fallas)
            print(f"{f.get('Título')}: {texto_resultado(fallas, avisos, hoy)}")
        return 1 if malas else 0
    return con_notion(a.estado, a.seco)


if __name__ == "__main__":
    sys.exit(main())
