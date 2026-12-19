"""Pruebas sin red de País Lector: aprendizaje, reglas y estadísticas simuladas.
Correr: python3 -m unittest discover -s pruebas -v"""
import datetime as dt
import io
import json
import os
import pathlib
import sys
import unittest
from contextlib import redirect_stdout

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "publicar"))
os.environ.setdefault("NOTION_TOKEN", "x")
os.environ.setdefault("PL_IG_TOKEN", "x")
os.environ.setdefault("PL_IG_USER_ID", "17841")

import aprendizaje as ap  # noqa: E402
import revisar  # noqa: E402

TZ = dt.timezone(dt.timedelta(hours=-6))


class Aprendizaje(unittest.TestCase):
    def test_indice(self):
        d0 = dt.datetime(2026, 1, 1, tzinfo=TZ)
        posts = [(i, d0 + dt.timedelta(days=i), v) for i, v in enumerate([10, 20, 30, 40, 60])]
        idx = ap.indices(posts)
        self.assertIsNone(idx[0]); self.assertIsNone(idx[2])          # menos de 3 anteriores
        self.assertEqual(idx[3], 2.0)                                  # 40 / mediana(10,20,30)
        self.assertEqual(idx[4], 2.4)                                  # 60 / mediana(10,20,30,40)=25

    def test_indice_ventana_de_10(self):
        d0 = dt.datetime(2026, 1, 1, tzinfo=TZ)
        vistas = [1000] * 5 + [100] * 10 + [100]
        idx = ap.indices([(i, d0 + dt.timedelta(days=i), v) for i, v in enumerate(vistas)])
        self.assertEqual(idx[15], 1.0)                                 # solo cuentan los 10 anteriores

    def test_indice_por_formato(self):
        # Caso real (Reporte 2026): «Corazón de perro», 24,416 views el 17 dic. Contra los 10 posts anteriores
        # mezclando reels salía 2.87 (ganador); contra los 10 carruseles anteriores es 0.30.
        d0 = dt.datetime(2026, 7, 1, tzinfo=TZ)
        carr = [194782, 13637, 69127, 297042, 91674, 122662, 32678, 131901, 35601, 7231]
        reels = [6420, 5024, 2621, 9788, 230]
        posts = [(f"c{i}", d0 + dt.timedelta(days=i), v, "carrusel") for i, v in enumerate(carr)]
        posts += [(f"r{i}", d0 + dt.timedelta(days=20 + i), v, "reel") for i, v in enumerate(reels)]
        posts.append(("perro", d0 + dt.timedelta(days=40), 24416, "carrusel"))
        self.assertEqual(ap.indices(posts)["perro"], 0.3)
        mezclado = [(c, f, v) for c, f, v, _ in sorted(posts, key=lambda p: p[1])]
        self.assertGreater(ap.indices(mezclado)["perro"], 1.0)          # el error que se corrige

    def test_indice_base_a_7_dias(self):
        d0 = dt.datetime(2026, 1, 1, tzinfo=TZ)
        # los anteriores hoy tienen 5,000 views de toda la vida, pero a los 7 días tenían 1,000
        posts = [(i, d0 + dt.timedelta(days=i), 5000, "carrusel", 1000) for i in range(5)]
        posts.append(("nuevo", d0 + dt.timedelta(days=9), 1500, "carrusel", None))
        self.assertEqual(ap.indices(posts)["nuevo"], 1.5)

    def test_tasa(self):
        self.assertEqual(ap.tasa_mil(1000, 20, 5), 25.0)
        self.assertIsNone(ap.tasa_mil(0, 1, 1))

    def test_motor(self):
        self.assertEqual(ap.motor_de(None, "Versos"), "Poema para mandar")
        self.assertEqual(ap.motor_de("Historia", "Versos"), "Historia")
        self.assertIsNone(ap.motor_de(None, None))

    def test_decidir(self):
        piezas = [{"motor": "Poema para mandar", "indice": x} for x in (1.2, 1.5, 0.9)] + \
                 [{"motor": "Historia", "indice": x} for x in (0.2, 0.5, 0.7)] + \
                 [{"motor": "Voz de Andrés", "indice": x} for x in (0.2, 0.3, 0.9)] + \
                 [{"motor": "Anticlub", "indice": 2.0}]
        d = {m: dec for m, n, med, dec in ap.decidir_motores(piezas)}
        self.assertEqual(d["Poema para mandar"], "Insistir")
        self.assertEqual(d["Historia"], "Soltar")
        self.assertEqual(d["Voz de Andrés"], "Humano: lo decide Andrés")
        self.assertEqual(d["Anticlub"], "Faltan datos")
        self.assertEqual(d["Literatura en pantalla"], "Sin posts")

    def test_calibracion(self):
        c = ap.calibracion([(2.0, 1.0), (1.0, 1.0), (None, 3)])
        self.assertEqual(c["n"], 2); self.assertEqual(c["error"], 0.5); self.assertEqual(c["lectura"], "sobreestima")
        self.assertIsNone(ap.calibracion([]))

    def test_experimento(self):
        self.assertIsNone(ap.cerrar_experimento([1.2, 2.0], 3))
        self.assertEqual(ap.cerrar_experimento([1.2, 0.5, 1.1], 3)[0], "Ganó")
        self.assertEqual(ap.cerrar_experimento([0.2, 0.5, 1.1], 3)[0], "Perdió")

    def test_ganadores(self):
        hoy = dt.datetime(2026, 12, 20, tzinfo=TZ)
        reciente, vieja = hoy - dt.timedelta(days=10), hoy - dt.timedelta(days=300)
        c = [{"clave": "viejo", "motor": "Historia", "indice": 30, "fecha": vieja}] + \
            [{"clave": f"r{i}", "motor": "Historia", "indice": 1 + i / 10, "fecha": reciente} for i in range(3)] + \
            [{"clave": "malo", "motor": "Anticlub", "indice": 0.5, "fecha": reciente},
             {"clave": "solo", "motor": "Anticlub", "indice": 1.5, "fecha": vieja}]
        act = ap.ganadores_por_motor(c, hoy)
        self.assertEqual(act, {"viejo", "r2", "r1", "solo"})   # manda el Índice, no la fecha; <1.0 nunca

    def test_economia(self):
        desde = dt.datetime(2026, 12, 14, tzinfo=TZ)
        t = lambda h: desde + dt.timedelta(hours=h)  # noqa: E731
        e = ap.economia([{"inicio": t(1), "fin": t(1.5)}, {"inicio": t(2), "fin": t(3)}],
                        [{"publicado": t(5), "decision": "Aprobada", "cambios": True, "creado": t(0)},
                         {"publicado": t(6), "decision": "Aprobada", "cambios": False, "creado": t(0)},
                         {"publicado": None, "decision": "Rechazada", "cambios": False, "creado": t(0)}], desde)
        self.assertEqual(e["minutos"], 90); self.assertEqual(e["minutos_por_pieza"], 45.0)
        self.assertEqual(e["aprobacion"], 0.67); self.assertEqual(e["retrabajo"], 0.5)
        e2 = ap.economia([{"inicio": t(1), "fin": t(1.5), "agente": "Ideas"}, {"inicio": t(2), "fin": t(3), "agente": "Estadísticas"}], [], desde)
        self.assertEqual(e2["minutos"], 30)                            # el script no cuenta como agente


