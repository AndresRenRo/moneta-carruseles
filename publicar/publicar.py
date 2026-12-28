#!/usr/bin/env python3
"""Moneta · publicador de Instagram.

Toma de Notion las piezas en «Lista», vuelve a dibujar el carrusel con la plantilla
(moneta.py), sube los JPEG a la rama «publicados» de este repositorio y publica el
carrusel con la API oficial de Instagram (Instagram API con inicio de sesión de Facebook,
graph.facebook.com).

Corre en GitHub Actions (.github/workflows/publicar-instagram.yml). Secretos:
  IG_TOKEN       token de usuario del sistema de Meta (empieza con EAA, no caduca), con
                 instagram_basic, instagram_content_publish, pages_show_list y pages_read_engagement
  NOTION_TOKEN   secreto de la integración interna de Notion con acceso a «Piezas — andi»
Variables opcionales:
  IG_USUARIO     usuario de Instagram esperado (sin @). Si el token es de otra cuenta, no publica.
  IG_USER_ID     ID de la cuenta de Instagram (1784…). Si falta, se busca en las páginas del token.

Uso:
  python3 publicar/publicar.py                 publica la siguiente pieza «Lista» que ya toque
  python3 publicar/publicar.py --seco          hace todo menos publicar y escribir en Notion
  python3 publicar/publicar.py --seco --pagina URL
                                               prueba una pieza concreta, esté en el estado que esté
  python3 publicar/publicar.py --ficha F.json --seco [--pngs CARPETA]
                                               prueba local sin Notion ni Instagram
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

RAIZ = pathlib.Path(__file__).resolve().parent.parent
TZ = dt.timezone(dt.timedelta(hours=-6))          # Ciudad de México, sin horario de verano
HORA_DIA_SOLO = 9                                  # si «Publicar» trae solo fecha, sale desde las 9:00

NOTION = "https://api.notion.com/v1"
NOTION_VERSION = "2025-09-03"
DATA_SOURCE = os.environ.get("NOTION_DATA_SOURCE", "c50be95b-20f7-4285-8d11-95021f4a6418")  # Piezas — andi
ESTADO_LISTA, ESTADO_PUBLICADA, ESTADO_REGRESO = "Lista", "Publicada", "Diseñada"

IG = "https://graph.facebook.com/" + os.environ.get("IG_API_VERSION", "v25.0")
RUBRICA_MIN = float(os.environ.get("MONETA_RUBRICA_MIN") or 4)   # solo cuenta con MONETA_AUTO=si
MAX_LAMINAS = 10          # límite de la API para un carrusel
MAX_CAPTION = 2200        # límite de Instagram
RAMA = "publicados"


class Alto(Exception):
    """Un problema de la pieza: no se publica y se avisa en Notion."""


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------ Notion
def n_headers():
    return {"Authorization": "Bearer " + os.environ["NOTION_TOKEN"], "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json"}


def n_req(metodo, ruta, **kw):
    r = requests.request(metodo, NOTION + ruta, headers=n_headers(), timeout=60, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"Notion {metodo} {ruta}: {r.status_code} {r.text[:300]}")
    return r.json()


def piezas_listas():
    filtro = {"property": "Estado", "select": {"equals": ESTADO_LISTA}}
    orden = [{"property": "Publicar", "direction": "ascending"}, {"timestamp": "created_time", "direction": "ascending"}]
    res = n_req("POST", f"/data_sources/{DATA_SOURCE}/query", json={"filter": filtro, "sorts": orden, "page_size": 50})
    return res.get("results", [])


def candidata_auto(ahora):
    """La mejor pieza «Diseñada» para salir hoy sin que nadie la escoja, o None.

    Solo se usa con MONETA_AUTO=si. Una al día, desde las 9:00 y si no hay nada en «Lista». Pide Rúbrica
    de RUBRICA_MIN o más; las Noticias caducan a los 3 días y no se repite la sección anterior si hay otra."""
    if os.environ.get("MONETA_AUTO", "").strip().lower() not in ("si", "sí") or ahora.hour < HORA_DIA_SOLO or piezas_listas():
        return None
    def filas(filtro, orden=None):
        cuerpo = {"filter": filtro, "page_size": 100, **({"sorts": orden} if orden else {})}
        return n_req("POST", f"/data_sources/{DATA_SOURCE}/query", json=cuerpo).get("results", [])
    sec = lambda p: ((p["properties"].get("Sección") or {}).get("select") or {}).get("name")  # noqa: E731
    ultimas = filas({"and": [{"property": "Estado", "select": {"equals": ESTADO_PUBLICADA}},
                             {"property": "Publicar", "date": {"is_not_empty": True}}]},
                    [{"property": "Publicar", "direction": "descending"}])
    if ultimas and cuando_toca(ultimas[0]).astimezone(TZ).date() >= ahora.date():
        return None
    def vigente(p):
        d = (p["properties"].get("Producida") or {}).get("date") or {}
        return sec(p) != "Noticias" or (d.get("start") or "")[:10] >= (ahora.date() - dt.timedelta(days=3)).isoformat()
    cands = [p for p in filas({"and": [{"property": "Estado", "select": {"equals": ESTADO_REGRESO}},
                                       {"property": "Rúbrica", "number": {"greater_than_or_equal_to": RUBRICA_MIN}}]},
                              [{"property": "Rúbrica", "direction": "descending"}])
             if vigente(p) and "no se publicó porque" not in texto_prop(p, "Notas")]
    otra = [p for p in cands if not ultimas or sec(p) != sec(ultimas[0])]
    return (otra or cands or [None])[0]


def texto_prop(p, nombre):
    v = p["properties"].get(nombre, {})
    partes = v.get("rich_text") or v.get("title") or []
    return "".join(x.get("plain_text", "") for x in partes)


def estado(p):
    s = p["properties"].get("Estado", {}).get("select")
    return s["name"] if s else None


def cuando_toca(p):
    """Hora (CDMX) desde la que se puede publicar; None = ya."""
    d = (p["properties"].get("Publicar", {}) or {}).get("date")
    if not d or not d.get("start"):
        return None
    s = d["start"]
    if "T" in s:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=TZ)
    return dt.datetime.fromisoformat(s).replace(hour=HORA_DIA_SOLO, tzinfo=TZ)


def ficha_de_pagina(page_id):
    bloques, cursor = [], None
    while True:
        q = f"/blocks/{page_id}/children?page_size=100" + (f"&start_cursor={cursor}" if cursor else "")
        r = n_req("GET", q)
        bloques += r["results"]
        if not r.get("has_more"):
            break
        cursor = r["next_cursor"]
    codigos = ["".join(x.get("plain_text", "") for x in b["code"]["rich_text"]) for b in bloques if b["type"] == "code"]
    for c in codigos:
        try:
            f = json.loads(c)
        except ValueError:
            continue
        if isinstance(f, dict) and "slides" in f:
            return f
    raise Alto("no encontré la ficha JSON en el cuerpo de la página (bajo «Ficha»)")


def notas_mas(p, linea):
    actual = texto_prop(p, "Notas")
    nuevo = (actual + "\n" if actual else "") + linea
    trozos = [nuevo[i:i + 1900] for i in range(0, len(nuevo), 1900)][:100]
    return {"rich_text": [{"type": "text", "text": {"content": t}} for t in trozos]}


def actualizar(p, nuevo_estado, linea):
    props = {"Notas": notas_mas(p, linea)}
    if nuevo_estado:
        props["Estado"] = {"select": {"name": nuevo_estado}}
    n_req("PATCH", f"/pages/{p['id']}", json={"properties": props})


# ------------------------------------------------------------------ carrusel
def caption_final(f):
    cap = f["caption"].strip()
    fuentes = [x.strip() for x in f.get("fuentes", []) if x.strip()]
    completo = cap + ("\n\nFuentes:\n" + "\n".join("- " + x for x in fuentes) if fuentes else "")
    if len(completo) <= MAX_CAPTION:
        return completo, None
    sin_urls = [re.sub(r":?\s*https?://\S+", "", x).strip() for x in fuentes]
    corto = cap + "\n\nFuentes:\n" + "\n".join("- " + x for x in sin_urls)
    if len(corto) <= MAX_CAPTION:
        return corto, "el caption con fuentes pasaba de 2,200 caracteres; salieron las fuentes sin enlaces"
    if len(cap) <= MAX_CAPTION:
        return cap, "el caption con fuentes pasaba de 2,200 caracteres; salió sin la lista de fuentes"
    raise Alto(f"el caption mide {len(cap)} caracteres y Instagram acepta 2,200")


def dibujar(f, pngs_dir=None):
    """Devuelve la lista de PNG de la pieza, en orden."""
    n = len(f["slides"])
    if n > MAX_LAMINAS:
        raise Alto(f"la pieza tiene {n} láminas y la API de Instagram acepta {MAX_LAMINAS} por carrusel")
    if pngs_dir:
        pngs = sorted(pathlib.Path(pngs_dir).glob("*.png"))
    else:
        tmp = pathlib.Path(tempfile.mkdtemp()) / f"{f['id']}.json"
        tmp.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
        rev = subprocess.run([sys.executable, str(RAIZ / "moneta.py"), "revisar", str(tmp)], capture_output=True, text=True)
        log(rev.stdout.strip())
        if rev.returncode:
            raise Alto("moneta.py revisar marcó errores: " + "; ".join(l.strip() for l in rev.stdout.splitlines() if "ERROR" in l)[:500])
        dis = subprocess.run([sys.executable, str(RAIZ / "moneta.py"), "disenar", str(tmp)], capture_output=True, text=True)
        log(dis.stdout.strip())
        if dis.returncode:
            raise RuntimeError("moneta.py disenar falló: " + (dis.stdout + dis.stderr)[-800:])
        out = RAIZ / "salidas" / f["fecha"] / f["id"]
        pngs = [out / f"moneta_{f['id']}_{i + 1:02d}.png" for i in range(n)]
    if len(pngs) != n or not all(p.exists() for p in pngs):
        raise RuntimeError(f"esperaba {n} PNG y encontré {len(pngs)}")
    return pngs


def a_jpeg(pngs, destino):
    destino.mkdir(parents=True, exist_ok=True)
    salida = []
    for i, p in enumerate(pngs, 1):
        from PIL import Image  # solo al convertir; la revisión de cada 30 min no instala pillow
        im = Image.open(p).convert("RGB")
        w, h = im.size
        if not 0.8 <= w / h <= 1.91:
            raise Alto(f"la lámina {i} mide {w} x {h}; Instagram pide entre 4:5 y 1.91:1")
        j = destino / f"{i:02d}.jpg"
        im.save(j, "JPEG", quality=92, optimize=True)
        salida.append(j)
    return salida


# ------------------------------------------------------------------ rama «publicados» (alojamiento público de los JPEG)
def git(*a, cwd):
    r = subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(a)}: {r.stderr.strip()[:400]}")
    return r.stdout.strip()


def rama_publicados():
    wt = pathlib.Path(tempfile.mkdtemp()) / RAMA
    hay = subprocess.run(["git", "ls-remote", "--exit-code", "--heads", "origin", RAMA], cwd=RAIZ, capture_output=True).returncode == 0
    git("worktree", "prune", cwd=RAIZ)
    if hay:
        git("fetch", "--depth", "1", "origin", f"+{RAMA}:refs/remotes/origin/{RAMA}", cwd=RAIZ)
        git("worktree", "add", "--detach", str(wt), f"origin/{RAMA}", cwd=RAIZ)
    else:
        git("worktree", "add", "--detach", str(wt), cwd=RAIZ)
        git("checkout", "--orphan", f"{RAMA}-nueva-{int(time.time())}", cwd=wt)   # nombre local; se sube como «publicados»
        git("rm", "-rfq", ".", cwd=wt)
        (wt / "README.md").write_text("Imágenes publicadas en Instagram por publicar/publicar.py. No editar a mano.\n", encoding="utf-8")
    git("config", "user.name", "Moneta publicador", cwd=wt)
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com", cwd=wt)
    return wt


def subir(wt, mensaje):
    git("add", "-A", cwd=wt)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=wt).returncode:
        git("commit", "-m", mensaje, cwd=wt)
        git("push", "origin", f"HEAD:refs/heads/{RAMA}", cwd=wt)
    return git("rev-parse", "HEAD", cwd=wt)


def urls_publicas(sha, rel_paths):
    repo = os.environ["GITHUB_REPOSITORY"]
    urls = [f"https://raw.githubusercontent.com/{repo}/{sha}/{p}" for p in rel_paths]
    for u in urls:                                   # espera a que el CDN las sirva
        for _ in range(24):
            r = requests.head(u, timeout=20, allow_redirects=True)
            if r.status_code == 200 and "image/jpeg" in r.headers.get("content-type", ""):
                break
            time.sleep(5)
        else:
            raise RuntimeError(f"la imagen no quedó pública a tiempo: {u}")
    return urls


# ------------------------------------------------------------------ Instagram
def ig(metodo, ruta, **params):
    r = requests.request(metodo, IG + ruta, headers={"Authorization": "Bearer " + os.environ["IG_TOKEN"]},
                         data=params if metodo == "POST" else None, params=None if metodo == "POST" else params, timeout=120)
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code >= 400 or "error" in j:
        e = j.get("error", {})
        raise RuntimeError(f"Instagram {ruta}: {r.status_code} {e.get('message', r.text[:300])} (code {e.get('code')}, subcode {e.get('error_subcode')})")
    return j


def buscar_cuenta(esperado):
    """Busca el ID de la cuenta de Instagram entre las páginas de Facebook que ve el token."""
    vistas = []
    try:
        paginas = ig("GET", "/me/accounts", fields="name,instagram_business_account{id,username}", limit=100).get("data", [])
    except RuntimeError as e:
        log(f"No pude listar las páginas del token: {e}")
        paginas = []
    for pg in paginas:
        c = pg.get("instagram_business_account") or {}
        if c.get("id"):
            vistas.append("@" + c.get("username", "?"))
            if not esperado or c.get("username", "").lower() == esperado:
                return c["id"]
    raise SystemExit(f"No encontré la cuenta de Instagram @{esperado} con este token"
                     + (f" (sí veo: {', '.join(vistas)})" if vistas else "")
                     + ". Pon su ID en la variable IG_USER_ID; la guía explica cómo sacarlo.")


def cuenta():
    esperado = os.environ.get("IG_USUARIO", "").lstrip("@").strip().lower()
    uid = os.environ.get("IG_USER_ID", "").strip() or buscar_cuenta(esperado)
    yo = ig("GET", f"/{uid}", fields="id,username")
    if esperado and yo.get("username", "").lower() != esperado:
        raise SystemExit(f"La cuenta {uid} es @{yo.get('username')} y IG_USUARIO dice @{esperado}. No publico nada.")
    log(f"Cuenta de Instagram: @{yo.get('username')} (ID {yo['id']}).")
    return yo["id"], yo.get("username")


def esperar_contenedor(cid):
    for _ in range(30):                               # hasta 5 minutos
        st = ig("GET", f"/{cid}", fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"el contenedor {cid} quedó en {st}")
        time.sleep(10)
    raise RuntimeError(f"el contenedor {cid} no terminó en 5 minutos")


def publicar_carrusel(uid, urls, caption):
    hijos = []
    for u in urls:
        c = ig("POST", f"/{uid}/media", image_url=u, is_carousel_item="true")["id"]
        esperar_contenedor(c)
        hijos.append(c)
    padre = ig("POST", f"/{uid}/media", media_type="CAROUSEL", children=",".join(hijos), caption=caption)["id"]
    esperar_contenedor(padre)
    return padre


# ------------------------------------------------------------------ flujo
def una_pieza(p, seco, uid, wt):
    titulo = texto_prop(p, "Pieza")
    f = ficha_de_pagina(p["id"])
    caption, aviso = caption_final(f)
    carpeta = f"{f['fecha']}/{f['id']}"
    marca = wt / carpeta / "publicado.json"
    if marca.exists():                                # ya salió en una corrida anterior: solo se cierra en Notion
        m = json.loads(marca.read_text(encoding="utf-8"))
        log(f"«{titulo}» ya se había publicado: {m.get('permalink')}")
        if not seco:
            actualizar(p, ESTADO_PUBLICADA, f"Publicador {m.get('fecha')}: publicada en Instagram, {m.get('permalink')}")
        return
    pngs = dibujar(f)
    jpgs = a_jpeg(pngs, wt / carpeta)
    log(f"«{titulo}»: {len(jpgs)} láminas, caption de {len(caption)} caracteres" + (f" ({aviso})" if aviso else ""))
    if seco:
        log("--seco: no subo imágenes ni publico.\n----- caption -----\n" + caption)
        return
    sha = subir(wt, f"Imágenes de {f['id']}")
    urls = urls_publicas(sha, [f"{carpeta}/{j.name}" for j in jpgs])
    p = n_req("GET", f"/pages/{p['id']}")             # ¿la sigues queriendo publicar?
    if estado(p) != ESTADO_LISTA:
        log(f"«{titulo}» ya no está en «Lista» ({estado(p)}). No la publico.")
        return
    padre = publicar_carrusel(uid, urls, caption)
    media = ig("POST", f"/{uid}/media_publish", creation_id=padre)["id"]
    link = ig("GET", f"/{media}", fields="permalink").get("permalink", "")
    hoy = dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    marca.write_text(json.dumps({"media_id": media, "permalink": link, "fecha": hoy, "notion": p["id"]}, ensure_ascii=False), encoding="utf-8")
    subir(wt, f"Publicada {f['id']}")
    actualizar(p, ESTADO_PUBLICADA, f"Publicador {hoy}: publicada en Instagram, {link}" + (f". Ojo: {aviso}" if aviso else ""))
    log(f"Publicada: {link}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seco", action="store_true", help="no publica ni escribe en Notion")
    ap.add_argument("--ficha", help="prueba local con una ficha JSON, sin Notion")
    ap.add_argument("--pngs", help="con --ficha: usa estos PNG en lugar de dibujar")
    ap.add_argument("--pagina", help="enlace o id de una página de Notion; con --seco la prueba sin importar su estado")
    ap.add_argument("--hay", action="store_true", help="solo dice si hay una pieza «Lista» a la que ya le toca (hay=si/no)")
    a = ap.parse_args()

    if a.hay:                                         # chequeo ligero antes de instalar el navegador
        ahora = dt.datetime.now(TZ)
        auto = candidata_auto(ahora)
        if auto:
            log(f"Selección automática: «{texto_prop(auto, 'Pieza')}».")
            n_req("PATCH", f"/pages/{auto['id']}", json={"properties": {
                "Estado": {"select": {"name": ESTADO_LISTA}}, "Publicar": {"date": {"start": ahora.isoformat(timespec="seconds")}},
                "Notas": notas_mas(auto, f"Selección automática {ahora:%Y-%m-%d %H:%M}: la escogió la Rúbrica.")}})
        hay = any((cuando_toca(p) or ahora) <= ahora for p in piezas_listas())
        log("Hay una pieza «Lista» para publicar." if hay else "No hay piezas en «Lista» que ya toque publicar.")
        salida = os.environ.get("GITHUB_OUTPUT")
        if salida:
            with open(salida, "a") as fh:
                fh.write(f"hay={'si' if hay else 'no'}\n")
        return 0

    if a.ficha:
        f = json.loads(pathlib.Path(a.ficha).read_text(encoding="utf-8"))
        caption, aviso = caption_final(f)
        pngs = dibujar(f, a.pngs)
        jpgs = a_jpeg(pngs, pathlib.Path(tempfile.mkdtemp()) / f["id"])
        log(f"{len(jpgs)} JPEG en {jpgs[0].parent}; caption de {len(caption)} caracteres" + (f" ({aviso})" if aviso else ""))
        log("----- caption -----\n" + caption)
        return 0

    ahora = dt.datetime.now(TZ)
    if a.pagina:
        pid = re.sub(r"[^0-9a-f]", "", a.pagina.split("?")[0].lower())[-32:]
        pg = n_req("GET", f"/pages/{pid}")
        if not a.seco and estado(pg) != ESTADO_LISTA:
            log(f"La página está en «{estado(pg)}». Solo se publican piezas en «Lista».")
            return 1
        listas = [pg]
    else:
        listas = [p for p in piezas_listas() if (cuando_toca(p) or ahora) <= ahora]
    if not listas:
        log("No hay piezas en «Lista» que ya toque publicar.")
        return 0
    uid, usuario = cuenta()
    limite = ig("GET", f"/{uid}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
    log(f"Cuenta @{usuario}. Publicaciones por API en 24 h: {limite.get('quota_usage')} de {limite.get('config', {}).get('quota_total')}.")
    wt = rama_publicados()
    p = listas[0]                                     # una pieza por corrida; la siguiente sale en la próxima
    try:
        una_pieza(p, a.seco, uid, wt)
    except Alto as e:
        log(f"No se publica «{texto_prop(p, 'Pieza')}»: {e}")
        if not a.seco:
            actualizar(p, ESTADO_REGRESO, f"Publicador {ahora:%Y-%m-%d %H:%M}: no se publicó porque {e}. Corrige y regrésala a «Lista».")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
