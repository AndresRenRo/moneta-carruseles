#!/usr/bin/env python3
"""País Lector · publicador de Instagram y Facebook.

Toma de la «Hoja maestra» de Notion las piezas de País Lector en «Programada» que ya
tengan láminas, las convierte a JPEG, las sube a la rama «publicados» de este repositorio
(carpeta paislector/) y publica el carrusel en Instagram y en la página de Facebook
con la misma app y el mismo token que Moneta.

Una pieza sale cuando:
  Proyecto = País Lector, Estado = Programada, «Láminas» con archivos (en orden, 1 a 10),
  «Caption» con texto, y la fecha de «Publicación» ya llegó (solo fecha = desde las 9:00).
«Redes» dice dónde sale (vacío = Instagram y Facebook). «Caption Facebook» es opcional;
si está vacío, Facebook lleva el mismo texto que Instagram.
Al publicar: Estado → Publicada, «Instagram» y «Facebook» = enlaces, «Dónde salió» + cada red.
Si algo está mal antes de publicar: Estado → En acción y la razón en «Notas».
Si Instagram salió y Facebook falló: queda Publicada con la razón en «Notas»; regresarla a
«Programada» reintenta solo Facebook (nunca duplica Instagram).

Secretos: IG_TOKEN, NOTION_TOKEN (los mismos de Moneta).
Variables: PL_IG_USUARIO (por defecto unpaislector), PL_IG_USER_ID y PL_FB_PAGE_ID (opcionales).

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
REDES = ("Instagram", "Facebook")
log = base.log
Alto = base.Alto


def usar_cuenta_pl():
    """El publicador de Moneta lee IG_USUARIO / IG_USER_ID; aquí valen los de País Lector."""
    os.environ["IG_USUARIO"] = os.environ.get("PL_IG_USUARIO", "").strip() or "unpaislector"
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


def redes_de(p):
    """Redes pedidas en «Redes»; vacío = las dos."""
    elegidas = [o["name"] for o in p["properties"].get("Redes", {}).get("multi_select", [])]
    validas = [r for r in REDES if r in elegidas]
    return validas or list(REDES)


def caption_fb_de(p):
    cap = base.texto_prop(p, "Caption Facebook").strip() or base.texto_prop(p, "Caption").strip()
    if not cap:
        raise Alto("Facebook no tiene texto: «Caption Facebook» y «Caption» están vacíos")
    return cap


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


# ------------------------------------------------------------------ Facebook
def fb(metodo, ruta, token, **params):
    r = requests.request(metodo, base.IG + ruta, headers={"Authorization": "Bearer " + token},
                         data=params if metodo == "POST" else None, params=None if metodo == "POST" else params, timeout=120)
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code >= 400 or "error" in j:
        e = j.get("error", {})
        raise RuntimeError(f"Facebook {ruta}: {r.status_code} {e.get('message', r.text[:300])} (code {e.get('code')})")
    return j


def pagina_fb(uid):
    """La página de Facebook ligada a la cuenta de Instagram, con su token de página."""
    fija = os.environ.get("PL_FB_PAGE_ID", "").strip()
    paginas = base.ig("GET", "/me/accounts", fields="id,name,access_token,instagram_business_account{id}", limit=100).get("data", [])
    for pg in paginas:
        ligada = (pg.get("instagram_business_account") or {}).get("id") == uid
        if (fija and pg.get("id") == fija) or (not fija and ligada):
            if not pg.get("access_token"):
                raise Alto(f"el token no trae permiso para publicar en la página «{pg.get('name')}»; falta pages_manage_posts")
            log(f"Página de Facebook: {pg.get('name')} (ID {pg['id']}).")
            return pg["id"], pg["access_token"]
    raise Alto("no encontré la página de Facebook ligada a la cuenta de Instagram con este token"
               + (f" (vi: {', '.join(p.get('name', '?') for p in paginas)})" if paginas else ""))


def publicar_fb(page, token, urls, mensaje):
    if len(urls) == 1:
        r = fb("POST", f"/{page}/photos", token, url=urls[0], message=mensaje)
        post = r.get("post_id") or r["id"]
    else:
        params = {"message": mensaje}
        for i, u in enumerate(urls):
            foto = fb("POST", f"/{page}/photos", token, url=u, published="false")["id"]
            params[f"attached_media[{i}]"] = json.dumps({"media_fbid": foto})
        post = fb("POST", f"/{page}/feed", token, **params)["id"]
    link = fb("GET", f"/{post}", token, fields="permalink_url").get("permalink_url", "")
    return post, link


# ------------------------------------------------------------------ flujo
def publicar_media(uid, urls, caption):
    if len(urls) == 1:
        c = base.ig("POST", f"/{uid}/media", image_url=urls[0], caption=caption)["id"]
        base.esperar_contenedor(c)
        return c
    return base.publicar_carrusel(uid, urls, caption)


def leer_marca(marca):
    if not marca.exists():
        return {}
    m = json.loads(marca.read_text(encoding="utf-8"))
    if "permalink" in m and "instagram" not in m:          # formato anterior: solo Instagram
        m = {"instagram": m}
    return m


def props_publicada(p, m):
    extra = {}
    donde = {"multi_select": [{"name": o["name"]} for o in p["properties"].get("Dónde salió", {}).get("multi_select", [])]}
    for red in REDES:
        d = m.get(red.lower())
        if d:
            extra[red] = {"url": d.get("permalink") or None}
            if red not in [o["name"] for o in donde["multi_select"]]:
                donde["multi_select"].append({"name": red})
    extra["Dónde salió"] = donde
    return extra


def una_pieza(p, seco, uid, wt):
    """Publica lo que falte de la pieza. Devuelve 0 si todo salió, 1 si una red falló después de publicar otra."""
    nombre = titulo(p)
    pid = p["id"].replace("-", "")
    carpeta = f"{CARPETA}/{pid}"
    marca = wt / carpeta / "publicado.json"
    m = leer_marca(marca)
    redes = redes_de(p)
    faltan = [r for r in redes if r.lower() not in m]
    if not faltan:
        hechas = ", ".join(f"{r} {m[r.lower()].get('permalink')}" for r in redes)
        log(f"«{nombre}» ya se había publicado: {hechas}")
        if not seco:
            actualizar(p, ESTADO_PUBLICADA, f"Publicador: ya estaba publicada ({hechas})", props_publicada(p, m))
        return 0
    cap_ig = caption_de(p) if "Instagram" in faltan else None
    cap_fb = caption_fb_de(p) if "Facebook" in faltan else None
    page = pagina_fb(uid) if "Facebook" in faltan else None    # si falta el permiso, se sabe antes de publicar nada
    lams = laminas(p)
    origs = descargar(lams, pathlib.Path(tempfile.mkdtemp()))
    jpgs = base.a_jpeg(origs, wt / carpeta)
    log(f"«{nombre}»: {len(jpgs)} láminas; sale en {', '.join(faltan)}")
    if seco:
        if cap_ig:
            log("--seco: no subo imágenes ni publico.\n----- caption Instagram -----\n" + cap_ig)
        if cap_fb:
            log("----- texto Facebook -----\n" + cap_fb)
        return 0
    sha = subir(wt, f"Imágenes de País Lector {pid}")
    urls = base.urls_publicas(sha, [f"{carpeta}/{j.name}" for j in jpgs])
    p = base.n_req("GET", f"/pages/{p['id']}")        # ¿sigue programada?
    if estado(p) != ESTADO_LISTA:
        log(f"«{nombre}» ya no está en «{ESTADO_LISTA}» ({estado(p)}). No la publico.")
        return 0

    fallo = None
    for red in faltan:
        hoy = dt.datetime.now(base.TZ).strftime("%Y-%m-%d %H:%M")
        try:
            if red == "Instagram":
                cid = publicar_media(uid, urls, cap_ig)
                media = base.ig("POST", f"/{uid}/media_publish", creation_id=cid)["id"]
                link = base.ig("GET", f"/{media}", fields="permalink").get("permalink", "")
            else:
                media, link = publicar_fb(page[0], page[1], urls, cap_fb)
        except (RuntimeError, Alto) as e:
            if not any(r.lower() in m for r in REDES):
                raise Alto(f"{red} rechazó la publicación: {e}")
            fallo = f"{red} falló: {e}"
            log(fallo)
            continue
        m[red.lower()] = {"media_id": media, "permalink": link, "fecha": hoy, "notion": p["id"]}
        marca.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        subir(wt, f"Publicada País Lector {pid} en {red}")
        log(f"Publicada en {red}: {link}")

    hoy = dt.datetime.now(base.TZ).strftime("%Y-%m-%d %H:%M")
    hechas = ", ".join(f"{r} {m[r.lower()].get('permalink')}" for r in redes if r.lower() in m)
    linea = f"Publicador {hoy}: publicada en {hechas}"
    if fallo:
        linea += f". {fallo}. Para reintentar solo esa red, regrésala a «{ESTADO_LISTA}»"
    actualizar(p, ESTADO_PUBLICADA, linea, props_publicada(p, m))
    return 1 if fallo else 0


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
        return una_pieza(p, a.seco, uid, wt)
    except Alto as e:
        log(f"No se publica «{titulo(p)}»: {e}")
        if not a.seco:
            actualizar(p, ESTADO_REGRESO, f"Publicador {ahora:%Y-%m-%d %H:%M}: no se publicó porque {e}. Corrige y regrésala a «{ESTADO_LISTA}».")
        return 1


if __name__ == "__main__":
    sys.exit(main())
