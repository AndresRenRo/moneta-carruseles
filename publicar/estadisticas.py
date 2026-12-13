#!/usr/bin/env python3
"""País Lector · estadísticas de Instagram.

Cada día lee las estadísticas de los posts recientes de @unpaislector y las escribe en
«Resultados» de la fila de la «Hoja maestra de producción» cuyo «Enlace» es ese post: una línea
a las 48 horas y otra a los 7 días (alcance, me gusta, comentarios, guardados, compartidos,
vistas, seguidores ganados y visitas al perfil). Cada línea se escribe una sola vez.
Instagram no da clics por post; las visitas al perfil son lo más cercano.
Con --reporte crea además una página en Notion, dentro de «Producción de contenido», con lo que
más se guardó y compartió, humanas contra automáticas y cómo va cada sección.

Secretos: PL_IG_TOKEN (con instagram_manage_insights), NOTION_TOKEN.
Variables: PL_IG_USUARIO (por defecto unpaislector), PL_IG_USER_ID (opcional),
           PL_REPORTE_PADRE (página donde se crean los reportes).

Uso:
  python3 publicar/estadisticas.py               escribe en Notion las líneas de 48 h y 7 días que falten
  python3 publicar/estadisticas.py --reporte     además crea el reporte semanal
  python3 publicar/estadisticas.py --seco        solo imprime, no escribe en Notion
"""
import argparse
import datetime as dt
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import publicar as base  # noqa: E402
import paislector as pl  # noqa: E402

DIAS = int(os.environ.get("PL_DIAS", "35"))
PADRE = os.environ.get("PL_REPORTE_PADRE", "434922db826c8158bfa9d755ffeff985")   # 🌐 País Lector / Producción de contenido
CORTES = [("48 h", dt.timedelta(hours=48)), ("7 días", dt.timedelta(days=7))]
METRICAS = ["reach", "views", "saved", "shares", "comments", "likes", "total_interactions", "follows", "profile_visits"]
log = base.log


def codigo(url):
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", url or "")
    return m.group(1) if m else None


# ------------------------------------------------------------------ Instagram
def posts_recientes(uid, desde):
    out = []
    params = {"fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count", "limit": 50}
    for _ in range(20):
        j = base.ig("GET", f"/{uid}/media", **params)
        for m in j.get("data", []):
            t = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            if t < desde:
                return out
            m["_t"] = t
            out.append(m)
        pag = j.get("paging", {})
        if not pag.get("next"):
            break
        params["after"] = pag["cursors"]["after"]
    return out


def insights(mid):
    """Pide todas las métricas; si la API rechaza alguna, las pide una por una y salta las que no aplican."""
    def leer(ms):
        j = base.ig("GET", f"/{mid}/insights", metric=",".join(ms))
        return {d["name"]: (d.get("values") or [{}])[0].get("value", d.get("total_value", {}).get("value")) for d in j.get("data", [])}
    try:
        return leer(METRICAS)
    except RuntimeError:
        res = {}
        for m in METRICAS:
            try:
                res.update(leer([m]))
            except RuntimeError:
                pass
        return res


# ------------------------------------------------------------------ Notion
def filas_con_instagram():
    """{código del post: fila} de la Hoja maestra de producción, por la columna «Enlace»."""
    filtro = {"property": "Enlace", "url": {"contains": "instagram.com"}}
    filas, cursor = {}, None
    while True:
        cuerpo = {"filter": filtro, "page_size": 100}
        if cursor:
            cuerpo["start_cursor"] = cursor
        r = base.n_req("POST", f"/data_sources/{pl.DATA_SOURCE}/query", json=cuerpo)
        for p in r.get("results", []):
            c = codigo(p["properties"].get("Enlace", {}).get("url"))
            if c:
                filas[c] = p
        if not r.get("has_more"):
            return filas
        cursor = r["next_cursor"]


def seccion(p):
    s = p["properties"].get("Sección", {}).get("select") if p else None
    return s["name"] if s else "Sin sección"


def autoria(p):
    a = p["properties"].get("Autoría", {}).get("select") if p else None
    return a["name"] if a else "Sin marcar"


