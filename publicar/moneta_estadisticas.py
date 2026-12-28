#!/usr/bin/env python3
"""Moneta · estadísticas y aprendizaje (sin IA).

Cada día mide los posts de @moneta.negocios a las 48 horas y a los 7 días, y escribe los números en
la fila de su pieza en Notion (Views, Alcance, Guardados, Compartidos, Seguidores ganados, Visitas al
perfil, Tasa, Índice, Medido a y Enlace). También pone al día el Tablero 2027 (seguidores y piezas
publicadas del mes) y cierra los experimentos que ya juntaron sus piezas. Nunca estima: lo que
Instagram no da, se queda vacío.

Índice = views del post entre la mediana de views de sus 10 anteriores del mismo formato.
Si esa mediana no llega a 100 vistas, el Índice se queda vacío: sería ruido.
Usa las funciones de estadisticas.py y aprendizaje.py, con el token de Moneta (IG_TOKEN), que además
de los permisos del publicador necesita instagram_manage_insights.

Uso:
  python3 publicar/moneta_estadisticas.py               mide y escribe
  python3 publicar/moneta_estadisticas.py --seco        solo imprime
  python3 publicar/moneta_estadisticas.py --verificar   revisa token, permiso y Notion; no escribe
"""
import argparse
import datetime as dt
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aprendizaje as apr  # noqa: E402
import estadisticas as est  # noqa: E402
import publicar as base  # noqa: E402

TABLERO = os.environ.get("MONETA_TABLERO") or "444922db-826c-817e-bfc3-000b7246daa7"
EXPERIMENTOS = os.environ.get("MONETA_EXPERIMENTOS") or "444922db-826c-81cf-bf00-000b1eaee436"
SEMANA = dt.timedelta(days=7)
DOS_DIAS = dt.timedelta(hours=48)
BASE_POSTS = 60
MEDIANA_MINIMA = 100      # vistas: con una mediana menor, el Índice es ruido y se deja vacío
log = base.log


def codigo_de_fila(p):
    """Código del post: el de «Enlace» o, si está vacía, el que dejó el publicador en «Notas»."""
    return est.codigo((p["properties"].get("Enlace") or {}).get("url")) or est.codigo(base.texto_prop(p, "Notas"))


def corte(edad, medido):
    """Qué corte toca escribir: '48 h', '7 días' o None. El de 7 días es el definitivo."""
    if medido == "7 días":
        return None
    if edad >= SEMANA:
        return "7 días"
    if edad >= DOS_DIAS and medido != "48 h":
        return "48 h"
    return None


def propiedades(s, indice, que_corte, enlace):
    vals = {"Views": s.get("views"), "Alcance": s.get("reach"), "Guardados": s.get("saved"),
            "Compartidos": s.get("shares"), "Seguidores ganados": s.get("follows"),
            "Visitas al perfil": s.get("profile_visits"),
            "Tasa": apr.tasa_mil(s.get("views"), s.get("saved"), s.get("shares")), "Índice": indice}
    props = {k: {"number": v} for k, v in vals.items()}
    props["Medido a"] = {"select": {"name": que_corte}}
    props["Enlace"] = {"url": enlace}
    return props


def indice_confiable(views, indice):
    """El Índice, o None si la mediana con la que se comparó (views / Índice) no llega a MEDIANA_MINIMA.
    Pasar de 1 a 4 vistas no es un ganador."""
    if not views or not indice or views / indice < MEDIANA_MINIMA * 0.995:
        return None
    return indice


def fila_del_mes(filas, clave):
    return next((f for f in filas if base.texto_prop(f, "Clave") == clave), None)


def hipotesis_cerradas(experimentos, por_id):
    """[(id, nombre, estado, texto)] de los experimentos abiertos que ya juntaron su mínimo."""
    out = []
    for e in experimentos:
        if est.sel(e, "Estado") != "Abierto":
            continue
        idx = [est.num(por_id[i], "Índice") for i in est.rels(e, "Piezas")
               if i in por_id and est.sel(por_id[i], "Medido a") == "7 días"]
        r = apr.cerrar_experimento(idx, est.num(e, "Mínimo de piezas") or 3)
        if r:
            out.append((e["id"], base.texto_prop(e, "Hipótesis"), *r))
    return out


