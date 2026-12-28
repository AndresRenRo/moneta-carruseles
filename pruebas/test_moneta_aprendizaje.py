"""Pruebas sin red de las estadísticas de Moneta, con Instagram y Notion simulados."""
import datetime as dt
import io
import os
import pathlib
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "publicar"))
os.environ.setdefault("NOTION_TOKEN", "x")
os.environ.setdefault("IG_TOKEN", "x")
import moneta_estadisticas as me  # noqa: E402

AHORA = dt.datetime.now(me.base.TZ)


def pieza(i, cod, indice=None, medido=None):
    return {"id": f"p{i}", "properties": {
        "Enlace": {"url": None}, "Índice": {"number": indice}, "Views": {"number": None},
        "Medido a": {"select": {"name": medido} if medido else None},
        "Notas": {"rich_text": [{"plain_text": f"Publicador: publicada en Instagram, https://www.instagram.com/p/{cod}/"}]}}}


class Moneta(unittest.TestCase):
    def test_cortes(self):
        d = dt.timedelta
        self.assertIsNone(me.corte(d(hours=20), None))
        self.assertEqual(me.corte(d(days=3), None), "48 h")
        self.assertIsNone(me.corte(d(days=3), "48 h"))
        self.assertEqual(me.corte(d(days=8), "48 h"), "7 días")
        self.assertIsNone(me.corte(d(days=30), "7 días"))

    def test_enlace_sale_de_notas(self):
        self.assertEqual(me.codigo_de_fila(pieza(1, "DhBbo87Dz0O")), "DhBbo87Dz0O")

    def test_indice_con_pocas_vistas_es_ruido(self):
        self.assertIsNone(me.indice_confiable(4, 4.0))            # caso real: diciembre de 2026
        self.assertIsNone(me.indice_confiable(0, 0.0))
        self.assertEqual(me.indice_confiable(400, 2.0), 2.0)
        self.assertEqual(me.indice_confiable(333, 3.33), 3.33)    # el redondeo no lo descarta

    def test_experimento_solo_cuenta_7_dias(self):
        e = {"id": "e", "properties": {"Estado": {"select": {"name": "Abierto"}}, "Mínimo de piezas": {"number": 3},
             "Hipótesis": {"title": [{"plain_text": "H"}]}, "Piezas": {"relation": [{"id": f"p{i}"} for i in range(3)]}}}
        f = {f"p{i}": pieza(i, f"c{i}", 1.5, "7 días") for i in range(3)}
        self.assertEqual(me.hipotesis_cerradas([e], f)[0][2], "Ganó")
        f["p0"] = pieza(0, "c0", 1.5, "48 h")
        self.assertEqual(me.hipotesis_cerradas([e], f), [])

    def correr(self, args, stats):
        posts = [{"id": f"m{i}", "permalink": f"https://www.instagram.com/p/c{i}/", "media_type": "CAROUSEL_ALBUM",
                  "_t": AHORA - dt.timedelta(days=9 - i, hours=1)} for i in range(5)]
        filas = [pieza(i, f"c{i}") for i in range(5)]
        tablero = [{"id": "mes", "properties": {"Clave": {"rich_text": [{"plain_text": f"{AHORA:%Y-%m}"}]},
                                                 "Meta seguidores": {"number": 500}}}]
        escritos = []
        with mock.patch.object(me.base, "cuenta", return_value=("1", "moneta.negocios")), \
             mock.patch.object(me.base, "ig", return_value={"followers_count": 120, "media_count": 5}), \
             mock.patch.object(me.base, "n_req", side_effect=lambda m, r, **k: escritos.append((r, k["json"]["properties"]))), \
             mock.patch.object(me.est, "posts_recientes", return_value=posts), \
             mock.patch.object(me.est, "insights", side_effect=stats), \
             mock.patch.object(me.est, "consultar", side_effect=lambda ds, f=None: filas if ds == me.base.DATA_SOURCE
                               else tablero if ds == me.TABLERO else []), \
             mock.patch.object(sys, "argv", ["x", *args]), redirect_stdout(io.StringIO()):
            return me.main(), escritos

    def test_corrida_completa(self):
        st = lambda i: {"views": 100 * (int(i[1:]) + 1), "saved": 2, "shares": 1, "follows": 3}  # noqa: E731
        cod, esc = self.correr([], st)
        self.assertEqual(cod, 0)
        por = dict(esc)
        self.assertEqual(por["/pages/p0"]["Medido a"]["select"]["name"], "7 días")
        self.assertEqual(por["/pages/p3"]["Medido a"]["select"]["name"], "48 h")
        self.assertEqual(por["/pages/p3"]["Índice"]["number"], 2.0)       # 400 / mediana(100, 200, 300)
        self.assertEqual(por["/pages/mes"]["Seguidores"]["number"], 120)

    def test_seco_no_escribe(self):
        self.assertEqual(self.correr(["--seco"], lambda i: {"views": 10})[1], [])

    def test_sin_permiso_no_escribe_vacios(self):
        cod, esc = self.correr([], lambda i: {})
        self.assertEqual((cod, esc), (1, []))

    def auto(self, disenadas, ultima=None, hora=10, listas=(), env="si"):
        ahora = dt.datetime(2027, 1, 12, hora, tzinfo=me.base.TZ)
        def n_req(m, r, json):
            es_pub = json["filter"]["and"][0]["select"]["equals"] == "Publicada"
            return {"results": ([ultima] if ultima else []) if es_pub else disenadas}
        with mock.patch.dict(os.environ, {"MONETA_AUTO": env}), mock.patch.object(me.base, "n_req", side_effect=n_req), \
             mock.patch.object(me.base, "piezas_listas", return_value=list(listas)):
            r = me.base.candidata_auto(ahora)
        return r and r["id"]

    def test_seleccion_automatica(self):
        def f(i, sec, prod="2027-01-04", pub=None):
            return {"id": i, "properties": {"Sección": {"select": {"name": sec}}, "Producida": {"date": {"start": prod}},
                                            "Publicar": {"date": {"start": pub} if pub else None}}}
        a, b, vieja = f("a", "Big players"), f("b", "Para tu negocio"), f("v", "Noticias")
        ayer, hoy = f("u", "Big players", pub="2027-01-11T09:00:00-06:00"), f("h", "Big players", pub="2027-01-12T08:00:00-06:00")
        self.assertIsNone(self.auto([a], env=""))                 # apagada por defecto
        self.assertEqual(self.auto([vieja, a, b]), "a")           # una Noticia de 8 días no sale
        self.assertEqual(self.auto([a, b], ayer), "b")            # cambia de sección
        self.assertIsNone(self.auto([a], hoy))                    # una al día
        self.assertIsNone(self.auto([a], hora=7))
        self.assertIsNone(self.auto([a], listas=[b]))             # manda lo que Andrés puso en «Lista»


if __name__ == "__main__":
    unittest.main()
