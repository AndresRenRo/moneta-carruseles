#!/usr/bin/env python3
"""País Lector · lo que el sistema aprende de sus números (sin IA).

Cálculos puros, fáciles de probar, que usan estadisticas.py y revisar.py:
- Índice: views del post entre la mediana de views de los 10 posts anteriores de la cuenta.
- Tasa: guardados + compartidos por cada 1,000 views.
- Motor de cada pieza (columna «Motor»; si está vacía, se deduce de «Sección»).
- Insistir o soltar por Motor, calibración del Revisor (Apuesta contra Índice real),
  diseño (ilustración contra tipografía y por color), cierre de experimentos y economía por unidad.

Las decisiones se toman con el Índice a 7 días. Los números de 48 h son solo señal temprana.
"""
import datetime as dt
import statistics as st

VENTANA_INDICE = 10            # posts anteriores para la mediana del Índice
MINIMO_PREVIOS = 3             # con menos posts anteriores no hay Índice
MINIMO_DECIDIR = 3             # posts por Motor para decir insistir o soltar
INSISTIR, SOLTAR = 1.0, 0.8    # mediana del Índice a 7 días
GANA_EXPERIMENTO = 1.0

MOTORES = ["Poema para mandar", "Libro desde la vida", "Literatura en pantalla", "Historia", "Voz de Andrés", "Anticlub"]
HUMANOS = {"Voz de Andrés"}

POR_SECCION = {
    "Recomendación de poema": "Poema para mandar", "Versos": "Poema para mandar",
    "Lee esto": "Libro desde la vida", "Literatura en pantalla": "Literatura en pantalla",
    "Explainers (sin nombre)": "Historia", "Cartas y diarios": "Historia", "Biografía": "Historia",
    "Prohibido": "Historia", "Mi primera chamba": "Historia", "Perdido en la traducción": "Historia",
    "Palabras con autor": "Historia", "Primeras líneas": "Historia", "Citas": "Historia",
    "Sobrepensando": "Voz de Andrés", "Features": "Voz de Andrés", "Preferiría no responder": "Voz de Andrés",
    "Leer o no leer": "Voz de Andrés", "Lo que otros leen": "Voz de Andrés",
}


# ------------------------------------------------------------------ números de un post
def tasa_mil(views, guardados, compartidos):
    """Guardados + compartidos por cada 1,000 views (None sin views)."""
    if not views:
        return None
    return round(((guardados or 0) + (compartidos or 0)) / views * 1000, 1)


def indices(posts):
    """posts: lista de (clave, fecha, views). Devuelve {clave: Índice} comparando cada post contra
    la mediana de views de sus 10 posts anteriores (por fecha). Sin al menos 3 anteriores: None."""
    orden = sorted(posts, key=lambda p: p[1])
    res, previos = {}, []
    for clave, _, views in orden:
        base = previos[-VENTANA_INDICE:]
        med = st.median(base) if len(base) >= MINIMO_PREVIOS else None
        res[clave] = round(views / med, 2) if (med and views is not None) else None
        if views is not None:
            previos.append(views)
    return res


def motor_de(motor, seccion):
    """El Motor declarado; si no hay, el que corresponde a la Sección; si tampoco, None."""
    return motor or POR_SECCION.get(seccion or "")


def mediana(xs):
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 2) if xs else None


# ------------------------------------------------------------------ decisiones
def decidir_motores(piezas):
    """piezas: [{"motor", "indice"}] con Índice a 7 días. Devuelve [(motor, n, mediana, decisión)]."""
    por = {}
    for p in piezas:
        if p.get("motor") and p.get("indice") is not None:
            por.setdefault(p["motor"], []).append(p["indice"])
    out = []
    for m in MOTORES + sorted(set(por) - set(MOTORES)):
        xs = por.get(m, [])
        med = mediana(xs)
        if len(xs) < MINIMO_DECIDIR:
            d = "Faltan datos" if xs else "Sin posts"
        elif m in HUMANOS:
            d = "Humano: lo decide Andrés"
        elif med >= INSISTIR:
            d = "Insistir"
        elif med < SOLTAR:
            d = "Soltar"
        else:
            d = "Mantener"
        out.append((m, len(xs), med, d))
    return out


