#!/usr/bin/env python3
"""LinkedIn · publicador del perfil personal de Andrés Rendón.

Sistema aparte de Moneta y País Lector: su propia tabla en Notion («Posts de LinkedIn», en
🧠 Sistema Andrés / LinkedIn · Andrés Rendón), su propio token y su propio flujo de GitHub.

Publica las filas con Estado «Aprobado», Tipo «Post» y fecha en «Publicación» que ya llegó
(hora de Ciudad de México): el «Texto» tal cual y, si hay, la imagen de «Imagen» con su
«Texto alternativo». Usa la API oficial de LinkedIn (Posts API e Images API) con el permiso
w_member_social. Las filas de Tipo «Perfil» (titular, Acerca de) nunca se publican.

Al salir: «Enlace» = el post, Estado → Publicado y una línea en «Notas».
Si algo falla: Estado → Error con la razón en «Notas». No reintenta hasta que Andrés la regrese
a «Aprobado». Antes de subir deja en «Notas» la marca «subiendo»; si una corrida se cae a la mitad,
la siguiente la pasa a Error para que revise su perfil antes de reintentar (nunca se duplica a ciegas).

Secretos:  LI_TOKEN (token de acceso de la app, dura 60 días), NOTION_TOKEN.
Opcionales: LI_CLIENT_ID y LI_CLIENT_SECRET (solo para avisar cuántos días le quedan al token).
Variables: LI_DATA_SOURCE (la tabla), LI_API_VERSION (AAAAMM; por defecto, la de hace dos meses).

Uso:
  python3 publicar/linkedin.py                 publica la siguiente fila que ya toque (una por corrida)
  python3 publicar/linkedin.py --hay           solo dice si hay algo que publicar
  python3 publicar/linkedin.py --verificar     solo lee: token, cuenta, días restantes y Notion
  python3 publicar/linkedin.py --seco          arma todo menos publicar y escribir en Notion
  python3 publicar/linkedin.py --seco --pagina URL   prueba una fila concreta, esté como esté
"""
import argparse
import datetime as dt
import os
import re
import sys
import time

import requests

TZ = dt.timezone(dt.timedelta(hours=-6))          # Ciudad de México, sin horario de verano
HORA_DIA_SOLO = 9                                  # si «Publicación» trae solo fecha, sale desde las 9:00

NOTION = "https://api.notion.com/v1"
NOTION_VERSION = "2025-09-03"
DATA_SOURCE = os.environ.get("LI_DATA_SOURCE", "").strip() or "436922db-826c-81de-9cfb-000b377f4edd"  # Posts de LinkedIn
ESTADO_LISTO, ESTADO_PUBLICADO, ESTADO_ERROR = "Aprobado", "Publicado", "Error"
TIPO_POST = "Post"

LI = "https://api.linkedin.com"
MAX_TEXTO = 3000                                   # límite de LinkedIn para el texto de un post
MAX_IMAGEN = 8 * 1024 * 1024
TIPOS_IMAGEN = {"image/jpeg", "image/png", "image/gif"}
MARCA_SUBIENDO = "subiendo a LinkedIn"
AVISO_DIAS = 10                                    # avisa cuando al token le queden menos días


class Alto(Exception):
    """Un problema de la fila: no se publica y se avisa en Notion."""


def log(*a):
    print(*a, flush=True)


