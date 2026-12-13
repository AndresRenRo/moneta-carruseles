#!/usr/bin/env python3
"""Moneta · plantilla de carruseles.

Uso:
  python3 moneta.py revisar FICHA.json [FICHA2.json ...]     chequeo automático (sin IA)
  python3 moneta.py disenar FICHA.json [FICHA2.json ...]     PNG 1080 x 1350 + PDF de revisión

La salida va a salidas/AAAA-MM-DD/<id>/ (la fecha sale de la ficha).
El formato de la ficha está en FICHA.md.
"""
import html as H
import json
import pathlib
import re
import subprocess
import sys

RAIZ = pathlib.Path(__file__).resolve().parent
DIB = RAIZ / "assets" / "dibujos"
FUENTES = RAIZ / "assets" / "fuentes" / "fuentes.css"
SALIDAS = RAIZ / "salidas"

ROSA, PAPEL, NOCHE, TINTA, PICO, ROSA_T, GRIS = "#FF5FA8", "#F2ECDF", "#20243A", "#1C1A17", "#F5A623", "#B0175F", "#5A554D"
VERDE = "#0E2A22"  # fondo de las portadas con ilustración en colores originales
USUARIO = "@moneta.negocios"
W, HT = 1080, 1350

SECCIONES = {
    "Noticias":          dict(base=ROSA,  alt=PAPEL, traje="cara_leyendo"),
    "¿De qué vive?":     dict(base=PAPEL, alt=ROSA,  traje="cara_detective"),
    "Big players":       dict(base=NOCHE, alt=PAPEL, traje="cara_vigia"),
    "Para tu negocio":   dict(base=ROSA,  alt=PAPEL, traje="cara_lab"),
    "¿Cómo le hiciste?": dict(base=TINTA, alt=PAPEL, traje="cara_graznando"),
}
TIPOS = {"portada", "cifra", "cuenta", "texto", "leccion", "grafica", "cierre"}
DISCLAIMER = "Nada de lo que publica Moneta es recomendación de inversión."

# ------------------------------------------------------------------ chequeo automático
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
NO_ES = re.compile(r"\bno es\b[^.!?;]{1,80}?,\s*es\b", re.I)
GROSERIAS = re.compile(r"\b(verga|pinche|chingad\w*|chingon\w*|cabr[oó]n\w*|pendej\w*|mierda|puta\w*|culer\w*|joder)\b", re.I)
MILES_PUNTO = re.compile(r"\b\d{1,3}(\.\d{3})+\b")
DECIMAL_COMA = re.compile(r"\b\d+,\d{1,2}\b(?!\d)")


def textos(f):
    for i, s in enumerate(f.get("slides", []), 1):
        for k, v in s.items():
            if isinstance(v, str):
                yield f"slide {i} · {k}", v
            elif isinstance(v, list):
                for fila in v:
                    for x in (fila if isinstance(fila, list) else [fila]):
                        yield f"slide {i} · {k}", str(x)
    yield "caption", f.get("caption", "")