def linea(corte, s, hoy):
    n = lambda k: f"{s[k]:,}" if s.get(k) is not None else "s/d"  # noqa: E731
    return (f"Instagram {corte} ({hoy}): alcance {n('reach')} · me gusta {n('likes')} · comentarios {n('comments')}"
            f" · guardados {n('saved')} · compartidos {n('shares')} · vistas {n('views')}"
            f" · seguidores ganados {n('follows')} · visitas al perfil {n('profile_visits')}")


def pendientes(p, edad):
    """Cortes (48 h, 7 días) que ya pasaron y todavía no tienen su línea en «Resultados»."""
    hay = base.texto_prop(p, "Resultados")
    vencidos = [c for c, t in CORTES if edad >= t]
    ultimo = vencidos[-1:]          # si ya pasaron los 7 días, la de 48 h ya no sería de 48 h: solo se escribe la de 7 días
    return [c for c in (vencidos if edad < CORTES[-1][1] else ultimo) if f"Instagram {c} (" not in hay]


def escribir(p, lineas):
    previo = base.texto_prop(p, "Resultados").strip()
    texto = "\n".join(([previo] if previo else []) + lineas)
    props = {"Resultados": {"rich_text": [{"type": "text", "text": {"content": texto[i:i + 1900]}}
                                          for i in range(0, len(texto), 1900)][:100]}}
    base.n_req("PATCH", f"/pages/{p['id']}", json={"properties": props})


# ------------------------------------------------------------------ reporte
def tasa(s):
    a = s.get("reach") or 0
    return ((s.get("saved") or 0) + (s.get("shares") or 0)) / a if a else 0.0


def nombre_post(m, fila):
    if fila:
        return pl.titulo(fila)[:70]
    cap = (m.get("caption") or "").strip().splitlines()
    return (cap[0] if cap else m["permalink"])[:70]


def txt(s, url=None, negrita=False):
    t = {"type": "text", "text": {"content": s}}
    if url:
        t["text"]["link"] = {"url": url}
    if negrita:
        t["annotations"] = {"bold": True}
    return t


def tabla(encabezados, filas):
    def fila(celdas):
        return {"type": "table_row", "table_row": {"cells": [c if isinstance(c, list) else [txt(str(c))] for c in celdas]}}
    return {"type": "table", "table": {"table_width": len(encabezados), "has_column_header": True, "has_row_header": False,
                                        "children": [fila([[txt(e, negrita=True)] for e in encabezados])] + [fila(f) for f in filas]}}


def bloque(tipo, texto):
    return {"type": tipo, tipo: {"rich_text": [txt(texto)]}}