def aviso(msg):
    """Sale como advertencia amarilla en GitHub Actions."""
    print(f"::warning::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"AVISO: {msg}", flush=True)


def ahora():
    return dt.datetime.now(TZ)


# ------------------------------------------------------------------ Notion
def n_req(metodo, ruta, **kw):
    h = {"Authorization": "Bearer " + os.environ["NOTION_TOKEN"], "Notion-Version": NOTION_VERSION,
         "Content-Type": "application/json"}
    r = requests.request(metodo, NOTION + ruta, headers=h, timeout=60, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"Notion {metodo} {ruta}: {r.status_code} {r.text[:300]}")
    return r.json()


def filas_aprobadas():
    filtro = {"and": [
        {"property": "Estado", "status": {"equals": ESTADO_LISTO}},
        {"property": "Tipo", "select": {"equals": TIPO_POST}},
        {"property": "Publicación", "date": {"is_not_empty": True}},
    ]}
    orden = [{"property": "Publicación", "direction": "ascending"}, {"timestamp": "created_time", "direction": "ascending"}]
    res = n_req("POST", f"/data_sources/{DATA_SOURCE}/query", json={"filter": filtro, "sorts": orden, "page_size": 50})
    return res.get("results", [])


def texto_prop(p, nombre):
    v = p["properties"].get(nombre, {})
    partes = v.get("rich_text") or v.get("title") or []
    return "".join(x.get("plain_text", "") for x in partes)


def estado(p):
    s = p["properties"].get("Estado", {}).get("status")
    return s["name"] if s else None


def tipo(p):
    s = p["properties"].get("Tipo", {}).get("select")
    return s["name"] if s else None


def enlace(p):
    return p["properties"].get("Enlace", {}).get("url")


def cuando_toca(p):
    d = (p["properties"].get("Publicación", {}) or {}).get("date")
    if not d or not d.get("start"):
        return None
    s = d["start"]
    if "T" in s:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=TZ)
    return dt.datetime.fromisoformat(s).replace(hour=HORA_DIA_SOLO, tzinfo=TZ)


def titulo(p):
    u = (p["properties"].get("ID", {}) or {}).get("unique_id") or {}
    i = f"{u.get('prefix') or 'LKDN'}-{u['number']}" if u.get("number") is not None else ""
    return f"{i} {texto_prop(p, 'Post')}".strip()


def rico(texto):
    trozos = [texto[i:i + 1900] for i in range(0, len(texto), 1900)][:100]
    return {"rich_text": [{"type": "text", "text": {"content": t}} for t in trozos]}


def notas_mas(p, linea):
    actual = texto_prop(p, "Notas")
    return rico((actual + "\n" if actual else "") + linea)


def ultima_nota(p):
    lineas = [l for l in texto_prop(p, "Notas").splitlines() if l.strip()]
    return lineas[-1] if lineas else ""


def actualizar(p, nuevo_estado, linea, extra=None, intentos=1):
    props = {"Notas": notas_mas(p, linea)}
    if nuevo_estado:
        props["Estado"] = {"status": {"name": nuevo_estado}}
    props.update(extra or {})
    for i in range(intentos):
        try:
            return n_req("PATCH", f"/pages/{p['id']}", json={"properties": props})
        except RuntimeError:
            if i == intentos - 1:
                raise
            time.sleep(5 * (i + 1))


def imagen_de(p):
    """(nombre, url) de la primera imagen, o None. Más de una es un error: LinkedIn lleva una."""
    fs = []
    for f in p["properties"].get("Imagen", {}).get("files", []):
        url = (f.get("file") or f.get("external") or {}).get("url")
        if url:
            fs.append((f.get("name", "imagen"), url))
    if len(fs) > 1:
        raise Alto(f"«Imagen» tiene {len(fs)} archivos y este publicador sube uno solo; deja uno")
    return fs[0] if fs else None


# ------------------------------------------------------------------ texto de LinkedIn
# La Posts API usa el formato «little text»: estos caracteres van escapados o el post se corta.
RESERVADOS = set("\\|{}@[]()<>#*_~")
HASHTAG = re.compile(r"(?<![\w#])#([^\W_]+)", re.UNICODE)


def escapar(s):
    return "".join("\\" + c if c in RESERVADOS else c for c in s)


def a_little_text(texto):
    """Escapa lo reservado y convierte #palabra en hashtag de verdad."""
    out, pos = [], 0
    for m in HASHTAG.finditer(texto):
        out.append(escapar(texto[pos:m.start()]))
        out.append("{hashtag|\\#|" + m.group(1) + "}")
        pos = m.end()
    out.append(escapar(texto[pos:]))
    return "".join(out)


def texto_de(p):
    t = texto_prop(p, "Texto").strip()
    if not t:
        raise Alto("la columna «Texto» está vacía")
    if t.upper().startswith("[BORRADOR]"):
        raise Alto("el texto todavía empieza con [BORRADOR]; quítalo cuando lo apruebes")
    if len(t) > MAX_TEXTO:
        raise Alto(f"el texto mide {len(t)} caracteres y LinkedIn acepta {MAX_TEXTO}")
    return t