def revisar(f):
    err, avi = [], []
    for k in ("id", "fecha", "seccion", "slides", "caption", "fuentes"):
        if k not in f:
            err.append(f"falta el campo «{k}»")
    if err:
        return err, avi
    if not re.fullmatch(r"[a-z0-9-]{3,60}", f["id"]):
        err.append("«id» debe ser minúsculas, números y guiones")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", f["fecha"]):
        err.append("«fecha» debe ser AAAA-MM-DD")
    if f["seccion"] not in SECCIONES:
        err.append(f"sección desconocida: {f['seccion']}")
    sl = f["slides"]
    if not 8 <= len(sl) <= 15:
        err.append(f"deben ser de 8 a 15 slides y hay {len(sl)}")
    for i, s in enumerate(sl, 1):
        t = s.get("tipo")
        if t not in TIPOS:
            err.append(f"slide {i}: tipo desconocido «{t}»")
        if t == "cifra" and not s.get("cifra"):
            err.append(f"slide {i}: el tipo cifra necesita «cifra»")
        if t == "cuenta" and not s.get("filas"):
            err.append(f"slide {i}: el tipo cuenta necesita «filas»")
        if t == "grafica":
            if s.get("grafica") not in ("linea", "barras", "puntos"):
                err.append(f"slide {i}: «grafica» debe ser linea, barras o puntos")
            if not s.get("serie") or any(len(x) < 2 or not isinstance(x[1], (int, float)) for x in s.get("serie", [])):
                err.append(f"slide {i}: «serie» debe ser [[etiqueta, número, texto opcional], ...]")
        if not s.get("titulo") and t != "cifra":
            err.append(f"slide {i}: falta «titulo»")
    if sl and sl[0].get("tipo") != "portada":
        err.append("el slide 1 debe ser portada")
    if sl and sl[-1].get("tipo") != "cierre":
        err.append("el último slide debe ser cierre")
    if not any(s.get("tipo") == "cuenta" for s in sl) and f["seccion"] != "Noticias":
        avi.append("no hay slide de «Saca la cuenta»")
    if not f["fuentes"]:
        err.append("no hay fuentes")
    for donde, t in textos(f):
        if EMOJI.search(t):
            err.append(f"{donde}: tiene emoji")
        if NO_ES.search(t):
            err.append(f"{donde}: contraste «No es X, es Y»: «{NO_ES.search(t).group(0)}»")
        if GROSERIAS.search(t):
            err.append(f"{donde}: grosería «{GROSERIAS.search(t).group(0)}»")
        if MILES_PUNTO.search(t):
            avi.append(f"{donde}: «{MILES_PUNTO.search(t).group(0)}» parece miles con punto; en México van con coma")
        if DECIMAL_COMA.search(t):
            avi.append(f"{donde}: «{DECIMAL_COMA.search(t).group(0)}» parece decimal con coma; en México va con punto")
        if re.search(r"\bactualmente\b", t, re.I):
            avi.append(f"{donde}: «actualmente»; usa una fecha")
    if f["seccion"] == "Big players" and DISCLAIMER not in f["caption"]:
        avi.append("Big players: el caption debería cerrar con el aviso de que no es recomendación de inversión")
    p = sl[0] if sl else {}
    if len(p.get("titulo", "")) > 70:
        avi.append("el título de la portada pasa de 70 caracteres")
    return err, avi


# ------------------------------------------------------------------ diseño
def frag(nombre):
    return (DIB / f"{nombre}.svgfrag").read_text(encoding="utf-8")


def cara(nombre, size, left, top):
    h = round(size * 168 / 160)
    return (f'<svg aria-hidden="true" viewBox="168 10 160 168" style="position:absolute;left:{left}px;top:{top}px;width:{size}px;height:{h}px;'
            f'color:{TINTA};--cuerpo:{PAPEL};--mezcla:normal;--trazo:4.4;--fino:3;--visera:#2F8A5B">{frag(nombre)}</svg>')


def zorro(width, left, top):
    x, y, w, h = 30, 20, 241, 323
    return (f'<svg aria-hidden="true" viewBox="{x} {y} {w} {h}" style="position:absolute;left:{left}px;top:{top}px;width:{width}px;height:{round(width * h / w)}px;'
            f'color:{TINTA};--cuerpo:{PAPEL};--mezcla:normal;--trazo:4.4;--fino:3">{frag("zorro")}</svg>')


def tx(s):
    s = H.escape(s or "")
    s = re.sub(r"(\d) (%|USD|MXN)", r"\1&nbsp;\2", s)
    s = re.sub(r"\[\[(.+?)\]\]", r'<span class="hl">\1</span>', s)
    return s


def cifra_px(c):
    n = len(re.sub(r"&nbsp;", " ", c))
    return 400 if n <= 3 else 300 if n <= 5 else 240 if n <= 7 else 190