def calibracion(pares):
    """pares: [(apuesta, indice_real)]. Error promedio absoluto y sesgo (positivo = sobreestima)."""
    pares = [(a, r) for a, r in pares if a is not None and r is not None]
    if not pares:
        return None
    err = sum(abs(a - r) for a, r in pares) / len(pares)
    sesgo = sum(a - r for a, r in pares) / len(pares)
    return {"n": len(pares), "error": round(err, 2), "sesgo": round(sesgo, 2),
            "lectura": "sobreestima" if sesgo > 0.1 else "subestima" if sesgo < -0.1 else "calibrado"}


def por_grupo(piezas, clave):
    """Mediana del Índice a 7 días por valor de una columna (Diseño, Color...)."""
    por = {}
    for p in piezas:
        v = p.get(clave)
        if v and p.get("indice") is not None:
            por.setdefault(v, []).append(p["indice"])
    return sorted(((k, len(v), mediana(v)) for k, v in por.items()), key=lambda x: -(x[2] or 0))


def cerrar_experimento(indices_7d, minimo=3):
    """Índices a 7 días de las piezas del experimento. Devuelve (estado, texto) o None si faltan posts."""
    xs = [x for x in indices_7d if x is not None]
    minimo = int(minimo or 3)
    if len(xs) < minimo:
        return None
    med = mediana(xs)
    estado = "Ganó" if med >= GANA_EXPERIMENTO else "Perdió"
    return estado, f"{len(xs)} posts, mediana del Índice a 7 días {med} (gana con {GANA_EXPERIMENTO} o más)."


def economia(corridas, piezas, desde):
    """corridas: [{"inicio", "fin", "piezas"}] de la Bitácora; piezas: filas de la Hoja con
    {"publicado", "decision", "cambios", "creado"}. Todo desde la fecha «desde»."""
    minutos = 0.0
    for c in corridas:
        if c.get("inicio") and c.get("fin") and c["inicio"] >= desde:
            minutos += max((c["fin"] - c["inicio"]).total_seconds() / 60, 0)
    publicadas = [p for p in piezas if p.get("publicado") and p["publicado"] >= desde]
    decididas = [p for p in piezas if p.get("decision") in ("Aprobada", "Rechazada") and p.get("creado") and p["creado"] >= desde]
    aprobadas = [p for p in decididas if p["decision"] == "Aprobada"]
    cambios = [p for p in publicadas if p.get("cambios")]
    return {
        "minutos": round(minutos),
        "publicadas": len(publicadas),
        "minutos_por_pieza": round(minutos / len(publicadas), 1) if publicadas else None,
        "aprobacion": round(len(aprobadas) / len(decididas), 2) if decididas else None,
        "propuestas": len(decididas),
        "retrabajo": round(len(cambios) / len(publicadas), 2) if publicadas else None,
    }


def ganadores_por_motor(candidatas, hoy, top=3, dias=120):
    """candidatas: [{"clave", "motor", "indice", "fecha"}]. Top 3 por Motor con Índice de 1.0 o más,
    dando prioridad a los últimos «dias» días; si un Motor no junta 3 recientes, se completa con los mejores anteriores.
    Devuelve el conjunto de claves que deben quedar activas."""
    activas = set()
    limite = hoy - dt.timedelta(days=dias)
    por = {}
    for c in candidatas:
        if c.get("motor") and (c.get("indice") or 0) >= 1.0:
            por.setdefault(c["motor"], []).append(c)
    for m, cs in por.items():
        recientes = sorted([c for c in cs if c.get("fecha") and c["fecha"] >= limite], key=lambda c: -c["indice"])
        viejas = sorted([c for c in cs if not (c.get("fecha") and c["fecha"] >= limite)], key=lambda c: -c["indice"])
        for c in (recientes + viejas)[:top]:
            activas.add(c["clave"])
    return activas