def reporte(datos, cuenta_info, ahora):
    semana = [d for d in datos if d["m"]["_t"] >= ahora - dt.timedelta(days=7)]
    mes = [d for d in datos if d["m"]["_t"] >= ahora - dt.timedelta(days=30)]
    suma = lambda ds, k: sum((d["s"].get(k) or 0) for d in ds)  # noqa: E731
    bloques = [bloque("paragraph",
                      f"Últimos 7 días: {len(semana)} posts, alcance sumado {suma(semana, 'reach'):,}, "
                      f"{suma(semana, 'saved'):,} guardados, {suma(semana, 'shares'):,} compartidos, "
                      f"{suma(semana, 'follows'):,} seguidores ganados desde los posts. "
                      f"La cuenta tiene {cuenta_info.get('followers_count', 0):,} seguidores. "
                      "La tasa es (guardados + compartidos) entre alcance: dice qué tanto la gente quiso quedarse o pasar la pieza.")]

    top = sorted(mes, key=lambda d: tasa(d["s"]), reverse=True)
    bloques.append(bloque("heading_2", "Lo que más se guardó y compartió (últimos 30 días)"))
    bloques.append(tabla(["Post", "Sección", "Alcance", "Guardados", "Compartidos", "Tasa"],
                         [[[txt(nombre_post(d["m"], d["fila"]), d["m"]["permalink"])], seccion(d["fila"]) if d["fila"] else "Sin fila",
                           f"{d['s'].get('reach', 0):,}", f"{d['s'].get('saved', 0):,}", f"{d['s'].get('shares', 0):,}",
                           f"{tasa(d['s']):.1%}"] for d in top[:10]]))

    def agrupar(titulo_h, columna, clave):
        por = {}
        for d in mes:
            por.setdefault(clave(d["fila"]) if d["fila"] else "Sin fila en la Hoja maestra", []).append(d)
        filas = sorted(por.items(), key=lambda kv: sum(tasa(d["s"]) for d in kv[1]) / len(kv[1]), reverse=True)
        bloques.append(bloque("heading_2", titulo_h))
        bloques.append(tabla([columna, "Posts", "Alcance promedio", "Tasa promedio"],
                             [[k, len(v), f"{int(sum(d['s'].get('reach') or 0 for d in v) / len(v)):,}",
                               f"{sum(tasa(d['s']) for d in v) / len(v):.1%}"] for k, v in filas]))

    if mes:
        agrupar("Humanas contra automáticas (últimos 30 días)", "Autoría", autoria)
        agrupar("Por sección (últimos 30 días)", "Sección", seccion)

    if semana:
        bloques.append(bloque("heading_2", "Esta semana, post por post"))
        bloques.append(tabla(["Post", "Alcance", "Guardados", "Compartidos", "Comentarios", "Seguidores"],
                             [[[txt(nombre_post(d["m"], d["fila"]), d["m"]["permalink"])], f"{d['s'].get('reach', 0):,}",
                               f"{d['s'].get('saved', 0):,}", f"{d['s'].get('shares', 0):,}", f"{d['s'].get('comments', 0):,}",
                               f"{d['s'].get('follows', 0) or 0:,}"] for d in sorted(semana, key=lambda d: d["m"]["_t"])]))
    sin = [d for d in mes if not d["fila"]]
    if sin:
        bloques.append(bloque("paragraph", f"{len(sin)} posts de los últimos 30 días no tienen fila en la Hoja maestra, así que salen "
                                           "como «Sin fila». Si pegas su enlace en la columna «Enlace» de su pieza, entran a su sección."))
    bloques.append(bloque("paragraph", "Los posts de las últimas 48 horas todavía están juntando números. Instagram no da clics por "
                                       "post; las visitas al perfil son lo más parecido. Las stories no entran aquí."))
    meses = "ene feb mar abr may jun jul ago sep oct nov dic".split()
    titulo = f"Instagram País Lector · semana al {ahora.day} {meses[ahora.month - 1]} {ahora.year}"
    pag = base.n_req("POST", "/pages", json={"parent": {"page_id": PADRE},
                                              "properties": {"title": {"title": [txt(titulo)]}},
                                              "children": bloques})
    return pag.get("url")


# ------------------------------------------------------------------ flujo
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reporte", action="store_true")
    ap.add_argument("--seco", action="store_true")
    a = ap.parse_args()
    pl.usar_cuenta_pl()
    ahora = dt.datetime.now(base.TZ)
    hoy = ahora.strftime("%Y-%m-%d")
    uid, usuario = base.cuenta()
    info = base.ig("GET", f"/{uid}", fields="followers_count,media_count")
    posts = posts_recientes(uid, ahora - dt.timedelta(days=DIAS))
    filas = filas_con_instagram()
    log(f"@{usuario}: {len(posts)} posts en {DIAS} días, {len(filas)} piezas de la Hoja maestra de producción con enlace de Instagram.")
    datos, escritas = [], 0
    for m in posts:
        s = insights(m["id"])
        s.setdefault("likes", m.get("like_count"))
        s.setdefault("comments", m.get("comments_count"))
        fila = filas.get(codigo(m.get("permalink")))
        datos.append({"m": m, "s": s, "fila": fila})
        log(f"{m['_t']:%Y-%m-%d} {m['permalink']} {s}" + (f" → «{pl.titulo(fila)}»" if fila else ""))
        cortes = pendientes(fila, ahora - m["_t"]) if fila else []
        if cortes and not a.seco:
            escribir(fila, [linea(c, s, hoy) for c in cortes])
            escritas += 1
    log(f"Filas actualizadas en Notion: {escritas}.")
    if a.reporte:
        if a.seco:
            log("--seco: no creo el reporte.")
        else:
            log("Reporte: " + str(reporte(datos, info, ahora)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