CSS = f"""
html,body{{margin:0;padding:0}}
.sl{{position:relative;width:{W}px;height:{HT}px;overflow:hidden;font-family:'DM Sans',sans-serif;box-sizing:border-box}}
.sl *{{box-sizing:border-box}} .sl p{{margin:0}}
.k{{font-family:'DM Mono',monospace;font-weight:500;font-size:28px;letter-spacing:.16em;text-transform:uppercase;line-height:1.3}}
.pie{{position:absolute;left:80px;right:80px;bottom:62px;display:flex;justify-content:space-between;font-family:'DM Mono',monospace;font-weight:500;font-size:24px;letter-spacing:.14em;text-transform:uppercase}}
.col{{position:absolute;left:80px;width:920px;display:flex;flex-direction:column;--k:1}}
.t{{font-family:'Fraunces',serif;font-weight:900;line-height:1.03;letter-spacing:-.005em;text-wrap:balance}}
.b{{line-height:1.34}}
.big{{font-family:'DM Mono',monospace;font-weight:500;line-height:.92;letter-spacing:-.045em;white-space:nowrap}}
.mano{{font-family:'Reenie Beanie',cursive;line-height:1;position:absolute}}
.row{{display:flex;justify-content:space-between;align-items:baseline;gap:30px;border-bottom:3px solid currentColor;padding:20px 0 16px;font-family:'DM Mono',monospace;font-weight:500}}
.row:last-child{{border-bottom:none}}
.btn{{display:inline-block;background:{ROSA};color:{TINTA};font-weight:700;line-height:1;padding:26px 38px 28px}}
.cap{{position:absolute;inset:0;width:100%;height:100%}}
.hl{{background:linear-gradient(transparent 72%, var(--hl) 72%, var(--hl) 100%);padding:0 .06em;-webkit-box-decoration-break:clone;box-decoration-break:clone}}
"""

AJUSTE = """<script>
(async () => {
  await document.fonts.ready;
  const warn = [];
  for (const big of document.querySelectorAll('.big')) {
    let px = parseFloat(getComputedStyle(big).fontSize);
    while (big.scrollWidth > 920 && px > 60) { px -= 4; big.style.fontSize = px + 'px'; }
  }
  for (const col of document.querySelectorAll('.col')) {
    let k = 1;
    while (col.scrollHeight > col.clientHeight + 1 && k > 0.62) { k -= 0.03; col.style.setProperty('--k', k.toFixed(2)); }
    if (col.scrollHeight > col.clientHeight + 1) warn.push('el texto no cabe ni reducido');
    else if (k < 0.97) warn.push('texto reducido al ' + Math.round(k * 100) + ' %');
  }
  window.__warn = warn; window.__listo = true;
})();
</script>"""


def px(base):
    return f"calc({base}px * var(--k))"


