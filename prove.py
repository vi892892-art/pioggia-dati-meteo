"""Prove senza rete: python prove.py"""
import datetime as dt, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import ciclo, cumulate, sir, stazioni as s
G = dt.date(2026, 12, 23)
def finto(np_, nt):
    def f(funzione, g):
        n = np_ if funzione is s.pioggia else nt
        return {f"a{i}": {"n": "x", "lat": 40, "lon": 15} for i in range(n)}, {f"a{i}": 1.0 if funzione is s.pioggia else [1, 0, 2] for i in range(n)}
    return f
class Prove(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.p = mock.patch.object(s, "USCITA", Path(self.t.name)); self.p.start()
    def tearDown(self): self.p.stop(); self.t.cleanup()
    def file(self): return sorted(f.name[:10] for f in Path(self.t.name).glob("*.json.gz"))
    def test_settimana(self):
        s.aggiorna(G, finto(2000, 1500)); self.assertEqual(self.file(), [str(G-dt.timedelta(days=k)) for k in range(7, 0, -1)])
        self.assertEqual(s.aggiorna(G, finto(2000, 1500)), [])
    def test_poche_stazioni(self): s.aggiorna(G, finto(300, 300)); self.assertEqual(self.file(), [])
    def test_mai_peggiora(self):
        s.aggiorna(G, finto(2000, 1500)); s.aggiorna(G, finto(1800, 1500)); self.assertEqual(len(s.leggi(Path(self.t.name)/"2026-12-22.json.gz")["p"]), 2000)
        self.assertEqual(s.aggiorna(G, finto(2100, 1600)), ["2026-12-21", "2026-12-22"])
    def test_regione_vuota(self):
        def finta(con):
            def f(funzione, g):
                k = [f"n{i}" for i in range(1600)]+([f"s{i}" for i in range(90)] if con(g) else [])
                return {x: {"n": "x", "net": "dpcn-sardegna" if x[0] == "s" else "dpcn-lazio", "lat": 40, "lon": 9} for x in k}, {x: 1.0 if funzione is s.pioggia else [1, 0, 2] for x in k}
            return f
        buco = dt.date(2026, 12, 18); s.aggiorna(G, finta(lambda g: g != buco)); f = Path(self.t.name)/f"{buco}.json.gz"
        self.assertNotIn("dpcn-sardegna", s.per_rete(s.leggi(f)))
        self.assertEqual(s.aggiorna(G, finta(lambda g: True)), [str(buco)]); self.assertEqual(s.per_rete(s.leggi(f))["dpcn-sardegna"], 90)
        self.assertEqual(s.aggiorna(G, finta(lambda g: False)), []); self.assertEqual(s.per_rete(s.leggi(f))["dpcn-sardegna"], 90)
    def test_buco_toscano(self):
        d = lambda n: {"staz": {f"t{i}": {"net": "sir-toscana"} for i in range(400)}, "p": {f"t{i}": 1.0 for i in range(n)}}
        self.assertEqual(s.mancano(d(42), [d(380), d(385), d(41)]), ["sir-toscana"]); self.assertEqual(s.mancano(d(370), [d(380), d(385), d(41)]), [])
    def test_sir_resta(self):
        tosc = lambda g, fatte: ({"a0": {"n": "x", "net": "sir-toscana", "lat": 43, "lon": 11}}, {"a0": 25.6}); f = Path(self.t.name)/"2026-12-22.json.gz"
        s.aggiorna(G, finto(2000, 1500), tosc); self.assertEqual((s.leggi(f)["p"]["a0"], s.leggi(f)["sir"]), (25.6, ["a0"]))
        def rotto(g, fatte): raise OSError("rete")
        self.assertEqual(s.aggiorna(G, finto(2000, 1500), rotto), []); self.assertEqual(s.aggiorna(G+dt.timedelta(days=1), finto(2000, 1500), lambda g, fatte: ({}, {})), ["2026-12-23"])
        self.assertEqual(s.leggi(f)["p"]["a0"], 25.6)
    def test_sir_giorno(self):
        r = lambda n, passo=15, da=dt.datetime(2026, 12, 22): [(da+dt.timedelta(minutes=passo*(i+1)), .2) for i in range(n)]; g = dt.date(2026, 12, 22)
        self.assertEqual(sir.giorno(r(130), g), 19.2); self.assertEqual(sir.giorno(r(400, 5), g), 57.6)     # le letture di oggi non contano
        self.assertIsNone(sir.giorno(r(91), g)); self.assertIsNone(sir.giorno([], g)); self.assertEqual(sir.giorno(r(92), g), 18.4)
        self.assertEqual(sir.giorno(r(130), g, dt.timedelta(hours=1)), 18.4)
        self.assertEqual(sir.letture('V[3] = new Array("73","24/12/2026 00.15","0.0","");V[6] = new Array("75","25/12/2026 00.00","0.2","0.2");'), [(dt.datetime(2026, 12, 24, 0, 15), 0.0), (dt.datetime(2026, 12, 25), .2)])
    def test_sir_ieri(self):
        ora = dt.datetime(2026, 12, 23, 3); r = [(dt.datetime(2026, 12, 22)+dt.timedelta(minutes=15*(i+1)), .1) for i in range(107)]; g = dt.date(2026, 12, 22)
        _, v = sir.ieri(g, (), lambda c: r, ora); self.assertEqual((len(v), set(v.values())), (len(json.loads(sir.ELENCO.read_text(encoding="utf-8"))), {9.6}))
        self.assertEqual(sir.ieri(dt.date(2026, 12, 21), (), lambda c: r, ora), ({}, {}))
        with self.assertRaises(OSError): sir.ieri(g, (), lambda c: [], ora)
        chiavi = list(v); _, resto = sir.ieri(g, chiavi[:300], lambda c: r, ora); self.assertEqual(set(resto), set(chiavi[300:])); self.assertEqual(sir.ieri(g, chiavi, lambda c: 1/0, ora), ({}, {}))
    def test_cumulate(self):
        import numpy as np
        from rasterio.io import MemoryFile
        from rasterio.transform import from_origin
        a = np.full((1233, 1341), 2.0, "float32"); a[:, 700:] = -9999
        with MemoryFile() as m:
            with m.open(driver="GTiff", width=1341, height=1233, count=1, dtype="float32", crs="EPSG:4326", transform=from_origin(5.6, 47.58, .01, .01), nodata=-9999) as r: r.write(a, 1)
            tif = m.read()
        elenco = {"Abruzzo": [(140, 100), (140, 140)], "Toscana": [(160, 90)]}       # 11,5 e 13,5 gradi est: il secondo cade nella parte vuota
        with tempfile.TemporaryDirectory() as t, mock.patch.object(cumulate, "USCITA", Path(t)):
            self.assertEqual(cumulate.aggiorna(G, lambda g: tif, elenco), ["2026-12-22", "2026-12-21"]); self.assertEqual(cumulate.aggiorna(G, lambda g: tif, elenco), [])
            def rotto(g): raise OSError("rete")
            self.assertEqual(cumulate.aggiorna(G, rotto, elenco), [])
            d = lambda n: {"staz": {f"t{i}": {"net": "sir-toscana"} for i in range(n)}, "p": {f"t{i}": 1.0 for i in range(n)}}
            self.assertEqual(cumulate.per_giorno(["2026-12-20", "2026-12-21", "2026-12-22"], [d(0), d(42), d(380)], elenco), {1: {(140, 100): 2.0, (160, 90): 2.0}, 2: {(140, 100): 2.0}})
            s.scrivi(s.USCITA/"2026-12-10.json.gz", {}); self.assertEqual(cumulate.aggiorna(G, lambda g: tif, elenco), ["2026-12-10"])   # un giorno mancante si recupera
    def test_errore_di_rete(self):
        def rotto(*a): raise OSError("rete")
        self.assertEqual(s.aggiorna(G, rotto), []); self.assertEqual(self.file(), [])
    def test_ora_legale(self):
        ore = lambda g: (lambda x: (x[1]-x[0]).total_seconds()/3600)(s.limiti(dt.date.fromisoformat(g)))
        self.assertEqual([ore("2026-10-25"), ore("2027-03-28"), ore("2026-12-22")], [25, 23, 24])
        self.assertEqual(s.limiti(dt.date(2026, 8, 1))[0], dt.datetime(2026, 7, 31, 22))
    def test_pronto(self):
        self.assertTrue(ciclo.pronto({"misure": "2026-12-22", "previsioni": "2026-12-23"}, G)); self.assertFalse(ciclo.pronto({"misure": "2026-12-22", "previsioni": None}, G))
    def test_troppo_presto(self):
        self.assertTrue(ciclo.troppo_presto(0, lambda: False)); self.assertFalse(ciclo.troppo_presto(3, lambda: True)); self.assertFalse(ciclo.troppo_presto(6, lambda: False))
    def test_archivio(self):
        f = sorted(Path(s.QUI/"stazioni").glob("*.json.gz")); self.assertEqual(f[0].name[:10], "2026-08-01")
        d = s.leggi(f[-1]); self.assertGreater(len(d["p"]), s.MINIME); self.assertEqual(d["giorno"], f[-1].name[:10])
class Reti(unittest.TestCase):
    def test_amatoriale_con_sola_temperatura_l_ultimo_giorno(self):
        """La riga vera di calcola.py, eseguita su stazioni finte: senza «net» un'amatoriale resta amatoriale."""
        import numpy as np
        riga = next(r for r in (s.QUI/"calcola.py").read_text(encoding="utf-8").splitlines() if "uff = ~am" in r); riga = riga[riga.index("am = np.array"):]
        st = {"mnw_1_1": {"net": "mnw"}, "mnw_2_2": {}, "dpcn-campania_3_3": {}, "dpcn-campania_4_4": {"net": "dpcn-campania"}}; g = {"np": np, "st": st, "S": list(st)}; exec(riga, g)
        self.assertEqual(g["am"].tolist(), [True, True, False, False]); self.assertEqual(g["uff"].tolist(), [False, False, True, True])
unittest.main(verbosity=1)
