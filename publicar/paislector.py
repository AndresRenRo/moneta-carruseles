#!/usr/bin/env python3
"""País Lector · publicador de Instagram.

Toma de la «Hoja maestra» de Notion las piezas de País Lector en «Programada» que ya
tengan láminas, las convierte a JPEG, las sube a la rama «publicados» de este repositorio
(carpeta paislector/) y publica el carrusel con la misma API y el mismo token que Moneta.

Una pieza sale cuando:
  Proyecto = País Lector, Estado = Programada, «Láminas» con archivos (en orden, 1 a 10),
  «Caption» con texto, y la fecha de «Publicación» ya llegó (solo fecha = desde las 9:00).
Al publicar: Estado → Publicada, «Instagram» = enlace del post, «Dónde salió» + Instagram.
Si algo está mal: Estado → En acción y la razón en «Notas».

Secretos: IG_TOKEN, NOTION_TOKEN (los mismos de Moneta).
Variables: PL_IG_USUARIO (por defecto paislector), PL_IG_USER_ID (opcional).

Uso:
  python3 publicar/paislector.py                  publica la siguiente pieza que ya toque
  python3 publicar/paislector.py --seco           hace todo menos publicar y escribir en Notion
  python3 publicar/paislector.py --seco --pagina URL   prueba una pieza concreta
  python3 publicar/paislector.py --hay            solo dice si hay algo que publicar
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import publicar as base  # noqa: E402  (mismas funciones de Notion, Instagram y la rama «publicados»)

DATA_SOURCE = os.environ.get("PL_DATA_SOURCE", "0d4d6948-df86-426a-9200-483c3b76c93e")  # Hoja maestra
PROYECTO = "País Lector"
ESTADO_LISTA, ESTADO_PUBLICADA, ESTADO_REGRESO = "Programada", "Publicada", "En acción"
CARPETA = "paislector"
log = base.log
Alto = base.Alto


def usar_cuenta_pl():
    """El publicador de Moneta lee IG_USUARIO / IG_USER_ID; aquí valen los de País Lector."""
    os.environ["IG_USUARIO"] = os.environ.get("PL_IG_USUARIO", "").strip() or "paislector"
    os.environ["IG_USER_ID"] = os.environ.get("PL_IG_USER_ID", "").strip()


# ------------------------------------------------------------------ Notion
def piezas_programadas():
    filtro = {"and": [
        {"property": "Proyecto", "select": {"equals": PROYECTO}},
        {"property": "Estado", "status": {"equals": ESTADO_LISTA}},
        {"property": "Láminas", "files": {"is_not_empty": True}},
    ]}
    orden = [{"property": "Publicación", "direction": "ascending"}, {"timestamp": "created_time", "direction": "ascending"}]
    res = base.n_req("POST", f"/data_sources/{DATA_SOURCE}/query", json={"filter": filtro, "sorts": orden, "page_size": 50})
    return res.get("results", [])


def estado(p):
    s = p["properties"].get("Estado", {}).get("status")
    return s["name"] if s else None


def cuando_toca(p):
    d = (p["properties"].get("Publicación", {}) or {}).get("date")
    if not d or not d.get("start"):
        return None
    s = d["start"]
    if "T" in s:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=base.TZ)
    return dt.datetime.fromisoformat(s).replace(hour=base.HORA_DIA_SOLO, tzinfo=base.TZ)


def titulo(p):
    return base.texto_prop(p, "Chispa")


def laminas(p):
    """[(nombre, url)] en el orden de la propiedad «Láminas»."""
    out = []
    for f in p["properties"].get("Láminas", {}).get("files", []):
        url = (f.get("file") or f.get("external") or {}).get("url")
        if url:
            out.append((f.get("name", ""), url))
    if out and all(re.search(r"\d", n) for n, _ in out):     # 01.jpg, 02.jpg… : orden por número, no por cómo se subieron
        out.sort(key=lambda x: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", x[0])])
    return out


def actualizar(p, nuevo_estado, linea, extra=None):
    props = {"Notas": base.notas_mas(p, linea)}
    if nuevo_estado:
        props["Estado"] = {"status": {"name": nuevo_estado}}
    props.update(extra or {})
    base.n_req("PATCH", f"/pages/{p['id']}", json={"properties": props})


def donde_salio_mas(p, canal):
    actuales = [o["name"] for o in p["properties"].get("Dónde salió", {}).get("multi_select", [])]
    if canal not in actuales:
        actuales.append(canal)
    return {"multi_select": [{"name": n} for n in actuales]}


# ------------------------------------------------------------------ láminas
def descargar(lams, destino):
    n = len(lams)
    if n > base.MAX_LAMINAS:
        raise Alto(f"la pieza tiene {n} láminas y la API de Instagram acepta {base.MAX_LAMINAS} por carrusel")
    destino.mkdir(parents=True, exist_ok=True)
    archivos = []
    for i, (nombre, url) in enumerate(lams, 1):
        r = requests.get(url, timeout=120)
        if r.status_code >= 400:
            raise RuntimeError(f"no pude descargar la lámina {i} ({nombre}): {r.status_code}")
        f = destino / f"orig_{i:02d}"
        f.write_bytes(r.content)
        try:
            from PIL import Image
            Image.open(f).verify()
        except Exception:
            raise Alto(f"la lámina {i} ({nombre}) no es una imagen que pueda leer; sube JPG o PNG")
        archivos.append(f)
    return archivos


def caption_de(p):
    cap = base.texto_prop(p, "Caption").strip()
    if not cap:
        raise Alto("la columna «Caption» está vacía")
    if len(cap) > base.MAX_CAPTION:
        raise Alto(f"el caption mide {len(cap)} caracteres y Instagram acepta {base.MAX_CAPTION}")
    return cap


# ------------------------------------------------------------------ rama «publicados»
def subir(wt, mensaje):
    """Como base.subir, pero si Moneta subió algo al mismo tiempo, rehace sobre lo nuevo y reintenta."""
    git = base.git
    git("add", "-A", cwd=wt)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=wt).returncode:
        git("commit", "-m", mensaje, cwd=wt)
    for intento in range(4):
        r = subprocess.run(["git", "push", "origin", f"HEAD:refs/heads/{base.RAMA}"], cwd=wt, capture_output=True, text=True)
        if r.returncode == 0:
            break
        if intento == 3:
            raise RuntimeError("git push: " + r.stderr.strip()[:400])
        time.sleep(5 + 5 * intento)
        git("fetch", "--depth", "50", "origin", f"+{base.RAMA}:refs/remotes/origin/{base.RAMA}", cwd=wt)
        git("rebase", f"origin/{base.RAMA}", cwd=wt)
    return git("rev-parse", "HEAD", cwd=wt)


# ------------------------------------------------------------------ flujo
def publicar_media(uid, urls, caption):
    if len(urls) == 1:
        c = base.ig("POST", f"/{uid}/media", image_url=urls[0], caption=caption)["id"]
        base.esperar_contenedor(c)
        return c
    return base.publicar_carrusel(uid, urls, caption)


def una_pieza(p, seco, uid, wt):
    nombre = titulo(p)
    pid = p["id"].replace("-", "")
    carpeta = f"{CARPETA}/{pid}"
    marca = wt / carpeta / "publicado.json"
    if marca.exists():
        m = json.loads(marca.read_text(encoding="utf-8"))
        log(f"«{nombre}» ya se había publicado: {m.get('permalink')}")
        if not seco:
            actualizar(p, ESTADO_PUBLICADA, f"Publicador {m.get('fecha')}: publicada en Instagram, {m.get('permalink')}",
                       {"Instagram": {"url": m.get("permalink") or None}, "Dónde salió": donde_salio_mas(p, "Instagram")})
        return
    caption = caption_de(p)
    lams = laminas(p)
    origs = descargar(lams, pathlib.Path(tempfile.mkdtemp()))
    jpgs = base.a_jpeg(origs, wt / carpeta)
    log(f"«{nombre}»: {len(jpgs)} láminas, caption de {len(caption)} caracteres")
    if seco:
        log("--seco: no subo imágenes ni publico.\n----- caption -----\n" + caption)
        return
    sha = subir(wt, f"Imágenes de País Lector {pid}")
    urls = base.urls_publicas(sha, [f"{carpeta}/{j.name}" for j in jpgs])
    p = base.n_req("GET", f"/pages/{p['id']}")        # ¿sigue programada?
    if estado(p) != ESTADO_LISTA:
        log(f"«{nombre}» ya no está en «{ESTADO_LISTA}» ({estado(p)}). No la publico.")
        return
    cid = publicar_media(uid, urls, caption)
    media = base.ig("POST", f"/{uid}/media_publish", creation_id=cid)["id"]
    link = base.ig("GET", f"/{media}", fields="permalink").get("permalink", "")
    hoy = dt.datetime.now(base.TZ).strftime("%Y-%m-%d %H:%M")
    marca.write_text(json.dumps({"media_id": media, "permalink": link, "fecha": hoy, "notion": p["id"]}, ensure_ascii=False), encoding="utf-8")
    subir(wt, f"Publicada País Lector {pid}")
    actualizar(p, ESTADO_PUBLICADA, f"Publicador {hoy}: publicada en Instagram, {link}",
               {"Instagram": {"url": link or None}, "Dónde salió": donde_salio_mas(p, "Instagram")})
    log(f"Publicada: {link}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--pagina")
    ap.add_argument("--hay", action="store_true")
    a = ap.parse_args()
    usar_cuenta_pl()
    ahora = dt.datetime.now(base.TZ)

    if a.hay:
        hay = any((cuando_toca(p) or ahora) <= ahora for p in piezas_programadas())
        log("Hay una pieza de País Lector para publicar." if hay else "No hay piezas de País Lector que ya toque publicar.")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
                fh.write(f"hay={'si' if hay else 'no'}\n")
        return 0

    if a.pagina:
        pid = re.sub(r"[^0-9a-f]", "", a.pagina.split("?")[0].lower())[-32:]
        pg = base.n_req("GET", f"/pages/{pid}")
        if not a.seco and estado(pg) != ESTADO_LISTA:
            log(f"La página está en «{estado(pg)}». Solo se publican piezas en «{ESTADO_LISTA}».")
            return 1
        listas = [pg]
    else:
        listas = [p for p in piezas_programadas() if (cuando_toca(p) or ahora) <= ahora]
    if not listas:
        log("No hay piezas de País Lector que ya toque publicar.")
        return 0
    uid, usuario = base.cuenta()
    limite = base.ig("GET", f"/{uid}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
    log(f"Cuenta @{usuario}. Publicaciones por API en 24 h: {limite.get('quota_usage')} de {limite.get('config', {}).get('quota_total')}.")
    wt = base.rama_publicados()
    base.git("config", "user.name", "País Lector publicador", cwd=wt)
    p = listas[0]
    try:
        una_pieza(p, a.seco, uid, wt)
    except Alto as e:
        log(f"No se publica «{titulo(p)}»: {e}")
        if not a.seco:
            actualizar(p, ESTADO_REGRESO, f"Publicador {ahora:%Y-%m-%d %H:%M}: no se publicó porque {e}. Corrige y regrésala a «{ESTADO_LISTA}».")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