def slide_html(f, i):
    sec = SECCIONES[f["seccion"]]
    s = f["slides"][i]
    t = s["tipo"]
    n = len(f["slides"])
    if t == "portada":
        bg = sec["base"]
    elif t == "cierre":
        bg = TINTA
    else:
        bg = sec["alt"] if i % 2 == 1 else sec["base"]
    oscuro = bg in (NOCHE, TINTA)
    fg = PAPEL if oscuro else TINTA
    acento = ROSA if oscuro else (ROSA_T if bg == PAPEL else TINTA)
    hl = ROSA if bg == PAPEL else (PAPEL if bg == ROSA else ROSA)
    gris = "#C9C3BA" if oscuro else GRIS
    etiqueta = s.get("etiqueta") or (f["seccion"] if t == "portada" else "")
    k = f'<p class="k" style="color:{acento};margin-bottom:{px(40)}">{tx(etiqueta)}</p>' if etiqueta and t != "cierre" else ""
    extra = ""
    if t == "portada" and s.get("foto"):
        return portada_foto(f, s, n, etiqueta)
    if t == "portada":
        col = (k + f'<p class="t" style="font-size:{px(118)}">{tx(s["titulo"])}</p>'
               + (f'<p class="b" style="font-size:{px(44)};margin-top:{px(36)}">{tx(s.get("pista"))}</p>' if s.get("pista") else ""))
        top, bottom = 86, 700
        if f.get("personaje") == "vulpes":
            extra = zorro(360, 650, 760)
        else:
            extra = cara(sec["traje"], 600, 470, 640)
        if s.get("nota"):
            extra += f'<p class="mano" style="left:92px;top:930px;width:420px;font-size:84px;color:{acento};transform:rotate(-6deg)">{tx(s["nota"])}</p>'
    elif t == "cifra":
        col = (k + f'<p class="big" style="font-size:{cifra_px(s["cifra"])}px;color:{acento}">{tx(s["cifra"]).replace("&nbsp;%", "%")}</p>'
               + (f'<p class="t" style="font-size:{px(76)};margin-top:{px(50)}">{tx(s.get("titulo"))}</p>' if s.get("titulo") else "")
               + (f'<p class="b" style="font-size:{px(44)};margin-top:{px(44)}">{tx(s.get("cuerpo"))}</p>' if s.get("cuerpo") else ""))
        top, bottom = 86, 1210
    elif t == "cuenta":
        filas = "".join(f'<div class="row" style="font-size:{px(50)}"><span>{tx(a)}</span><span>{tx(b)}</span></div>' for a, b in s["filas"])
        col = (k + f'<p class="t" style="font-size:{px(70)}">{tx(s["titulo"])}</p>'
               + f'<div style="margin-top:{px(50)}">{filas}</div>'
               + (f'<p class="mano" style="position:static;font-size:{px(76)};color:{acento};margin-top:{px(40)};transform:rotate(-3deg)">{tx(s["nota"])}</p>' if s.get("nota") else "")
               + (f'<p class="b" style="font-size:{px(28)};color:{gris};margin-top:auto;padding-top:{px(30)}">{tx(s["fuente"])}</p>' if s.get("fuente") else ""))
        top, bottom = 86, 1210
    elif t in ("texto", "leccion"):
        col = (k + f'<p class="t" style="font-size:{px(96)};--hl:{hl}">{tx(s["titulo"])}</p>'
               + (f'<p class="b" style="font-size:{px(44)};margin-top:{px(56)}">{tx(s.get("cuerpo"))}</p>' if s.get("cuerpo") else ""))
        top, bottom = 86, 1210
    elif t == "grafica":
        col = (k + f'<p class="t" style="font-size:{px(70)};--hl:{hl}">{tx(s["titulo"])}</p>'
               + f'<div style="margin-top:{px(44)}">{grafica(s, bg, fg, gris)}</div>'
               + (f'<p class="b" style="font-size:{px(38)};margin-top:{px(36)}">{tx(s.get("cuerpo"))}</p>' if s.get("cuerpo") else "")
               + (f'<p class="mano" style="position:static;font-size:{px(70)};color:{acento};margin-top:{px(24)};transform:rotate(-3deg)">{tx(s["nota"])}</p>' if s.get("nota") else "")
               + (f'<p class="b" style="font-size:{px(26)};color:{gris};margin-top:auto;padding-top:{px(24)}">{tx(s["fuente"])}</p>' if s.get("fuente") else ""))
        top, bottom = 86, 1210
    else:  # cierre
        col = (f'<p class="t" style="font-size:{px(96)}">{tx(s["titulo"])}</p>'
               + (f'<p class="b" style="font-size:{px(44)};margin-top:{px(40)};width:620px">{tx(s.get("cuerpo"))}</p>' if s.get("cuerpo") else "")
               + f'<div style="margin-top:{px(60)}"><p class="btn" style="font-size:{px(40)}">Suscríbete gratis</p></div>'
               + f'<p class="k" style="font-size:24px;margin-top:22px;color:{PAPEL}">Link en el perfil</p>')
        top, bottom = 150, 1210
        extra = cara(sec["traje"], 500, 580, 790)
    if s.get("ganso") and t not in ("portada", "cierre"):
        extra += cara(s["ganso"], 300, 720, 905)
        bottom = min(bottom, 920)
    pie = f'<div class="pie" style="color:{gris}"><span>{USUARIO}</span><span>{i + 1}/{n}</span></div>'
    return (f'<div class="sl" style="background:{bg};color:{fg}">'
            f'<div class="col" style="top:{top}px;height:{bottom - top}px">{col}</div>{extra}{pie}</div>')