class Reglas(unittest.TestCase):
    def test_ejemplos(self):
        filas = json.loads((RAIZ / "pruebas" / "filas_ejemplo.json").read_text(encoding="utf-8"))
        res = {f["Título"]: revisar.revisar(f) for f in filas}
        self.assertIn("el cierre no tiene «Mándaselo a…»", res["Serendipia nació en una carta"][0])
        fal = res["Faulkner, jefe de correos"][0]
        self.assertTrue(any("nombre del autor" in x for x in fal)); self.assertIn("tiene hashtags", fal)
        self.assertEqual(res["Hay que estar siempre borracho"][0], [])                 # el poema no cuenta palabras
        self.assertEqual(res["Para el que no se iba"][0], [])
        self.assertTrue(res["Para el que no se iba"][1])                              # aviso del texto de Andrés

    def test_fecha_y_raya(self):
        f = {"Título": "En 1915 pasó algo", "Autoría": "Humana", "Texto": "En 1915 pasó algo\n---\nTexto — con raya", "Caption": "", "Notas": "Fuentes: http://a"}
        fal = revisar.revisar(f)[0]
        self.assertIn("la portada empieza con una fecha", fal); self.assertIn("tiene rayas largas (—)", fal)


# ------------------------------------------------------------------ estadísticas con Instagram y Notion de mentira
    def test_notas_no_se_contaminan(self):
        f = {"Título": "Para el que no se iba", "Autoría": "Automática", "Texto": "Para el que no se iba\n---\nMándaselo a alguien",
             "Caption": "", "Notas": "Reglas: Falla (2026-12-14): Notas no tiene «Fuentes:» con enlaces. http://viejo"}
        self.assertIn("Notas no tiene «Fuentes:» con enlaces", revisar.revisar(f)[0])

    def test_laminas_y_comenta(self):
        f = {"Título": "Hay que estar siempre borracho", "Autoría": "Automática", "Sección": "Lee esto",
             "Texto": "Hay que estar siempre borracho\n---\nUno\n---\nComenta «GUAU» y te lo mando. Mándaselo a alguien",
             "Caption": "Comenta cuál te gustó", "Notas": "Fuentes: http://a"}
        fal, av = revisar.revisar(f)
        self.assertIn("tiene 3 láminas (Lee esto: de 12 a 16)", fal)
        g = dict(f, Sección="Prohibido")
        self.assertTrue(any("no tiene molde" in x for x in revisar.revisar(g)[0]))
        h = dict(f, Sección="Versos")
        self.assertFalse(any("láminas" in x for x in revisar.revisar(h)[0]))   # 3 láminas: entra en 3 a 6
        self.assertEqual(len([a for a in av if "comenta" in a]), 1)     # «Comenta cuál…» no es aviso


    def test_literatura_en_pantalla(self):
        poema = ("Cuando oí al sabio astrónomo · Walt Whitman\nCuando oí al sabio astrónomo,\n"
                 "cuando las pruebas, las cifras, se alinearon en columnas frente a mí,\n"
                 "cuando me mostraron las cartas y los diagramas para sumarlos, dividirlos y medirlos,\n"
                 "cuando, sentado, oí al astrónomo dar su clase entre muchos aplausos en el aula,\n"
                 "qué pronto, sin poder explicarlo, me sentí cansado y enfermo,\n"
                 "hasta que me levanté, me deslicé afuera y me fui a vagar solo\n"
                 "en el místico aire húmedo de la noche, y de vez en cuando\n"
                 "alcé la vista, en perfecto silencio, hacia las estrellas.")
        texto = "\n---\n".join(["El otro poema que debes conocer si te gustó Breaking Bad"] + ["Lámina corta."] * 9 + [poema, "País Lector"])
        f = {"Título": "El otro poema de Breaking Bad", "Autoría": "Automática", "Sección": "Literatura en pantalla",
             "Texto": texto, "Caption": "Serie: Breaking Bad.", "Notas": "Fuentes: http://a"}
        self.assertEqual(revisar.revisar(f)[0], [])                    # sin «Mándaselo» y con versos largos: OK
        self.assertTrue(any("Mándaselo" in x for x in revisar.revisar(dict(f, Sección="Versos", Texto="Uno\n---\nDos\n---\nTres"))[0]))


