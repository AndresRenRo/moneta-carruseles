#!/usr/bin/env python3
"""País Lector · estadísticas de Instagram.

Cada día lee las estadísticas de los posts recientes de @unpaislector y las escribe en
«Resultados» de la fila de la «Hoja maestra de producción» cuyo «Enlace» es ese post: una línea
a las 48 horas y otra a los 7 días (alcance, me gusta, comentarios, guardados, compartidos,
vistas, seguidores ganados y visitas al perfil). Cada línea se escribe una sola vez.
Instagram no da clics por post; las visitas al perfil son lo más cercano.
Con --reporte crea además una página en Notion, dentro de «Producción de contenido», con lo que
más se guardó y compartió, humanas contra automáticas y cómo va cada sección.

Aprendizaje (ver README, «Cómo aprende el sistema»):
- En los mismos cortes llena las columnas numéricas de la fila (Views, Alcance, Guardados, Compartidos,
  Seguidores ganados, Visitas al perfil, % no seguidores, Tasa, Índice y Medido a). A los 7 días las sobrescribe.
  «Resultados» se queda como historial de texto.
- Índice = views del post entre la mediana de views de sus 10 posts anteriores del mismo formato
  (para esos anteriores, sus views a 7 días si ya se midieron).
- % no seguidores: solo si la API da el desglose follow_type por post. Si no, se queda vacía; nunca se estima.
- Con --reporte (domingos): actualiza «Redes · Biblioteca» (top 3 por Motor con el Índice a 7 días), cierra
  los experimentos que ya juntaron sus posts y reescribe «Redes · Ganadores y lecciones».
- Cada corrida deja una fila en «Redes · Bitácora».

Secretos: PL_IG_TOKEN (con instagram_manage_insights), NOTION_TOKEN.
Variables: PL_IG_USUARIO (por defecto unpaislector), PL_IG_USER_ID (opcional),
           PL_REPORTE_PADRE (página donde se crean los reportes).

Uso:
  python3 publicar/estadisticas.py               escribe en Notion las líneas de 48 h y 7 días que falten
  python3 publicar/estadisticas.py --reporte     además crea el reporte semanal
  python3 publicar/estadisticas.py --seco        solo imprime, no escribe en Notion
  python3 publicar/estadisticas.py --ultimos 12  mide los 12 posts más recientes aunque sean viejos
                                                 (al final imprime los 10 mejores; cambia el número con --top)
                                                  (con --reporte, el reporte se arma con esos posts)
Siempre imprime también los números de la cuenta de los últimos 28 días.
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
import aprendizaje as apr  # noqa: E402

DIAS = int(os.environ.get("PL_DIAS", "35"))
PADRE = os.environ.get("PL_REPORTE_PADRE", "434922db826c8158bfa9d755ffeff985")   # 🌐 País Lector / Producción de contenido
BIBLIOTECA = (os.environ.get("PL_BIBLIOTECA") or "43b922db-826c-811c-95da-000bbcd054e5")        # Redes · Biblioteca
EXPERIMENTOS = (os.environ.get("PL_EXPERIMENTOS") or "43b922db-826c-812a-8788-000b25ddc19a")    # Redes · Experimentos
BITACORA = (os.environ.get("PL_BITACORA") or "43b922db-826c-81d2-891d-000bce36fcb0")            # Redes · Bitácora
GANADORES = (os.environ.get("PL_GANADORES") or "43b922db826c81ab86c7ceddd4c500d4")              # Redes · Ganadores y lecciones
BASE_POSTS = 60          # posts recientes que se leen para la mediana del Índice
CORTES = [("48 h", dt.timedelta(hours=48)), ("7 días", dt.timedelta(days=7))]
METRICAS = ["reach", "views", "saved", "shares", "comments", "likes", "total_interactions", "follows", "profile_visits"]
log = base.log
SIN_FOLLOW_TYPE = []     # se llena si la API no da el desglose seguidores / no seguidores por post


def codigo(url):
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", url or "")
    return m.group(1) if m else None


# ------------------------------------------------------------------ Instagram
def posts_recientes(uid, desde, cuantos=None):
    """Posts desde una fecha; con «cuantos», los N más recientes sin importar la fecha."""
    out = []
    params = {"fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count", "limit": 50}
    for _ in range(20):
        j = base.ig("GET", f"/{uid}/media", **params)
        for m in j.get("data", []):
            t = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            if not cuantos and t < desde:
                return out
            m["_t"] = t
            out.append(m)
            if cuantos and len(out) >= cuantos:
                return out
        pag = j.get("paging", {})
        if not pag.get("next"):
            break
        params["after"] = pag["cursors"]["after"]
    return out


TIPOS = {"CAROUSEL_ALBUM": "carrusel", "IMAGE": "imagen", "VIDEO": "video"}


def tipo(m):
    """Carrusel, imagen, reel o video, en palabras."""
    if (m.get("media_product_type") or "").upper() == "REELS":
        return "reel"
    return TIPOS.get((m.get("media_type") or "").upper(), (m.get("media_type") or "post").lower())


def de_que_trata(m, largo=90):
    """La primera línea con texto del caption, en una sola línea."""
    for ln in (m.get("caption") or "").splitlines():
        ln = " ".join(ln.split())
        if ln:
            return ln if len(ln) <= largo else ln[:largo - 1].rstrip() + "…"
    return "(sin caption)"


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


def no_seguidores(mid):
    """% de no seguidores del post, si la API da el desglose follow_type para ese post. Nunca se estima:
    si no lo da, devuelve None y lo anota una vez en SIN_FOLLOW_TYPE."""
    errores = []
    for metrica in ("views", "reach"):
        try:
            j = base.ig("GET", f"/{mid}/insights", metric=metrica, breakdown="follow_type", metric_type="total_value")
        except RuntimeError as e:
            errores.append(f"{metrica}: {str(e)[:120]}")
            continue
        for d in j.get("data", []):
            for b in (d.get("total_value") or {}).get("breakdowns", []):
                vals = {}
                for r in b.get("results", []):
                    dims = [x.upper() for x in r.get("dimension_values", [])]
                    if dims:
                        vals[dims[0]] = vals.get(dims[0], 0) + (r.get("value") or 0)
                total = sum(vals.values())
                nf = vals.get("NON_FOLLOWER")
                if total and nf is not None:
                    return round(nf / total * 100, 1)
        errores.append(f"{metrica}: sin desglose")
    if not SIN_FOLLOW_TYPE:     # se avisa una vez; cada post se vuelve a intentar (un reel que falla no apaga los carruseles)
        log(f"(la API no da seguidores / no seguidores por post {mid}: {'; '.join(errores)}. La columna se queda vacía.)")
    SIN_FOLLOW_TYPE.append(mid)
    return None


CUENTA = [("reach", "alcance"), ("views", "vistas"), ("accounts_engaged", "cuentas que interactuaron"),
          ("total_interactions", "interacciones"), ("likes", "me gusta"), ("comments", "comentarios"),
          ("saves", "guardados"), ("shares", "compartidos"), ("profile_links_taps", "toques en enlaces del perfil")]


def numeros_cuenta(uid, ahora, dias=28):
    """Totales de la cuenta en los últimos «dias» días (la API acepta hasta 30) y seguidores ganados por día."""
    desde, hasta = int((ahora - dt.timedelta(days=dias)).timestamp()), int(ahora.timestamp())
    res = {}
    for m, _ in CUENTA:
        try:
            j = base.ig("GET", f"/{uid}/insights", metric=m, period="day", metric_type="total_value", since=desde, until=hasta)
            for d in j.get("data", []):
                res[d["name"]] = (d.get("total_value") or {}).get("value")
        except RuntimeError as e:
            log(f"(la cuenta no da «{m}»: {str(e)[:120]})")
    try:
        j = base.ig("GET", f"/{uid}/insights", metric="follower_count", period="day", since=desde, until=hasta)
        vals = [v.get("value") or 0 for d in j.get("data", []) for v in d.get("values", [])]
        if vals:
            res["follower_count"] = sum(vals)
    except RuntimeError as e:
        log(f"(la cuenta no da seguidores por día: {str(e)[:120]})")
    return res


def texto_cuenta(c, dias=28):
    partes = [f"{c[k]:,} {n}" for k, n in CUENTA if c.get(k) is not None]
    if c.get("follower_count") is not None:
        partes.append(f"{c['follower_count']:,} seguidores nuevos")
    return f"Cuenta, últimos {dias} días: " + (" · ".join(partes) if partes else "sin datos")


# ------------------------------------------------------------------ Notion
def codigo_de_fila(p):
    """Código del post de Instagram de una fila: el de «Enlace» y, si «Enlace» es de otra red (por ejemplo,
    Facebook, o un post que salió en Instagram por fuera del publicador), el primer enlace de Instagram
    que aparezca en «Resultados» o en «Notas»."""
    c = codigo((p["properties"].get("Enlace") or {}).get("url"))
    if c:
        return c
    for col in ("Resultados", "Notas"):
        c = codigo(base.texto_prop(p, col))
        if c:
            return c
    return None


def filas_con_instagram():
    """{código del post: fila} de la Hoja maestra de producción (ver codigo_de_fila)."""
    filtro = {"or": [{"property": "Enlace", "url": {"contains": "instagram.com"}},
                     {"property": "Resultados", "rich_text": {"contains": "instagram.com"}},
                     {"property": "Notas", "rich_text": {"contains": "instagram.com"}}]}
    filas, cursor = {}, None
    while True:
        cuerpo = {"filter": filtro, "page_size": 100}
        if cursor:
            cuerpo["start_cursor"] = cursor
        r = base.n_req("POST", f"/data_sources/{pl.DATA_SOURCE}/query", json=cuerpo)
        for p in r.get("results", []):
            c = codigo_de_fila(p)
            if c:
                filas.setdefault(c, p)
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


def numeros(s, indice, nf, corte):
    """Columnas numéricas de la Hoja maestra para un corte (48 h o 7 días). Lo que falta va vacío."""
    v = s.get("views")
    vals = {"Views": v, "Alcance": s.get("reach"), "Guardados": s.get("saved"), "Compartidos": s.get("shares"),
            "Seguidores ganados": s.get("follows"), "Visitas al perfil": s.get("profile_visits"),
            "% no seguidores": nf, "Tasa": apr.tasa_mil(v, s.get("saved"), s.get("shares")), "Índice": indice}
    props = {k: {"number": x} for k, x in vals.items()}
    props["Medido a"] = {"select": {"name": corte}}
    return props


def escribir(p, lineas, nums=None):
    """Agrega las líneas a «Resultados» (historial) y, si hay, sobrescribe las columnas numéricas."""
    previo = base.texto_prop(p, "Resultados").strip()
    texto = "\n".join(([previo] if previo else []) + lineas)
    props = {"Resultados": {"rich_text": [{"type": "text", "text": {"content": texto[i:i + 1900]}}
                                          for i in range(0, len(texto), 1900)][:100]}}
    props.update(nums or {})
    base.n_req("PATCH", f"/pages/{p['id']}", json={"properties": props})


# ------------------------------------------------------------------ reporte
def tasa(s):
    """Guardados + compartidos por cada 1,000 views: la misma Tasa de la columna de la Hoja."""
    return apr.tasa_mil(s.get("views"), s.get("saved"), s.get("shares")) or 0.0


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


def reporte(datos, cuenta_info, ahora, cuenta=None, ultimos=None):
    semana = [d for d in datos if d["m"]["_t"] >= ahora - dt.timedelta(days=7)]
    mes = datos if ultimos else [d for d in datos if d["m"]["_t"] >= ahora - dt.timedelta(days=30)]
    periodo = f"últimos {len(datos)} posts" if ultimos else "últimos 30 días"
    suma = lambda ds, k: sum((d["s"].get(k) or 0) for d in ds)  # noqa: E731
    bloques = [bloque("paragraph",
                      f"Últimos 7 días: {len(semana)} posts, alcance sumado {suma(semana, 'reach'):,}, "
                      f"{suma(semana, 'saved'):,} guardados, {suma(semana, 'shares'):,} compartidos, "
                      f"{suma(semana, 'follows'):,} seguidores ganados desde los posts. "
                      f"La cuenta tiene {cuenta_info.get('followers_count', 0):,} seguidores. "
                      "La tasa es guardados + compartidos por cada 1,000 views: dice qué tanto la gente quiso quedarse o pasar la pieza.")]
    if cuenta:
        bloques.append(bloque("paragraph", texto_cuenta(cuenta) + "."))

    top = sorted(mes, key=lambda d: tasa(d["s"]), reverse=True)
    bloques.append(bloque("heading_2", f"Lo que más se guardó y compartió ({periodo})"))
    bloques.append(tabla(["Post", "Sección", "Alcance", "Guardados", "Compartidos", "Tasa"],
                         [[[txt(nombre_post(d["m"], d["fila"]), d["m"]["permalink"])], seccion(d["fila"]) if d["fila"] else "Sin fila",
                           f"{d['s'].get('reach', 0):,}", f"{d['s'].get('saved', 0):,}", f"{d['s'].get('shares', 0):,}",
                           f"{tasa(d['s']):.1f}"] for d in top[:10]]))

    def agrupar(titulo_h, columna, clave):
        por = {}
        for d in mes:
            por.setdefault(clave(d["fila"]) if d["fila"] else "Sin fila en la Hoja maestra", []).append(d)
        filas = sorted(por.items(), key=lambda kv: sum(tasa(d["s"]) for d in kv[1]) / len(kv[1]), reverse=True)
        bloques.append(bloque("heading_2", titulo_h))
        bloques.append(tabla([columna, "Posts", "Alcance promedio", "Tasa promedio"],
                             [[k, len(v), f"{int(sum(d['s'].get('reach') or 0 for d in v) / len(v)):,}",
                               f"{sum(tasa(d['s']) for d in v) / len(v):.1f}"] for k, v in filas]))

    if mes:
        agrupar(f"Humanas contra automáticas ({periodo})", "Autoría", autoria)
        agrupar(f"Por sección ({periodo})", "Sección", seccion)

    if semana:
        bloques.append(bloque("heading_2", "Esta semana, post por post"))
        bloques.append(tabla(["Post", "Alcance", "Guardados", "Compartidos", "Comentarios", "Seguidores"],
                             [[[txt(nombre_post(d["m"], d["fila"]), d["m"]["permalink"])], f"{d['s'].get('reach', 0):,}",
                               f"{d['s'].get('saved', 0):,}", f"{d['s'].get('shares', 0):,}", f"{d['s'].get('comments', 0):,}",
                               f"{d['s'].get('follows', 0) or 0:,}"] for d in sorted(semana, key=lambda d: d["m"]["_t"])]))
    sin = [d for d in mes if not d["fila"]]
    if sin:
        bloques.append(bloque("paragraph", f"{len(sin)} posts de los {periodo} no tienen fila en la Hoja maestra, así que salen "
                                           "como «Sin fila». Si pegas su enlace en la columna «Enlace» de su pieza, entran a su sección."))
    bloques.append(bloque("paragraph", "Los posts de las últimas 48 horas todavía están juntando números. Instagram no da clics por "
                                       "post; las visitas al perfil son lo más parecido. Las stories no entran aquí."))
    meses = "ene feb mar abr may jun jul ago sep oct nov dic".split()
    fecha = f"{ahora.day} {meses[ahora.month - 1]} {ahora.year}"
    titulo = f"Instagram País Lector · {periodo} al {fecha}" if ultimos else f"Instagram País Lector · semana al {fecha}"
    pag = base.n_req("POST", "/pages", json={"parent": {"page_id": PADRE},
                                              "properties": {"title": {"title": [txt(titulo)]}},
                                              "children": bloques})
    return pag.get("url")


def mejores(datos, n=10):
    """Imprime los N posts con más alcance y los N con más guardados + compartidos."""
    def renglon(i, d):
        s, m = d["s"], d["m"]
        return (f"{i:>2}. {m['_t'].astimezone(base.TZ):%Y-%m-%d} {tipo(m)} · alcance {s.get('reach') or 0:,}"
                f" · me gusta {s.get('likes') or 0:,} · comentarios {s.get('comments') or 0:,}"
                f" · guardados {s.get('saved') or 0:,} · compartidos {s.get('shares') or 0:,} · tasa {tasa(s):.1f}"
                f" · «{de_que_trata(m)}» {m['permalink']}")
    con = [d for d in datos if d["s"].get("reach")]
    for titulo_, clave in ((f"Los {n} con más alcance", lambda d: d["s"].get("reach") or 0),
                           (f"Los {n} con más guardados + compartidos",
                            lambda d: (d["s"].get("saved") or 0) + (d["s"].get("shares") or 0))):
        log(f"— {titulo_} —")
        for i, d in enumerate(sorted(con, key=clave, reverse=True)[:n], 1):
            log(renglon(i, d))


# ------------------------------------------------------------------ aprendizaje: lectura de Notion
def consultar(ds, filtro=None):
    """Todas las filas de una base de Notion (con paginación)."""
    filas, cursor = [], None
    while True:
        cuerpo = {"page_size": 100}
        if filtro:
            cuerpo["filter"] = filtro
        if cursor:
            cuerpo["start_cursor"] = cursor
        r = base.n_req("POST", f"/data_sources/{ds}/query", json=cuerpo)
        filas += r.get("results", [])
        if not r.get("has_more"):
            return filas
        cursor = r["next_cursor"]


def num(p, n):
    return (p["properties"].get(n) or {}).get("number")


def sel(p, n):
    v = (p["properties"].get(n) or {})
    s = v.get("select") or v.get("status")
    return s["name"] if s else None


def rels(p, n):
    return [r["id"] for r in (p["properties"].get(n) or {}).get("relation", [])]


def fecha(p, n):
    d = (p["properties"].get(n) or {}).get("date") or {}
    s = d.get("start")
    if not s:
        return None
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if "T" in s else dt.datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=base.TZ)


def creado(p):
    return dt.datetime.fromisoformat(p["created_time"].replace("Z", "+00:00"))


def check(p, n):
    return bool((p["properties"].get(n) or {}).get("checkbox"))


def motor(p):
    return apr.motor_de(sel(p, "Motor"), sel(p, "Sección"))


def laminas_texto(p):
    t = base.texto_prop(p, "Texto")
    return [x.strip() for x in t.split("\n---") if x.strip()] if t else []


def a_7_dias(filas):
    """Filas de la Hoja con Índice ya medido a 7 días, en formato simple."""
    out = []
    for p in filas:
        if sel(p, "Medido a") == "7 días":
            out.append({"id": p["id"], "p": p, "motor": motor(p), "indice": num(p, "Índice"), "apuesta": num(p, "Apuesta"),
                        "Diseño": sel(p, "Diseño"), "Color": sel(p, "Color"), "nf": num(p, "% no seguidores"), "fecha": fecha(p, "Publicación") or creado(p)})
    return out


# ------------------------------------------------------------------ aprendizaje: biblioteca
def ficha_bloques(p):
    lams = laminas_texto(p)
    n = lambda k: f"{num(p, k):,}" if num(p, k) is not None else "s/d"  # noqa: E731
    cuerpo = [
        bloque("heading_2", "Ficha"),
        bloque("bulleted_list_item", f"Motor: {motor(p) or 's/d'} · Sección: {sel(p, 'Sección') or 's/d'} · Autoría: {sel(p, 'Autoría') or 's/d'}"),
        bloque("bulleted_list_item", f"Láminas: {len(lams)} · Diseño: {sel(p, 'Diseño') or 's/d'} · Color: {sel(p, 'Color') or 's/d'}"),
        bloque("bulleted_list_item", f"Métricas a 7 días: {n('Views')} views · {n('Guardados')} guardados · {n('Compartidos')} compartidos · "
                                     f"{n('Seguidores ganados')} seguidores · Tasa {n('Tasa')} · Índice {n('Índice')} · % no seguidores {n('% no seguidores')}"),
        bloque("heading_2", "Portada"), bloque("paragraph", (lams[0] if lams else pl.titulo(p))[:1900]),
    ]
    if len(lams) > 2:
        cuerpo += [bloque("heading_2", "Primera lámina interior"), bloque("paragraph", lams[1][:1900])]
    if len(lams) > 1:
        cuerpo += [bloque("heading_2", "Última lámina"), bloque("paragraph", lams[-1][:1900])]
    cap = base.texto_prop(p, "Caption").strip()
    if cap:
        cuerpo += [bloque("heading_2", "Caption"), bloque("paragraph", cap[:1900])]
    cuerpo.append(bloque("paragraph", "Se imita la forma, nunca el texto."))
    return cuerpo


def por_que(d):
    p = d["p"]
    partes = [f"Índice {d['indice']}"]
    if num(p, "Tasa") is not None:
        partes.append(f"tasa {num(p, 'Tasa')} por cada 1,000 views")
    if num(p, "% no seguidores") is not None:
        partes.append(f"{num(p, '% no seguidores')}% no seguidores")
    if num(p, "Seguidores ganados") is not None:
        partes.append(f"{int(num(p, 'Seguidores ganados')):,} seguidores")
    return " · ".join(partes) + ". (Número, no criterio: la razón editorial la escribe el Revisor en Lecciones.)"


def actualizar_biblioteca(filas, hoy, seco):
    """Top 3 por Motor según el Índice a 7 días: crea o actualiza su ficha y archiva las que salen del top."""
    piezas = [d for d in a_7_dias(filas) if base.texto_prop(d["p"], "Título") and codigo_de_fila(d["p"])]
    ig_url = lambda p: f"https://www.instagram.com/p/{codigo_de_fila(p)}/"  # noqa: E731
    fichas = consultar(BIBLIOTECA)
    por_enlace = {f"https://www.instagram.com/p/{codigo((f['properties'].get('Enlace') or {}).get('url'))}/"
                  if codigo((f["properties"].get("Enlace") or {}).get("url")) else (f["properties"].get("Enlace") or {}).get("url"): f
                  for f in fichas}
    candidatas = [{"clave": ig_url(d["p"]), "motor": d["motor"], "indice": d["indice"], "fecha": d["fecha"]} for d in piezas]
    vistas = {c["clave"] for c in candidatas}
    for f in fichas:     # las fichas que no vienen de la Hoja (por ejemplo, las sembradas con 2026) también compiten
        u = next((k for k, v in por_enlace.items() if v is f), None)
        if u and u not in vistas:
            candidatas.append({"clave": u, "motor": sel(f, "Motor"), "indice": num(f, "Índice"), "fecha": fecha(f, "Fecha")})
    activas = apr.ganadores_por_motor(candidatas, hoy)
    cambios = []
    for d in piezas:
        url = ig_url(d["p"])
        if url not in activas:
            continue
        p = d["p"]
        props = {"Nombre": {"title": [txt(base.texto_prop(p, "Título")[:200])]},
                 "Motor": {"select": {"name": d["motor"]}} if d["motor"] else {"select": None},
                 "Índice": {"number": d["indice"]}, "Views": {"number": num(p, "Views")}, "Tasa": {"number": num(p, "Tasa")},
                 "% no seguidores": {"number": num(p, "% no seguidores")}, "Láminas": {"number": len(laminas_texto(p)) or None},
                 "Fecha": {"date": {"start": d["fecha"].date().isoformat()}}, "Enlace": {"url": url}, "Pieza": {"url": p.get("url")},
                 "Estado": {"select": {"name": "Activa"}}, "Por qué funcionó": {"rich_text": [txt(por_que(d)[:1900])]}}
        if url in por_enlace:
            cambios.append(f"actualizo ficha: {base.texto_prop(p, 'Título')}")
            if not seco:
                base.n_req("PATCH", f"/pages/{por_enlace[url]['id']}", json={"properties": props})
        else:
            cambios.append(f"nueva ficha: {base.texto_prop(p, 'Título')} ({d['motor']}, Índice {d['indice']})")
            if not seco:
                base.n_req("POST", "/pages", json={"parent": {"type": "data_source_id", "data_source_id": BIBLIOTECA},
                                                   "properties": props, "children": ficha_bloques(p)})
    for u, f in por_enlace.items():
        if u and u not in activas and sel(f, "Estado") == "Activa":
            cambios.append(f"archivo ficha: {base.texto_prop(f, 'Nombre')}")
            if not seco:
                base.n_req("PATCH", f"/pages/{f['id']}", json={"properties": {"Estado": {"select": {"name": "Archivada"}}}})
        elif u in activas and sel(f, "Estado") == "Archivada":
            cambios.append(f"reactivo ficha: {base.texto_prop(f, 'Nombre')}")
            if not seco:
                base.n_req("PATCH", f"/pages/{f['id']}", json={"properties": {"Estado": {"select": {"name": "Activa"}}}})
    for c in cambios:
        log("Biblioteca: " + c)
    return cambios


# ------------------------------------------------------------------ aprendizaje: experimentos y economía
def cerrar_experimentos(filas, seco):
    por_id = {p["id"]: p for p in filas}
    out = []
    for e in consultar(EXPERIMENTOS, {"property": "Estado", "select": {"equals": "Abierto"}}):
        piezas = [por_id[i] for i in rels(e, "Piezas") if i in por_id]
        idx = [num(p, "Índice") for p in piezas if sel(p, "Medido a") == "7 días"]
        r = apr.cerrar_experimento(idx, num(e, "Mínimo de posts") or 3)
        nombre = base.texto_prop(e, "Hipótesis")
        if not r:
            out.append((nombre, "Abierto", f"{len(idx)} de {int(num(e, 'Mínimo de posts') or 3)} posts medidos a 7 días"))
            continue
        estado, texto = r
        out.append((nombre, estado, texto))
        if not seco:
            base.n_req("PATCH", f"/pages/{e['id']}", json={"properties": {"Estado": {"select": {"name": estado}}, "Resultado": {"rich_text": [txt(texto)]}}})
    for o in out:
        log(f"Experimento «{o[0]}»: {o[1]} · {o[2]}")
    return out


def leer_bitacora(desde):
    out = []
    for c in consultar(BITACORA):
        out.append({"inicio": fecha(c, "Inicio"), "fin": fecha(c, "Fin"), "piezas": num(c, "Piezas"), "agente": sel(c, "Agente")})
    return [c for c in out if c["inicio"] and c["inicio"] >= desde]


def para_economia(filas):
    out = []
    for p in filas:
        pub = fecha(p, "Publicación") if sel(p, "Estado") == "Publicado" else None
        out.append({"publicado": pub, "decision": sel(p, "Decisión de Andrés"), "cambios": check(p, "Pasó por Cambios"), "creado": creado(p)})
    return out


def anotar_corrida(inicio, fin, piezas, notas, seco):
    if seco:
        return
    base.n_req("POST", "/pages", json={"parent": {"type": "data_source_id", "data_source_id": BITACORA}, "properties": {
        "Corrida": {"title": [txt(f"Estadísticas {inicio:%Y-%m-%d %H:%M}")]}, "Agente": {"select": {"name": "Estadísticas"}},
        "Inicio": {"date": {"start": inicio.isoformat()}}, "Fin": {"date": {"start": fin.isoformat()}},
        "Piezas": {"number": piezas}, "Notas": {"rich_text": [txt(notas[:1900])]}}})


# ------------------------------------------------------------------ aprendizaje: página viva
def reescribir_ganadores(filas, hoy, biblioteca, experimentos, seco):
    """Reescribe «Redes · Ganadores y lecciones» con lo de las últimas 8 semanas (Índice a 7 días)."""
    ventana = hoy - dt.timedelta(weeks=8)
    piezas = [d for d in a_7_dias(filas) if d["fecha"] >= ventana]
    fmt = lambda x: "s/d" if x is None else f"{x}"  # noqa: E731
    bl = [bloque("paragraph", f"Página viva: la reescribe estadisticas.py cada domingo. Actualizada el {hoy:%Y-%m-%d}. "
                              "Base: piezas de las últimas 8 semanas con Índice a 7 días (views del post entre la mediana de views "
                              "de sus 10 posts anteriores del mismo formato). La decisión sale del Índice; el % de no seguidores "
                              "dice si Instagram la llevó fuera de la cuenta. Las lecciones escritas viven en «Redes · Lecciones».")]
    bl.append(bloque("heading_2", "Insistir y soltar por Motor (mínimo 3 posts)"))
    nf = {m: med for m, _, med in apr.por_grupo([{"motor": d["motor"], "indice": d["nf"]} for d in piezas], "motor")}
    bl.append(tabla(["Motor", "Posts", "Mediana del Índice", "% no seguidores (mediana)", "Decisión"],
                    [[m, n, fmt(med), fmt(nf.get(m)), d] for m, n, med, d in apr.decidir_motores(piezas)]))
    cal = apr.calibracion([(d["apuesta"], d["indice"]) for d in piezas])
    bl.append(bloque("heading_2", "Calibración del Revisor"))
    bl.append(bloque("paragraph", "Sin piezas con Apuesta e Índice a 7 días todavía." if not cal else
                     f"{cal['n']} piezas. Error promedio {cal['error']} puntos de Índice; sesgo {cal['sesgo']} ({cal['lectura']})."))
    bl.append(bloque("heading_2", "Diseño"))
    for col in ("Diseño", "Color"):
        g = apr.por_grupo(piezas, col)
        bl.append(bloque("paragraph", f"{col}: sin datos todavía." if not g else
                         f"{col}: " + " · ".join(f"{k} {med} ({n} posts)" for k, n, med in g)))
    bl.append(bloque("heading_2", "Experimentos"))
    if experimentos:
        bl.append(tabla(["Hipótesis", "Estado", "Resultado"], [[h[:200], e, t[:300]] for h, e, t in experimentos]))
    else:
        bl.append(bloque("paragraph", "Sin experimentos abiertos."))
    eco = apr.economia(leer_bitacora(hoy - dt.timedelta(days=7)), para_economia(filas), hoy - dt.timedelta(days=7))
    bl.append(bloque("heading_2", "Economía por unidad (últimos 7 días)"))
    bl.append(bloque("paragraph", f"Minutos de agente: {eco['minutos']} · piezas publicadas: {eco['publicadas']} · "
                                  f"minutos por pieza publicada: {fmt(eco['minutos_por_pieza'])} · tasa de aprobación: "
                                  f"{fmt(eco['aprobacion'])} ({eco['propuestas']} decididas) · retrabajo: {fmt(eco['retrabajo'])}. "
                                  "Meta: que suba la aprobación y bajen los minutos por pieza."))
    if biblioteca:
        bl.append(bloque("heading_2", "Cambios en la Biblioteca esta semana"))
        bl += [bloque("bulleted_list_item", c[:1900]) for c in biblioteca]
    if seco:
        log(f"--seco: no reescribo «Ganadores y lecciones» ({len(bl)} bloques listos).")
        return
    viejos, cursor = [], None
    while True:
        r = base.n_req("GET", f"/blocks/{GANADORES}/children" + (f"?start_cursor={cursor}" if cursor else ""))
        viejos += [b["id"] for b in r.get("results", []) if b.get("type") != "child_database"]
        if not r.get("has_more"):
            break
        cursor = r["next_cursor"]
    # Primero se escribe lo nuevo y después se borra lo viejo: si algo falla a medias, la página nunca queda vacía.
    for i in range(0, len(bl), 90):
        base.n_req("PATCH", f"/blocks/{GANADORES}/children", json={"children": bl[i:i + 90]})
    for b in viejos:
        base.n_req("DELETE", f"/blocks/{b}")
    log("«Redes · Ganadores y lecciones» reescrita.")


# ------------------------------------------------------------------ flujo
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reporte", action="store_true")
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--ultimos", type=int, default=0, help="medir los N posts más recientes aunque sean viejos")
    ap.add_argument("--top", type=int, default=10, help="con --ultimos, imprime los N mejores por alcance y por guardados + compartidos")
    a = ap.parse_args()
    pl.usar_cuenta_pl()
    ahora = dt.datetime.now(base.TZ)
    hoy = ahora.strftime("%Y-%m-%d")
    uid, usuario = base.cuenta()
    info = base.ig("GET", f"/{uid}", fields="followers_count,media_count")
    log(f"@{usuario}: {info.get('followers_count', 0):,} seguidores, {info.get('media_count', 0):,} posts.")
    cuenta = numeros_cuenta(uid, ahora)
    log(texto_cuenta(cuenta))
    # Para el Índice hacen falta los views de los 10 posts anteriores a cada uno: se leen los BASE_POSTS más recientes.
    todos = posts_recientes(uid, None, max(BASE_POSTS, a.ultimos or 0))
    desde = ahora - dt.timedelta(days=DIAS)
    posts = todos[:a.ultimos] if a.ultimos else [m for m in todos if m["_t"] >= desde]
    filas = filas_con_instagram()
    log((f"Los {len(posts)} posts más recientes" if a.ultimos else f"{len(posts)} posts en {DIAS} días")
        + f" (y {len(todos)} para la mediana del Índice); {len(filas)} piezas de la Hoja maestra de producción con enlace de Instagram.")
    stats = {}
    for m in todos:
        s = insights(m["id"])
        s.setdefault("likes", m.get("like_count"))
        s.setdefault("comments", m.get("comments_count"))
        stats[m["id"]] = s
    # Índice: cada post contra los 10 anteriores de su mismo formato; para esos anteriores, sus views a 7 días
    # (columna Views con «Medido a» = 7 días) si ya se midieron, para no comparar 7 días contra toda la vida.
    base7 = {c: num(f, "Views") for c, f in filas.items() if sel(f, "Medido a") == "7 días" and num(f, "Views") is not None}
    idx = apr.indices([(m["id"], m["_t"], stats[m["id"]].get("views"), tipo(m), base7.get(codigo(m.get("permalink"))))
                       for m in todos])
    datos, escritas = [], 0
    for m in posts:
        s = stats[m["id"]]
        fila = filas.get(codigo(m.get("permalink")))
        datos.append({"m": m, "s": s, "fila": fila})
        n = lambda k: f"{s[k]:,}" if s.get(k) is not None else "s/d"  # noqa: E731
        log(f"{m['_t'].astimezone(base.TZ):%Y-%m-%d} {tipo(m)} {m['permalink']}"
            f" · alcance {n('reach')} · vistas {n('views')} · me gusta {n('likes')} · comentarios {n('comments')} · guardados {n('saved')}"
            f" · compartidos {n('shares')} · tasa {tasa(s):.1f} · Índice {idx.get(m['id']) or 's/d'} · «{de_que_trata(m)}»"
            + (f" → «{pl.titulo(fila)}»" if fila else ""))
        cortes = pendientes(fila, ahora - m["_t"]) if fila else []
        if cortes:
            nf = no_seguidores(m["id"])
            nums = numeros(s, idx.get(m["id"]), nf, cortes[-1])
            log(f"   → {', '.join(cortes)}: " + ", ".join(
                f"{k} {v['number'] if 'number' in v else v['select']['name']}" for k, v in nums.items()))
            if not a.seco:
                escribir(fila, [linea(c, s, hoy) for c in cortes], nums)
                escritas += 1
    log(f"Filas actualizadas en Notion: {escritas}.")
    if SIN_FOLLOW_TYPE:
        log("Nota: «% no seguidores» se queda vacía porque la API no da el desglose por post (ver README).")
    if a.ultimos and a.top:
        mejores(datos, a.top)
    if a.reporte:
        if a.seco:
            log("--seco: no creo el reporte semanal.")
        else:
            log("Reporte: " + str(reporte(datos, info, ahora, cuenta, a.ultimos or None)))
        hoja = consultar(pl.DATA_SOURCE)
        cambios = actualizar_biblioteca(hoja, ahora, a.seco)
        exps = cerrar_experimentos(hoja, a.seco)
        reescribir_ganadores(hoja, ahora, cambios, exps, a.seco)
    anotar_corrida(ahora, dt.datetime.now(base.TZ), escritas, f"{len(posts)} posts medidos, {escritas} filas escritas"
                   + (", con reporte" if a.reporte else ""), a.seco)
    return 0


if __name__ == "__main__":
    sys.exit(main())