def grafica(s, bg, fg, gris):
    """Gráfica simple en dos estilos: linea o barras. serie = [[etiqueta, valor, texto opcional], ...]"""
    hi, lo = (TINTA, PAPEL) if bg == ROSA else (ROSA, "#D8D0C2") if bg == PAPEL else (ROSA, "#4A4F6A")
    serie = s["serie"]
    vals = [x[1] for x in serie]
    txt = [tx(x[2]) if len(x) > 2 else f"{x[1]:,}" for x in serie]
    mx = max(vals) or 1
    alto = 470
    if s["grafica"] == "puntos":
        # serie = [[etiqueta del total, total], [etiqueta de la parte, parte]]: un cuadrito por unidad
        total, parte = int(vals[0]), int(vals[1])
        cols_n = 20 if total > 100 else 10
        lado = 920 // cols_n - 8
        cuad = "".join(f'<span style="width:{lado}px;height:{lado}px;background:{hi if j < parte else lo}"></span>' for j in range(total))
        ley = (f'<p class="k" style="font-size:{px(24)};margin-top:22px;letter-spacing:.08em;display:flex;gap:34px;flex-wrap:wrap">'
               f'<span><span style="display:inline-block;width:20px;height:20px;background:{hi};margin-right:10px;vertical-align:-2px"></span>{txt[1]} {tx(serie[1][0])}</span>'
               f'<span><span style="display:inline-block;width:20px;height:20px;background:{lo};margin-right:10px;vertical-align:-2px"></span>{txt[0]} {tx(serie[0][0])}</span></p>')
        return f'<div style="display:flex;flex-wrap:wrap;gap:8px">{cuad}</div>{ley}'
    if s["grafica"] == "barras":
        resalta = s.get("resalta", len(serie) - 1)
        cols = "".join(
            f'<div style="flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%">'
            f'<p style="font-family:DM Mono;font-weight:500;font-size:{px(46)};letter-spacing:-.02em;margin-bottom:14px">{t_}</p>'
            f'<div style="width:72%;height:{max(v / mx * (alto - 90), 6):.0f}px;background:{hi if j == resalta else lo}"></div></div>'
            for j, (v, t_) in enumerate(zip(vals, txt)))
        etiq = "".join(f'<p style="flex:1;text-align:center;font-size:{px(28)};line-height:1.25;padding:14px 8px 0">{tx(x[0])}</p>' for x in serie)
        return (f'<div style="display:flex;gap:24px;height:calc({alto}px * var(--k));border-bottom:3px solid {fg}">{cols}</div>'
                f'<div style="display:flex;gap:24px">{etiq}</div>'
                + (f'<p class="k" style="font-size:{px(22)};color:{gris};margin-top:14px;letter-spacing:.1em">{tx(s["unidad"])}</p>' if s.get("unidad") else ""))
    # linea
    w, h, padx, top = 920, alto, 50, 70
    n = len(serie)
    pts = [(padx + j * (w - 2 * padx) / max(n - 1, 1), h - 60 - v / mx * (h - 60 - top)) for j, v in enumerate(vals)]
    poly = " ".join(f"{x:.0f},{y:.0f}" for x, y in pts)
    area = f"{padx},{h - 60} {poly} {w - padx},{h - 60}"
    marcas = "".join(
        f'<circle cx="{x:.0f}" cy="{y:.0f}" r="13" fill="{hi}"/>'
        f'<text x="{x:.0f}" y="{y - 30:.0f}" text-anchor="middle" font-family="DM Mono" font-weight="500" font-size="38" fill="{fg}">{t_}</text>'
        f'<text x="{x:.0f}" y="{h - 14}" text-anchor="middle" font-family="DM Mono" font-size="28" fill="{gris}">{tx(str(e[0]))}</text>'
        for (x, y), t_, e in zip(pts, txt, serie))
    return (f'<svg viewBox="0 0 {w} {h}" style="width:100%;height:calc({h}px * var(--k))">'
            f'<polygon points="{area}" fill="{hi}" opacity=".16"/>'
            f'<polyline points="{poly}" fill="none" stroke="{hi}" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<line x1="{padx - 20}" y1="{h - 60}" x2="{w - padx + 20}" y2="{h - 60}" stroke="{fg}" stroke-width="3"/>{marcas}</svg>'
            + (f'<p class="k" style="font-size:{px(22)};color:{gris};margin-top:6px;letter-spacing:.1em">{tx(s["unidad"])}</p>' if s.get("unidad") else ""))


FILTROS = {
    "rosa": f'<div class="cap" style="background:{ROSA};mix-blend-mode:multiply"></div><div class="cap" style="background:{NOCHE};mix-blend-mode:lighten"></div>',
    "byn": "",
    "natural": "",
}
IMG_FILTRO = {"rosa": "grayscale(1) contrast(1.35) brightness(1.3)", "byn": "grayscale(1) contrast(1.1)", "natural": "none"}