class Simulacion(unittest.TestCase):
    def setUp(self):
        import publicar as base
        import estadisticas as es
        self.base, self.es = base, es
        es.SIN_FOLLOW_TYPE.clear()
        ahora = dt.datetime.now(TZ)
        # 15 posts, uno cada 2 días; el más reciente hace 3 días (toca 48 h) y otro hace 9 (toca 7 días)
        self.posts = [{"id": f"m{i}", "permalink": f"https://www.instagram.com/p/C{i}/", "caption": f"Post {i}",
                       "media_type": "CAROUSEL_ALBUM", "timestamp": (ahora - dt.timedelta(days=3 + 2 * i, hours=1)).strftime("%Y-%m-%dT%H:%M:%S%z")}
                      for i in range(15)]
        self.llamadas = []

        def ig(metodo, ruta, **p):
            if ruta.endswith("/media"):
                return {"data": self.posts}
            if "/insights" in ruta and p.get("breakdown") == "follow_type":
                return {"data": [{"name": "views", "total_value": {"breakdowns": [{"results": [
                    {"dimension_values": ["FOLLOWER"], "value": 300}, {"dimension_values": ["NON_FOLLOWER"], "value": 700}]}]}}]}
            if "/insights" in ruta and ruta.startswith("/m"):
                i = int(ruta.split("/")[1][1:])
                v = 2000 if i == 0 else 1000
                return {"data": [{"name": k, "values": [{"value": x}]} for k, x in
                                 {"reach": v // 2, "views": v, "saved": 30, "shares": 10, "comments": 3, "likes": 50,
                                  "total_interactions": 93, "follows": 5, "profile_visits": 9}.items()]}
            if "/insights" in ruta:
                return {"data": []}
            if ruta == "/17841":
                return {"id": "17841", "username": "unpaislector", "followers_count": 64000, "media_count": 400}
            return {}

        def fila(i, medido=None, indice=None):
            props = {"Enlace": {"url": f"https://www.instagram.com/p/C{i}/"}, "Resultados": {"rich_text": []},
                     "Título": {"title": [{"plain_text": f"Pieza {i}"}]}, "ID": {"unique_id": {"prefix": None, "number": i}},
                     "Sección": {"select": {"name": "Versos"}}, "Motor": {"select": None}, "Autoría": {"select": {"name": "Automática"}},
                     "Medido a": {"select": {"name": medido} if medido else None}, "Índice": {"number": indice},
                     "Apuesta": {"number": 1.0}, "Views": {"number": 1000}, "Tasa": {"number": 40}, "% no seguidores": {"number": 70},
                     "Seguidores ganados": {"number": 5}, "Guardados": {"number": 30}, "Compartidos": {"number": 10},
                     "Texto": {"rich_text": [{"plain_text": "Portada\n---\nInterior\n---\nMándaselo a alguien"}]},
                     "Caption": {"rich_text": []}, "Diseño": {"select": {"name": "Tipografía"}}, "Color": {"select": {"name": "Azul"}},
                     "Estado": {"status": {"name": "Publicado"}}, "Publicación": {"date": {"start": (ahora - dt.timedelta(days=9)).date().isoformat()}},
                     "Decisión de Andrés": {"select": {"name": "Aprobada"}}, "Pasó por Cambios": {"checkbox": False}}
            return {"id": f"fila{i}", "url": f"https://notion.so/fila{i}", "created_time": (ahora - dt.timedelta(days=10)).isoformat(), "properties": props}

        self.filas = [fila(0), fila(3), fila(4, "7 días", 1.4), fila(5, "7 días", 1.2), fila(6, "7 días", 1.1)]

        def n_req(metodo, ruta, **kw):
            self.llamadas.append((metodo, ruta, kw.get("json")))
            if ruta.startswith("/data_sources/") and ruta.endswith("/query"):
                if es.BIBLIOTECA in ruta or es.EXPERIMENTOS in ruta or es.BITACORA in ruta:
                    if es.EXPERIMENTOS in ruta:
                        return {"results": [{"id": "e1", "properties": {"Hipótesis": {"title": [{"plain_text": "H1"}]}, "Mínimo de posts": {"number": 3},
                                                                         "Piezas": {"relation": [{"id": "fila4"}, {"id": "fila5"}, {"id": "fila6"}]}}}], "has_more": False}
                    return {"results": [], "has_more": False}
                return {"results": self.filas, "has_more": False}
            if ruta.startswith("/blocks/") and metodo == "GET":
                return {"results": [{"id": "b1", "type": "paragraph"}], "has_more": False}
            return {"url": "https://notion.so/nueva"}

        base.ig, base.n_req = ig, n_req

    def correr(self, *args):
        sys.argv = ["estadisticas.py", *args]
        out = io.StringIO()
        with redirect_stdout(out):
            self.es.main()
        return out.getvalue()

    def test_seco_no_escribe(self):
        txt = self.correr("--seco", "--reporte")
        self.assertFalse([c for c in self.llamadas if c[0] in ("PATCH", "POST") and "/query" not in c[1] or c[0] == "DELETE"])
        self.assertIn("Índice", txt)
        self.assertIn("nueva ficha", txt)

    def test_escribe_numeros_y_aprende(self):
        self.correr("--reporte")
        patches = {c[1]: c[2] for c in self.llamadas if c[0] == "PATCH"}
        p0 = patches["/pages/fila0"]["properties"]
        self.assertEqual(p0["Medido a"]["select"]["name"], "48 h")
        self.assertEqual(p0["Views"]["number"], 2000)
        self.assertEqual(p0["Índice"]["number"], 2.0)                  # 2000 / mediana(1000 x 10)
        self.assertEqual(p0["Tasa"]["number"], 20.0)                    # (30+10)/2000*1000
        self.assertEqual(p0["% no seguidores"]["number"], 70.0)
        p3 = patches["/pages/fila3"]["properties"]
        self.assertEqual(p3["Medido a"]["select"]["name"], "7 días")
        self.assertIn("Instagram 7 días", p3["Resultados"]["rich_text"][0]["text"]["content"])
        self.assertEqual(patches["/pages/e1"]["properties"]["Estado"]["select"]["name"], "Ganó")
        posts = [c for c in self.llamadas if c[0] == "POST" and c[1] == "/pages"]
        bib = [c for c in posts if c[2]["parent"].get("data_source_id") == self.es.BIBLIOTECA]
        self.assertEqual(len(bib), 3)                                   # top 3 del Motor «Poema para mandar»
        self.assertTrue(any(c[2]["parent"].get("data_source_id") == self.es.BITACORA for c in posts))
        self.assertTrue(any(c[0] == "DELETE" for c in self.llamadas))   # reescribe la página viva

    def test_enlace_de_facebook(self):
        # La pieza salió en Instagram por fuera del publicador: «Enlace» es de Facebook y el de Instagram está en Resultados.
        f = self.filas[1]["properties"]
        f["Enlace"] = {"url": "https://www.facebook.com/166/posts/166"}
        f["Resultados"] = {"rich_text": [{"plain_text": "Instagram al 18 dic: https://www.instagram.com/p/C3/ (fuente: Reporte)"}]}
        self.correr()
        patches = {c[1]: c[2] for c in self.llamadas if c[0] == "PATCH"}
        self.assertEqual(patches["/pages/fila3"]["properties"]["Medido a"]["select"]["name"], "7 días")

    def test_sin_follow_type(self):
        viejo = self.base.ig

        def ig(metodo, ruta, **p):
            if p.get("breakdown"):
                raise RuntimeError("Instagram: (#100) breakdown no soportado")
            return viejo(metodo, ruta, **p)
        self.base.ig = ig
        txt = self.correr()
        patches = {c[1]: c[2] for c in self.llamadas if c[0] == "PATCH"}
        self.assertIsNone(patches["/pages/fila0"]["properties"]["% no seguidores"]["number"])
        self.assertIn("no da seguidores / no seguidores por post", txt)


if __name__ == "__main__":
    unittest.main()