def verificar():
    uid, usuario = base.cuenta()
    posts = est.posts_recientes(uid, None, 1)
    if not posts:
        log("La cuenta no tiene posts que medir.")
        return 1
    try:
        base.ig("GET", f"/{posts[0]['id']}/insights", metric="reach")
        log("Permiso de estadísticas: bien.")
    except RuntimeError as e:
        log(f"::error::El token no puede leer estadísticas. Agrégale instagram_manage_insights. Detalle: {e}")
        return 1
    for nombre, ds in (("Piezas", base.DATA_SOURCE), ("Tablero", TABLERO), ("Experimentos", EXPERIMENTOS)):
        base.n_req("POST", f"/data_sources/{ds}/query", json={"page_size": 1})
        log(f"Notion · {nombre}: bien.")
    log(f"@{usuario} lista para medir.")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--verificar", action="store_true")
    a = ap.parse_args()
    if a.verificar:
        return verificar()

    ahora = dt.datetime.now(base.TZ)
    uid, usuario = base.cuenta()
    info = base.ig("GET", f"/{uid}", fields="followers_count,media_count")
    log(f"@{usuario}: {info.get('followers_count', 0):,} seguidores, {info.get('media_count', 0):,} posts.")

    publicadas = est.consultar(base.DATA_SOURCE, {"property": "Estado", "select": {"equals": "Publicada"}})
    filas = {codigo_de_fila(p): p for p in publicadas if codigo_de_fila(p)}
    posts = est.posts_recientes(uid, None, BASE_POSTS)
    stats = {m["id"]: est.insights(m["id"]) for m in posts}
    if posts and not any(s.get("views") is not None or s.get("reach") is not None for s in stats.values()):
        log("::error::Instagram no dio ninguna estadística. Revisa el permiso instagram_manage_insights del token.")
        return 1
    base7 = {c: est.num(f, "Views") for c, f in filas.items() if est.sel(f, "Medido a") == "7 días"}
    idx = apr.indices([(m["id"], m["_t"], stats[m["id"]].get("views"), est.tipo(m),
                        base7.get(est.codigo(m.get("permalink")))) for m in posts])
    idx = {k: indice_confiable(stats[k].get("views"), v) for k, v in idx.items()}

    escritas = 0
    for m in posts:
        c = est.codigo(m.get("permalink"))
        s, fila = stats[m["id"]], filas.get(c)
        log(f"{m['_t'].astimezone(base.TZ):%Y-%m-%d} {est.tipo(m)} {m.get('permalink')} · vistas {s.get('views')}"
            f" · guardados {s.get('saved')} · seguidores {s.get('follows')} · Índice {idx.get(m['id'])}"
            + ("" if fila else " · sin fila en Notion"))
        toca = corte(ahora - m["_t"], est.sel(fila, "Medido a")) if fila else None
        if not toca:
            continue
        props = propiedades(s, idx.get(m["id"]), toca, m.get("permalink"))
        if not a.seco:
            base.n_req("PATCH", f"/pages/{fila['id']}", json={"properties": props})
            fila["properties"].update({k: ({"number": v["number"]} if "number" in v else v) for k, v in props.items()})
        escritas += 1
    log(f"Piezas medidas en esta corrida: {escritas}.")

    clave = f"{ahora:%Y-%m}"
    del_mes = sum(1 for m in posts if m["_t"].astimezone(base.TZ).strftime("%Y-%m") == clave)
    mes = fila_del_mes(est.consultar(TABLERO), clave)
    if mes:
        meta = est.num(mes, "Meta seguidores")
        log(f"Tablero {clave}: {info.get('followers_count')} seguidores de {meta}; {del_mes} piezas publicadas.")
        if not a.seco:
            base.n_req("PATCH", f"/pages/{mes['id']}", json={"properties": {
                "Seguidores": {"number": info.get("followers_count")}, "Piezas publicadas": {"number": del_mes},
                "Actualizado": {"date": {"start": ahora.date().isoformat()}}}})
    else:
        log(f"El Tablero no tiene fila para {clave}.")

    for eid, nombre, estado, texto in hipotesis_cerradas(est.consultar(EXPERIMENTOS), {p["id"]: p for p in publicadas}):
        log(f"Experimento «{nombre}»: {estado}. {texto}")
        if not a.seco:
            base.n_req("PATCH", f"/pages/{eid}", json={"properties": {
                "Estado": {"select": {"name": estado}}, "Resultado": {"rich_text": [est.txt(texto)]}}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