def portada_foto(f, s, n, etiqueta):
    """Portada con foto o ilustración. Campos: foto (ruta desde la raíz del repo), filtro (rosa|byn|natural),
    credito (obligatorio; «Foto: …» si no trae dos puntos), anos, foto_pos (object-position), modo (sangre|arriba)."""
    filtro = s.get("filtro", "rosa")
    if filtro == "verde":
        filtro = "natural"
    foto = (RAIZ / s["foto"]).resolve()
    pos = s.get("foto_pos", "50% 30%")
    acento = PAPEL if filtro == "rosa" else ROSA
    cred = s.get("credito", "")
    cred = cred if ":" in cred else f"Foto: {cred}"
    img = (f'<img class="cap" src="file://{foto}" style="object-fit:cover;object-position:{pos};filter:{IMG_FILTRO[filtro]}">'
           + FILTROS[filtro])
    sec = SECCIONES[f["seccion"]]
    if s.get("modo") == "arriba":
        bg, fg = PAPEL, TINTA
        capas = f'<div style="position:absolute;left:0;top:0;width:{W}px;height:640px;overflow:hidden">{img}</div>'
        col_top, col_h, hl, tam = 690, 520, ROSA, 84
        nota_css = f"left:80px;top:530px;width:600px;color:{PAPEL};transform:rotate(-4deg)"
        k_color = PAPEL if filtro == "rosa" else ROSA
        gris = GRIS
    else:
        # natural (verde): degradado verde de las ilustraciones; rosa y byn: azul noche
        fondo, rgb = (VERDE, "14,42,34") if filtro == "natural" else (NOCHE, "32,36,58")
        bg, fg = fondo, PAPEL
        if s.get("titulo_pos") == "arriba":
            grad = (f'<div class="cap" style="background:linear-gradient(180deg,{fondo} 0%,{fondo} 40%,rgba({rgb},0) 62%,'
                    f'rgba({rgb},0) 85%,rgba({rgb},.8) 100%)"></div>')
            col_top, col_h = 170, 560
        else:
            grad = (f'<div class="cap" style="background:linear-gradient(180deg,rgba({rgb},.55) 0%,rgba({rgb},0) 18%,'
                    f'rgba({rgb},0) 42%,rgba({rgb},.92) 70%,{fondo} 100%)"></div>')
            col_top, col_h = 640, 570
        capas = img + grad
        hl, tam = ROSA, 112
        nota_css = f"right:90px;top:430px;width:320px;text-align:right;color:{acento};transform:rotate(-6deg)"
        k_color = acento
        gris = PAPEL
    arriba = (f'<p class="k" style="position:absolute;left:80px;top:86px;color:{k_color}">{tx(etiqueta)}</p>'
              + (f'<p class="k" style="position:absolute;right:80px;top:86px;color:{PAPEL};letter-spacing:.1em">{tx(s["anos"])}</p>' if s.get("anos") else "")
              + (f'<p class="k" style="position:absolute;right:80px;top:132px;font-size:17px;color:{PAPEL};opacity:.8;letter-spacing:.12em">{tx(cred)}</p>' if s.get("credito") else ""))
    nota = (f'<p class="mano" style="{nota_css};font-size:68px">{tx(s["nota"])}</p>' if s.get("nota") else "")
    col = (f'<p class="t" style="font-size:{px(tam)};--hl:{hl}">{tx(s["titulo"])}</p>'
           + (f'<p class="b" style="font-size:{px(38)};margin-top:{px(28)}">{tx(s.get("pista"))}</p>' if s.get("pista") else ""))
    pie = (f'<div class="pie" style="color:{gris};opacity:.85"><span>{USUARIO}</span><span>1/{n}</span></div>')
    return (f'<div class="sl" style="background:{bg};color:{fg}">{capas}{arriba}{nota}'
            f'<div class="col" style="top:{col_top}px;height:{col_h}px;justify-content:{"flex-start" if s.get("titulo_pos") == "arriba" else "flex-end"}">{col}</div>{pie}</div>')


def documento(cuerpo, w=W, h=HT, extra_css=""):
    fuentes = FUENTES.read_text(encoding="utf-8").replace("url(./", f"url(file://{FUENTES.parent}/")
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><style>{fuentes}{CSS}{extra_css}'
            f'html,body{{width:{w}px;height:{h}px;overflow:hidden}}</style></head><body>{cuerpo}{AJUSTE}</body></html>')


REVISION_CSS = """
@page{size:1920px 1080px;margin:0}
.pg{position:relative;width:1920px;height:1080px;overflow:hidden;page-break-after:always;background:#F2ECDF;color:#1C1A17;font-family:'DM Sans',sans-serif}
.pg p{margin:0}
"""