# ------------------------------------------------------------------ LinkedIn
def version_inicial():
    v = os.environ.get("LI_API_VERSION", "").strip()
    if v:
        return v
    d = ahora().date().replace(day=1) - dt.timedelta(days=45)   # hace ~2 meses: ya existe y sigue vigente
    return d.strftime("%Y%m")


def version_anterior(v):
    y, m = int(v[:4]), int(v[4:6])
    y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return f"{y}{m:02d}"


VERSION = {"v": None}


def li(metodo, ruta, **kw):
    """Llamada a /rest con la versión mensual; si LinkedIn ya no acepta esa versión, prueba meses anteriores."""
    if VERSION["v"] is None:
        VERSION["v"] = version_inicial()
    for _ in range(4):
        h = {"Authorization": "Bearer " + os.environ["LI_TOKEN"], "LinkedIn-Version": VERSION["v"],
             "X-Restli-Protocol-Version": "2.0.0", "Content-Type": "application/json"}
        r = requests.request(metodo, LI + ruta, headers=h, timeout=90, **kw)
        if r.status_code == 426 or (r.status_code == 400 and ("NONEXISTENT_VERSION" in r.text or "Requested version" in r.text)):
            viejo = VERSION["v"]
            VERSION["v"] = version_anterior(viejo)
            log(f"LinkedIn no aceptó la versión {viejo}; pruebo {VERSION['v']}.")
            continue
        return r
    return r


def li_error(r, que):
    if r.status_code == 401:
        return f"LinkedIn rechazó el token al {que} (401). Probablemente venció: renuévalo (cada 60 días) y regresa la fila a «Aprobado»"
    if r.status_code == 403:
        return f"LinkedIn negó el permiso al {que} (403). Revisa que la app tenga «Share on LinkedIn» y que el token incluya w_member_social"
    if r.status_code == 429:
        return f"LinkedIn pidió esperar al {que} (429, demasiadas llamadas). Regrésala a «Aprobado» más tarde"
    return f"LinkedIn respondió {r.status_code} al {que}: {r.text[:300]}"


