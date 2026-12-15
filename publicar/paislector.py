#!/usr/bin/env python3
"""País Lector · publicador de Instagram (feed y stories) y Facebook.

Lee la «Hoja maestra de producción» de Notion (🌐 País Lector / Producción de contenido) y
publica las piezas en «Aprobado» cuya fecha de «Publicación» ya llegó, con el token propio de
País Lector (app «Publicador País Lector», portfolio «Un País Lector»).

Por cada red marcada en «Redes»:
  IG feed   → «Láminas» (1 a 10, en orden) + «Caption»
  IG story  → cada archivo de «Story» como una story
  Facebook  → siempre una sola imagen: la de «Imagen Facebook» + «Caption Facebook»
              («Caption Facebook» vacío = el mismo «Caption»). Nunca sube las láminas.
              Sin «Imagen Facebook», Facebook no sale y lo anota en «Notas».
Cada red va por su lado: si una no puede salir (más de 10 láminas, Facebook sin imagen…),
las demás salen igual, la fila queda en Error con la razón y, al regresarla a «Aprobado»,
solo sube lo que faltó.
TikTok, YouTube Shorts, X y WordPress todavía no los publica: lo anota en «Notas» (X está en pausa).

Al terminar: «Enlace» = el post de Instagram (o el de Facebook si no hubo feed), Estado → Publicado
y los enlaces de cada red en «Notas». Si algo falla: Estado → Error con la razón en «Notas»; no
reintenta hasta que Andrés regrese la fila a «Aprobado», y entonces solo sube lo que faltó
(lo que ya salió queda anotado en la rama «publicados» y nunca se duplica).

Secretos: PL_IG_TOKEN (token del usuario del sistema «Publicador País Lector»), NOTION_TOKEN.
Variables: PL_IG_USUARIO (por defecto unpaislector), PL_IG_USER_ID y PL_FB_PAGE_ID (opcionales).

Uso:
  python3 publicar/paislector.py                  publica la siguiente pieza que ya toque
  python3 publicar/paislector.py --verificar      solo lee: cuenta, página, permisos y Notion; no publica ni escribe
  python3 publicar/paislector.py --seco           arma todo menos publicar y escribir en Notion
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

DATA_SOURCE = os.environ.get("PL_DATA_SOURCE", "434922db-826c-8183-afdc-000b0b32f688")  # Hoja maestra de producción
ESTADO_LISTA, ESTADO_PUBLICADA, ESTADO_ERROR = "Aprobado", "Publicado", "Error"
CARPETA = "paislector"
# opción de «Redes» → clave interna, en el orden en que se publican
REDES = {"IG feed": "instagram", "IG story": "story", "Facebook": "facebook"}
SIN_PUBLICADOR = ("TikTok", "YouTube Shorts", "X", "WordPress")
log = base.log
Alto = base.Alto


def usar_cuenta_pl():
    """El código de Moneta lee IG_TOKEN, IG_USUARIO e IG_USER_ID; aquí valen los de País Lector."""
    tok = os.environ.get("PL_IG_TOKEN", "").strip()
    if not tok:
        raise SystemExit("Falta el secreto PL_IG_TOKEN (token de «Publicador País Lector»). No hago nada.")
    os.environ["IG_TOKEN"] = tok
    os.environ["IG_USUARIO"] = os.environ.get("PL_IG_USUARIO", "").strip() or "unpaislector"
    os.environ["IG_USER_ID"] = os.environ.get("PL_IG_USER_ID", "").strip()


# ------------------------------------------------------------------ Notion
def piezas_aprobadas():
    filtro = {"and": [
        {"property": "Estado", "status": {"equals": ESTADO_LISTA}},
        {"property": "Publicación", "date": {"is_not_empty": True}},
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


def pid_humano(p):
    u = (p["properties"].get("ID", {}) or {}).get("unique_id") or {}
    return f"{u.get('prefix') or 'PROD'}-{u['number']}" if u.get("number") is not None else ""


def titulo(p):
    t = base.texto_prop(p, "Título")
    i = pid_humano(p)
    return f"{i} {t}".strip() if i else t


def archivos(p, columna):
    """[(nombre, url)] en el orden de la columna; si todos los nombres llevan número, por número."""
    out = []
    for f in p["properties"].get(columna, {}).get("files", []):
        url = (f.get("file") or f.get("external") or {}).get("url")
        if url:
            out.append((f.get("name", ""), url))
    if out and all(re.search(r"\d", n) for n, _ in out):     # PROD-7_01.png, PROD-7_02.png…
        out.sort(key=lambda x: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", x[0])])
    return out


def actualizar(p, nuevo_estado, linea, extra=None):
    props = {"Notas": base.notas_mas(p, linea)}
    if nuevo_estado:
        props["Estado"] = {"status": {"name": nuevo_estado}}
    props.update(extra or {})
    base.n_req("PATCH", f"/pages/{p['id']}", json={"properties": props})


def redes_de(p):
    """(claves que este publicador sube, opciones marcadas que todavía no sube)."""
    marcadas = [o["name"] for o in p["properties"].get("Redes", {}).get("multi_select", [])]
    si = [REDES[r] for r in REDES if r in marcadas]
    no = [r for r in marcadas if r not in REDES]
    return si, no


# ------------------------------------------------------------------ textos e imágenes
def caption_de(p):
    cap = base.texto_prop(p, "Caption").strip()
    if not cap:
        raise Alto("la columna «Caption» está vacía")
    if cap.startswith("[BORRADOR]"):
        raise Alto("el caption todavía empieza con [BORRADOR]; quítalo cuando lo apruebes")
    if len(cap) > base.MAX_CAPTION:
        raise Alto(f"el caption mide {len(cap)} caracteres y Instagram acepta {base.MAX_CAPTION}")
    return cap


def caption_fb_de(p):
    cap = base.texto_prop(p, "Caption Facebook").strip() or base.texto_prop(p, "Caption").strip()
    if not cap:
        raise Alto("Facebook no tiene texto: «Caption Facebook» y «Caption» están vacíos")
    if cap.startswith("[BORRADOR]"):
        raise Alto("el texto de Facebook todavía empieza con [BORRADOR]; quítalo cuando lo apruebes")
    return cap


def descargar(lams, destino, que="lámina"):
    destino.mkdir(parents=True, exist_ok=True)
    out = []
    for i, (nombre, url) in enumerate(lams, 1):
        r = requests.get(url, timeout=120)
        if r.status_code >= 400:
            raise RuntimeError(f"no pude descargar la {que} {i} ({nombre}): {r.status_code}")
        f = destino / f"orig_{i:02d}"
        f.write_bytes(r.content)
        try:
            from PIL import Image
            Image.open(f).verify()
        except Exception:
            raise Alto(f"la {que} {i} ({nombre}) no es una imagen que pueda leer; sube JPG o PNG")
        out.append(f)
    return out


def a_jpeg_story(origs, destino, prefijo="story"):
    from PIL import Image
    destino.mkdir(parents=True, exist_ok=True)
    out = []
    for i, f in enumerate(origs, 1):
        im = Image.open(f).convert("RGB")
        j = destino / f"{prefijo}_{i:02d}.jpg"
        im.save(j, "JPEG", quality=92, optimize=True)
        out.append(j)
    return out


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
            return pg["id"], pg["access_token"], pg.get("name")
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


# ------------------------------------------------------------------ Instagram
def publicar_feed(uid, urls, caption):
    if len(urls) == 1:
        c = base.ig("POST", f"/{uid}/media", image_url=urls[0], caption=caption)["id"]
        base.esperar_contenedor(c)
    else:
        c = base.publicar_carrusel(uid, urls, caption)
    media = base.ig("POST", f"/{uid}/media_publish", creation_id=c)["id"]
    return media, base.ig("GET", f"/{media}", fields="permalink").get("permalink", "")


def publicar_stories(uid, urls):
    ids, links = [], []
    for u in urls:
        c = base.ig("POST", f"/{uid}/media", image_url=u, media_type="STORIES")["id"]
        base.esperar_contenedor(c)
        m = base.ig("POST", f"/{uid}/media_publish", creation_id=c)["id"]
        ids.append(m)
        try:
            links.append(base.ig("GET", f"/{m}", fields="permalink").get("permalink", ""))
        except RuntimeError:
            links.append("")
    return ",".join(ids), next((l for l in links if l), "")


# ------------------------------------------------------------------ flujo
NOMBRE = {"instagram": "Instagram", "story": "la story de Instagram", "facebook": "Facebook"}


def leer_marca(marca):
    return json.loads(marca.read_text(encoding="utf-8")) if marca.exists() else {}


def enlaces(m):
    return ", ".join(f"{NOMBRE[k]} {m[k].get('permalink') or '(sin enlace)'}" for k in REDES.values() if k in m)


def enlace_principal(m):
    for k in ("instagram", "facebook", "story"):
        if m.get(k, {}).get("permalink"):
            return m[k]["permalink"]
    return None


def una_pieza(p, seco, uid, wt):
    """Publica lo que falte de la pieza. 0 = todo salió; 1 = alguna red falló (queda en Error)."""
    nombre = titulo(p)
    pid = p["id"].replace("-", "")
    carpeta = f"{CARPETA}/{pid}"
    marca = wt / carpeta / "publicado.json"
    m = leer_marca(marca)
    redes, sin = redes_de(p)
    if not redes:
        raise Alto("«Redes» no tiene marcada ninguna red que publique por ahora (IG feed, IG story o Facebook)"
                   + (f"; marcaste {', '.join(sin)}" if sin else ""))
    nota_sin = f" {', '.join(sin)} no se publica todavía desde aquí." if sin else ""
    faltan = [r for r in redes if r not in m]
    if not faltan:
        log(f"«{nombre}» ya se había publicado: {enlaces(m)}")
        if not seco:
            actualizar(p, ESTADO_PUBLICADA, f"Publicador: ya estaba publicada ({enlaces(m)}).{nota_sin}",
                       {"Enlace": {"url": enlace_principal(m)}})
        return 0

    if seco and "facebook" not in redes and "facebook" not in m:
        faltan.append("facebook")     # la simulación también enseña cómo saldría en Facebook; no publica nada
        log("«Redes» no tiene marcada Facebook; en la simulación muestro también cómo saldría si la marcas.")
    # Cada red se revisa por separado: si una no puede salir (p. ej. más de 10 láminas para el
    # carrusel, o Facebook sin «Imagen Facebook»), las demás salen igual y la razón queda en «Notas».
    previos = []

    def descarta(red, motivo):
        faltan.remove(red)
        previos.append(f"{NOMBRE[red]} no salió: {motivo}.")
        log(f"✗ {NOMBRE[red]} no saldría: {motivo}.")

    cap_ig = cap_fb = page = None
    lams, stos, fbimg = [], [], []
    if "instagram" in faltan:
        try:
            cap_ig = caption_de(p)
            lams = archivos(p, "Láminas")
            if not lams:
                raise Alto("la columna «Láminas» está vacía")
            if len(lams) > base.MAX_LAMINAS:
                raise Alto(f"la pieza tiene {len(lams)} láminas y la API de Instagram acepta {base.MAX_LAMINAS} "
                           f"por carrusel; déjala en {base.MAX_LAMINAS}")
        except Alto as e:
            descarta("instagram", e)
            cap_ig, lams = None, []
    if "story" in faltan:
        stos = archivos(p, "Story")
        if not stos:
            descarta("story", "«Redes» pide IG story y la columna «Story» está vacía")
    if "facebook" in faltan:
        try:
            fbimg = archivos(p, "Imagen Facebook")
            if not fbimg:
                raise Alto("la columna «Imagen Facebook» está vacía (Facebook publica solo esa imagen, nunca las láminas)")
            if len(fbimg) > 1:
                raise Alto(f"«Imagen Facebook» tiene {len(fbimg)} archivos; deja solo uno (la imagen 4:5 de Facebook)")
            cap_fb = caption_fb_de(p)
            page = pagina_fb(uid)    # si falta el permiso, se sabe antes de publicar nada
        except Alto as e:
            descarta("facebook", e)
            cap_fb, fbimg = None, []
    if not faltan:
        raise Alto("; ".join(p_[:-1].replace(" no salió:", " no puede salir:") for p_ in previos))

    tmp = pathlib.Path(tempfile.mkdtemp())
    jpgs = base.a_jpeg(descargar(lams, tmp / "l"), wt / carpeta) if lams else []
    sjpgs = a_jpeg_story(descargar(stos, tmp / "s", "story"), wt / carpeta) if stos else []
    fjpgs = a_jpeg_story(descargar(fbimg, tmp / "f", "imagen de Facebook"), wt / carpeta, "facebook") if fbimg else []
    log(f"«{nombre}»: {len(jpgs)} láminas, {len(sjpgs)} stories; sale en {', '.join(NOMBRE[r] for r in faltan)}.{nota_sin}")
    if fjpgs:
        from PIL import Image
        w, h = Image.open(fjpgs[0]).size
        log(f"Facebook: una sola imagen, «{fbimg[0][0]}» ({w} x {h}), con el texto de «Caption Facebook».")
    if seco:
        log("--seco: no subo imágenes ni publico.")
        if cap_ig:
            log("----- caption Instagram -----\n" + cap_ig)
        if cap_fb:
            log("----- texto Facebook -----\n" + cap_fb)
        return 0

    sha = subir(wt, f"Imágenes de País Lector {pid}")
    urls = base.urls_publicas(sha, [f"{carpeta}/{j.name}" for j in jpgs])
    surls = base.urls_publicas(sha, [f"{carpeta}/{j.name}" for j in sjpgs])
    furls = base.urls_publicas(sha, [f"{carpeta}/{j.name}" for j in fjpgs])
    p = base.n_req("GET", f"/pages/{p['id']}")        # ¿sigue aprobada?
    if estado(p) != ESTADO_LISTA:
        log(f"«{nombre}» ya no está en «{ESTADO_LISTA}» ({estado(p)}). No la publico.")
        return 0

    fallos = list(previos)
    for red in faltan:
        hoy = dt.datetime.now(base.TZ).strftime("%Y-%m-%d %H:%M")
        try:
            if red == "instagram":
                media, link = publicar_feed(uid, urls, cap_ig)
            elif red == "story":
                media, link = publicar_stories(uid, surls)
            else:
                media, link = publicar_fb(page[0], page[1], furls, cap_fb)
        except (RuntimeError, Alto) as e:
            fallos.append(f"{NOMBRE[red]} falló: {e}")
            log(fallos[-1])
            continue
        m[red] = {"media_id": media, "permalink": link, "fecha": hoy, "notion": p["id"]}
        marca.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        subir(wt, f"Publicada País Lector {pid} en {red}")
        log(f"Publicada en {NOMBRE[red]}: {link}")

    hoy = dt.datetime.now(base.TZ).strftime("%Y-%m-%d %H:%M")
    if fallos:
        linea = (f"Publicador {hoy}: " + ("salió en " + enlaces(m) + ". " if m else "no salió nada. ")
                 + " ".join(fallos) + f" Para reintentar solo lo que faltó, regrésala a «{ESTADO_LISTA}».{nota_sin}")
        actualizar(p, ESTADO_ERROR, linea, {"Enlace": {"url": enlace_principal(m)}} if m else None)
        return 1
    actualizar(p, ESTADO_PUBLICADA, f"Publicador {hoy}: publicada en {enlaces(m)}.{nota_sin}", {"Enlace": {"url": enlace_principal(m)}})
    return 0


def verificar():
    """Solo lectura: confirma token, cuenta, página, permisos y acceso a Notion. No publica ni escribe."""
    ok = True
    uid, usuario = base.cuenta()
    info = base.ig("GET", f"/{uid}", fields="followers_count,media_count")
    log(f"✓ Instagram: @{usuario}, {info.get('followers_count', 0):,} seguidores, {info.get('media_count', 0):,} posts.")
    lim = base.ig("GET", f"/{uid}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
    log(f"✓ Puede publicar: lleva {lim.get('quota_usage')} de {lim.get('config', {}).get('quota_total')} publicaciones por API en 24 h.")
    try:
        ult = base.ig("GET", f"/{uid}/media", fields="id,permalink", limit=1).get("data", [])
        if ult:
            base.ig("GET", f"/{ult[0]['id']}/insights", metric="reach")
            log(f"✓ Estadísticas: lee el alcance del último post ({ult[0].get('permalink')}).")
        else:
            log("· Estadísticas: la cuenta no tiene posts para probar.")
    except RuntimeError as e:
        ok = False
        log(f"✗ Estadísticas: no pude leerlas ({e}). Falta instagram_manage_insights en el token.")
    try:
        pg = pagina_fb(uid)
        fb("GET", f"/{pg[0]}", pg[1], fields="id,name")
        log(f"✓ Facebook: puede publicar en la página «{pg[2]}».")
    except (Alto, RuntimeError) as e:
        ok = False
        log(f"✗ Facebook: {e}")
    try:
        r = base.n_req("POST", f"/data_sources/{DATA_SOURCE}/query",
                       json={"filter": {"property": "Estado", "status": {"equals": ESTADO_LISTA}}, "page_size": 100})
        log(f"✓ Notion: lee la Hoja maestra de producción; {len(r.get('results', []))} piezas en «{ESTADO_LISTA}».")
    except Exception as e:  # noqa: BLE001
        ok = False
        log(f"✗ Notion: no pude leer la Hoja maestra de producción ({e}). Conecta la integración a «Producción de contenido».")
    log("Todo listo." if ok else "Hay algo por arreglar (ver ✗ arriba).")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--pagina")
    ap.add_argument("--hay", action="store_true")
    ap.add_argument("--verificar", action="store_true")
    a = ap.parse_args()
    if a.hay:
        ahora = dt.datetime.now(base.TZ)
        hay = any((cuando_toca(p) or ahora) <= ahora for p in piezas_aprobadas())
        log("Hay una pieza de País Lector para publicar." if hay else "No hay piezas de País Lector que ya toque publicar.")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
                fh.write(f"hay={'si' if hay else 'no'}\n")
        return 0
    usar_cuenta_pl()
    if a.verificar:
        return verificar()
    ahora = dt.datetime.now(base.TZ)

    if a.pagina:
        pid = re.sub(r"[^0-9a-f]", "", a.pagina.split("?")[0].lower())[-32:]
        pg = base.n_req("GET", f"/pages/{pid}")
        if not a.seco and estado(pg) != ESTADO_LISTA:
            log(f"La página está en «{estado(pg)}». Solo se publican piezas en «{ESTADO_LISTA}».")
            return 1
        listas = [pg]
    else:
        listas = [p for p in piezas_aprobadas() if (cuando_toca(p) or ahora) <= ahora]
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
    except (Alto, RuntimeError) as e:
        log(f"No se publica «{titulo(p)}»: {e}")
        if not a.seco:
            actualizar(p, ESTADO_ERROR, f"Publicador {ahora:%Y-%m-%d %H:%M}: no se publicó porque {e}. "
                                        f"Corrige y regrésala a «{ESTADO_LISTA}».")
        return 1


if __name__ == "__main__":
    sys.exit(main())