def disenar(fichas):
    jobs, piezas = [], []
    for fp in fichas:
        f = json.loads(pathlib.Path(fp).read_text(encoding="utf-8"))
        err, _ = revisar(f)
        if err:
            print(f"NO SE DISEÑA {fp}: " + "; ".join(err))
            continue
        out = SALIDAS / f["fecha"] / f["id"]
        (out / "html").mkdir(parents=True, exist_ok=True)
        pngs = []
        for i in range(len(f["slides"])):
            hp = out / "html" / f"{i + 1:02d}.html"
            hp.write_text(documento(slide_html(f, i)), encoding="utf-8")
            png = out / f"moneta_{f['id']}_{i + 1:02d}.png"
            jobs.append({"html": str(hp), "png": str(png), "w": W, "h": HT})
            pngs.append(png)
        (out / "caption.txt").write_text(f["caption"].strip() + "\n\nFuentes:\n" + "\n".join("- " + x for x in f["fuentes"]) + "\n", encoding="utf-8")
        piezas.append((f, out, pngs))
    if not jobs:
        return 1
    jf = SALIDAS / "_jobs.json"
    jf.write_text(json.dumps(jobs), encoding="utf-8")
    r = subprocess.run(["node", str(RAIZ / "render.js"), str(jf)], capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode:
        print(r.stderr)
        return 1
    # PDF de revisión por día: una página por pieza
    por_fecha = {}
    for f, out, pngs in piezas:
        cols, tw, th, dx, dy = (4, 320, 400, 336, 450) if len(pngs) <= 8 else (6, 210, 262, 222, 300)
        tn = "".join(f'<img src="file://{p}" style="position:absolute;left:{60 + (j % cols) * dx}px;top:{110 + (j // cols) * dy}px;width:{tw}px;height:{th}px;box-shadow:0 0 0 2px rgba(28,26,23,.15)">'
                     for j, p in enumerate(pngs))
        cap = H.escape(f["caption"]).replace("\n", "<br>")
        fu = "".join(f"<p style='margin-top:8px'>{H.escape(x)}</p>" for x in f["fuentes"])
        pg = (f'<section class="pg"><p style="position:absolute;left:60px;top:40px;font-family:DM Mono;font-weight:500;font-size:20px;letter-spacing:.14em;text-transform:uppercase">'
              f'{H.escape(f["seccion"])} · {H.escape(f["fecha"])} · {H.escape(f["id"])}</p>{tn}'
              f'<div style="position:absolute;left:1420px;top:110px;width:440px;font-size:17px;line-height:1.45"><p style="font-family:DM Mono;font-size:15px;letter-spacing:.14em;text-transform:uppercase;margin-bottom:12px">Caption</p>{cap}'
              f'<p style="font-family:DM Mono;font-size:15px;letter-spacing:.14em;text-transform:uppercase;margin:24px 0 4px">Fuentes</p><div style="font-size:14px">{fu}</div></div></section>')
        por_fecha.setdefault(f["fecha"], []).append(pg)
        (out / "html" / "revision.html").write_text(documento(pg, 1920, 1080, REVISION_CSS).replace(AJUSTE, ""), encoding="utf-8")
        subprocess.run(["node", str(RAIZ / "render.js"), "--pdf", str(out / "html" / "revision.html"), str(out / f"moneta_{f['id']}.pdf")], check=True)
    for fecha, pgs in por_fecha.items():
        hp = SALIDAS / fecha / "revision.html"
        hp.write_text(documento("".join(pgs), 1920, 1080, REVISION_CSS).replace(AJUSTE, "").replace("height:1080px;overflow:hidden}", "}"), encoding="utf-8")
        subprocess.run(["node", str(RAIZ / "render.js"), "--pdf", str(hp), str(SALIDAS / fecha / f"moneta_revision_{fecha}.pdf")], check=True)
        hp.unlink()
    return 0


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("revisar", "disenar"):
        print(__doc__)
        return 2
    if sys.argv[1] == "revisar":
        malo = 0
        for fp in sys.argv[2:]:
            f = json.loads(pathlib.Path(fp).read_text(encoding="utf-8"))
            err, avi = revisar(f)
            print(f"== {fp}: {'BIEN' if not err else 'CON ERRORES'}")
            for e in err:
                print("  ERROR  " + e)
            for a in avi:
                print("  AVISO  " + a)
            malo |= bool(err)
        return 1 if malo else 0
    return disenar(sys.argv[2:])


if __name__ == "__main__":
    sys.exit(main())
