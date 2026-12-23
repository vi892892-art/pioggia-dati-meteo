"""Prove senza rete: python prove.py"""
import datetime as dt, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import ciclo, stazioni as s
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
    def test_errore_di_rete(self):
        def rotto(*a): raise OSError("rete")
        self.assertEqual(s.aggiorna(G, rotto), []); self.assertEqual(self.file(), [])
    def test_ora_legale(self):
        ore = lambda g: (lambda x: (x[1]-x[0]).total_seconds()/3600)(s.limiti(dt.date.fromisoformat(g)))
        self.assertEqual([ore("2026-10-25"), ore("2027-03-28"), ore("2026-12-22")], [25, 23, 24])
        self.assertEqual(s.limiti(dt.date(2026, 8, 1))[0], dt.datetime(2026, 7, 31, 22))
    def test_pronto(self):
        self.assertTrue(ciclo.pronto({"misure": "2026-12-22", "previsioni": "2026-12-23"}, G)); self.assertFalse(ciclo.pronto({"misure": "2026-12-22", "previsioni": None}, G))
    def test_archivio(self):
        f = sorted(Path(s.QUI/"stazioni").glob("*.json.gz")); self.assertEqual(f[0].name[:10], "2026-08-01")
        d = s.leggi(f[-1]); self.assertGreater(len(d["p"]), s.MINIME); self.assertEqual(d["giorno"], f[-1].name[:10])
unittest.main(verbosity=1)