def yo():
    """(urn de la persona, nombre). Usa OpenID: requiere los permisos openid y profile en el token."""
    r = requests.get(LI + "/v2/userinfo", headers={"Authorization": "Bearer " + os.environ["LI_TOKEN"]}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(li_error(r, "leer tu cuenta"))
    j = r.json()
    if not j.get("sub"):
        raise RuntimeError("LinkedIn no devolvió el ID de la cuenta; el token necesita los permisos openid y profile")
    return "urn:li:person:" + j["sub"], j.get("name") or "(sin nombre)"


def dias_restantes():
    """Días que le quedan al token, si hay LI_CLIENT_ID y LI_CLIENT_SECRET. None si no se puede saber."""
    cid, sec = os.environ.get("LI_CLIENT_ID", "").strip(), os.environ.get("LI_CLIENT_SECRET", "").strip()
    if not (cid and sec):
        return None
    r = requests.post("https://www.linkedin.com/oauth/v2/introspectToken",
                      data={"client_id": cid, "client_secret": sec, "token": os.environ["LI_TOKEN"]}, timeout=30)
    if r.status_code >= 400:
        return None
    j = r.json()
    if not j.get("active"):
        return 0
    exp = j.get("expires_at")
    return None if not exp else max(0, int((exp - time.time()) // 86400))


def revisar_caducidad():
    d = dias_restantes()
    if d is None:
        return None
    if d <= AVISO_DIAS:
        aviso(f"Al token de LinkedIn le quedan {d} días. Renuévalo con la guía (paso 4).")
    else:
        log(f"Al token de LinkedIn le quedan {d} días.")
    return d


def subir_imagen(autor, nombre, url):
    r = requests.get(url, timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(f"no pude descargar la imagen «{nombre}» de Notion: {r.status_code}")
    ct = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
    datos = r.content
    if ct not in TIPOS_IMAGEN:
        firma = datos[:8]
        ct = ("image/png" if firma.startswith(b"\x89PNG") else "image/jpeg" if firma.startswith(b"\xff\xd8")
              else "image/gif" if firma.startswith(b"GIF8") else ct)
    if ct not in TIPOS_IMAGEN:
        raise Alto(f"la imagen «{nombre}» no es JPG, PNG ni GIF")
    if len(datos) > MAX_IMAGEN:
        raise Alto(f"la imagen «{nombre}» pesa {len(datos) // 1024 // 1024} MB; súbela de menos de 8 MB")
    ini = li("POST", "/rest/images?action=initializeUpload", json={"initializeUploadRequest": {"owner": autor}})
    if ini.status_code >= 400:
        raise RuntimeError(li_error(ini, "preparar la imagen"))
    v = ini.json()["value"]
    put = requests.put(v["uploadUrl"], data=datos, timeout=180,
                       headers={"Authorization": "Bearer " + os.environ["LI_TOKEN"], "Content-Type": "application/octet-stream"})
    if put.status_code >= 400:
        raise RuntimeError(li_error(put, "subir la imagen"))
    urn = v["image"]
    for _ in range(20):                       # espera a que LinkedIn la procese
        st = li("GET", "/rest/images/" + requests.utils.quote(urn, safe=""))
        if st.status_code < 400 and st.json().get("status") == "AVAILABLE":
            break
        if st.status_code < 400 and st.json().get("status") == "PROCESSING_FAILED":
            raise Alto(f"LinkedIn no pudo procesar la imagen «{nombre}»")
        time.sleep(3)
    return urn


def publicar_post(autor, texto, imagen_urn=None, alt=""):
    cuerpo = {
        "author": autor,
        "commentary": a_little_text(texto),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if imagen_urn:
        media = {"id": imagen_urn}
        if alt:
            media["altText"] = alt[:4086]
        cuerpo["content"] = {"media": media}
    r = li("POST", "/rest/posts", json=cuerpo)
    if r.status_code >= 400:
        raise RuntimeError(li_error(r, "publicar"))
    urn = r.headers.get("x-restli-id") or r.headers.get("x-linkedin-id") or ""
    return urn, (f"https://www.linkedin.com/feed/update/{urn}/" if urn else "")


# ------------------------------------------------------------------ flujo
def una_fila(p, seco):
    nombre = titulo(p)
    if tipo(p) != TIPO_POST:
        raise Alto(f"la fila es de Tipo «{tipo(p) or 'vacío'}»; solo se publican las de Tipo «{TIPO_POST}»")
    texto = texto_de(p)
    img = imagen_de(p)
    alt = texto_prop(p, "Texto alternativo").strip()
    log(f"«{nombre}»: {len(texto)} caracteres" + (f", con imagen «{img[0]}»." if img else ", sin imagen."))
    if seco:
        log("--seco: no publico ni escribo en Notion.\n----- texto -----\n" + texto
            + "\n----- como lo recibe LinkedIn -----\n" + a_little_text(texto))
        return 0

    p = n_req("GET", f"/pages/{p['id']}")                    # ¿sigue aprobada y sin publicar?
    if estado(p) != ESTADO_LISTO:
        log(f"«{nombre}» ya no está en «{ESTADO_LISTO}» ({estado(p)}). No la publico.")
        return 0
    if enlace(p):
        actualizar(p, ESTADO_PUBLICADO, f"Publicador {ahora():%Y-%m-%d %H:%M}: ya tenía enlace; no la volví a subir.")
        return 0

    autor, persona = yo()
    log(f"Cuenta: {persona}.")
    actualizar(p, None, f"Publicador {ahora():%Y-%m-%d %H:%M}: {MARCA_SUBIENDO}.")   # si esto falla, no se publica nada
    p = n_req("GET", f"/pages/{p['id']}")
    urn_img = subir_imagen(autor, *img) if img else None
    urn, link = publicar_post(autor, texto, urn_img, alt)
    log(f"Publicado: {link or urn}")
    try:
        actualizar(p, ESTADO_PUBLICADO, f"Publicador {ahora():%Y-%m-%d %H:%M}: publicado en LinkedIn ({link or urn}).",
                   {"Enlace": {"url": link or None}}, intentos=4)
    except RuntimeError as e:
        print(f"::error::Se publicó en LinkedIn ({link or urn}) pero no pude marcarlo en Notion: {e}. "
              "Pon el enlace y el estado Publicado a mano.", flush=True)
        return 1
    return 0


def a_medias():
    """Filas que se quedaron con la marca «subiendo» y sin enlace: una corrida se cayó a la mitad."""
    res = n_req("POST", f"/data_sources/{DATA_SOURCE}/query", json={"filter": {"and": [
        {"property": "Estado", "status": {"equals": ESTADO_LISTO}},
        {"property": "Enlace", "url": {"is_empty": True}},
        {"property": "Notas", "rich_text": {"contains": MARCA_SUBIENDO}}]}, "page_size": 20})
    for p in res.get("results", []):
        if MARCA_SUBIENDO in ultima_nota(p):
            actualizar(p, ESTADO_ERROR, f"Publicador {ahora():%Y-%m-%d %H:%M}: una corrida anterior se cortó mientras subía "
                                        "este post. Revisa tu perfil: si ya salió, pega el enlace y pásala a Publicado; "
                                        f"si no, regrésala a «{ESTADO_LISTO}».")
            log(f"«{titulo(p)}» quedó a medias en una corrida anterior; la pasé a Error para que la revises.")


def verificar():
    ok = True
    try:
        _, persona = yo()
        log(f"✓ LinkedIn: el token es de {persona}.")
    except RuntimeError as e:
        ok = False
        log(f"✗ LinkedIn: {e}")
    d = revisar_caducidad()
    if d is None:
        log("· Caducidad: sin LI_CLIENT_ID y LI_CLIENT_SECRET no puedo saber cuántos días le quedan (dura 60).")
    try:
        r = n_req("POST", f"/data_sources/{DATA_SOURCE}/query",
                  json={"filter": {"property": "Estado", "status": {"equals": ESTADO_LISTO}}, "page_size": 100})
        log(f"✓ Notion: lee «Posts de LinkedIn»; {len(r.get('results', []))} filas en «{ESTADO_LISTO}».")
    except Exception as e:  # noqa: BLE001
        ok = False
        log(f"✗ Notion: no pude leer «Posts de LinkedIn» ({e}). Conecta la integración a la página «LinkedIn · Andrés Rendón».")
    log(f"· Versión de la API: {version_inicial()}.")
    log("Todo listo." if ok else "Hay algo por arreglar (ver ✗ arriba).")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--pagina")
    ap.add_argument("--hay", action="store_true")
    ap.add_argument("--verificar", action="store_true")
    a = ap.parse_args()
    if not os.environ.get("NOTION_TOKEN"):
        raise SystemExit("Falta el secreto NOTION_TOKEN. No hago nada.")
    t = ahora()
    if a.hay:
        hay = any((cuando_toca(p) or t) <= t for p in filas_aprobadas())
        log("Hay un post de LinkedIn para publicar." if hay else "No hay posts de LinkedIn que ya toque publicar.")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
                fh.write(f"hay={'si' if hay else 'no'}\n")
        return 0
    if not os.environ.get("LI_TOKEN", "").strip() and not a.seco:
        raise SystemExit("Falta el secreto LI_TOKEN (token de la app de LinkedIn). No hago nada.")
    if a.verificar:
        return verificar()

    if a.pagina:
        pid = re.sub(r"[^0-9a-f]", "", a.pagina.split("?")[0].lower())[-32:]
        pg = n_req("GET", f"/pages/{pid}")
        if not a.seco and estado(pg) != ESTADO_LISTO:
            log(f"La fila está en «{estado(pg)}». Solo se publican filas en «{ESTADO_LISTO}».")
            return 1
        listas = [pg]
    else:
        if not a.seco:
            a_medias()
        listas = [p for p in filas_aprobadas() if (cuando_toca(p) or t) <= t
                  and MARCA_SUBIENDO not in ultima_nota(p)]
    if not listas:
        log("No hay posts de LinkedIn que ya toque publicar.")
        return 0
    if not a.seco:
        revisar_caducidad()
    p = listas[0]
    try:
        return una_fila(p, a.seco)
    except (Alto, RuntimeError) as e:
        log(f"No se publica «{titulo(p)}»: {e}")
        if not a.seco:
            actualizar(p, ESTADO_ERROR, f"Publicador {ahora():%Y-%m-%d %H:%M}: no se publicó porque {e}. "
                                        f"Corrige y regrésala a «{ESTADO_LISTO}».")
        return 1


if __name__ == "__main__":
    sys.exit(main())
