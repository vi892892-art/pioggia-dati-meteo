"""Pioggia sul giorno civile dalla Protezione civile nazionale (Radar-DPC, prodotto CUM24, CC BY-SA 4.0), dove le stazioni non bastano:
sempre in Abruzzo, che su MeteoHub ha solo una quindicina di amatoriali, e in Toscana nei giorni in cui manca quasi tutta la rete.
CUM24 è una stima su celle di 0,01 gradi: ogni nodo prende la media della sua maglia di 0,05 gradi. Un file compresso per giorno in cumulate/."""
import json, math, urllib.request, datetime as dt
from pathlib import Path
from urllib.parse import unquote, urlparse
import stazioni
QUI = Path(__file__).resolve().parent; USCITA = QUI/"cumulate"
API = "https://radar-api.protezionecivile.it/downloadProduct"
DEPOSITI = {"dpc-radar.s3.eu-south-1.amazonaws.com", "s3-prod-dpc-radar.s3.eu-south-1.amazonaws.com"}
SEMPRE, SE_VUOTA = "Abruzzo", {"Toscana": ("sir-toscana", 250)}   # rete e stazioni sotto le quali il giorno è perso (di solito sono 380)
PASSO, ORIGINE = .05, (35.0, 6.5)                                 # la griglia di calcola.py
ARRETRATI = 10                                                    # giorni mancanti da recuperare al massimo in un avvio


def nodi():
    """{regione: [(i, j)]}, i nodi della griglia dentro ogni regione, sempre nello stesso ordine."""
    from shapely.geometry import Point, shape
    from shapely.prepared import prep
    forme = {f["properties"]["reg_name"].split("/")[0]: shape(f["geometry"]) for f in json.loads((QUI/"base"/"regioni.geojson").read_text(encoding="utf-8"))["features"]}
    fuori = {}
    for r in (SEMPRE, *SE_VUOTA):
        o, s, e, n = forme[r].bounds; dentro = prep(forme[r]).intersects
        fuori[r] = [(i, j) for i in range(math.floor((s-ORIGINE[0])/PASSO), math.ceil((n-ORIGINE[0])/PASSO)+1) for j in range(math.floor((o-ORIGINE[1])/PASSO), math.ceil((e-ORIGINE[1])/PASSO)+1)
                    if dentro(Point(ORIGINE[1]+j*PASSO, ORIGINE[0]+i*PASSO))]
    return fuori


def scarica(g):
    """Il GeoTIFF che finisce alla mezzanotte italiana di fine giorno."""
    fine = stazioni.limiti(g)[1]; chiave = f"rete_terra/MCM/cum24h/Merging_{fine:%Y%m%d%H%M}_24h.tif"
    corpo = json.dumps({"productType": "CUM24", "productDate": int(fine.replace(tzinfo=dt.timezone.utc).timestamp())*1000}).encode()
    testa = {"User-Agent": "raccolta-stazioni/1.0", "Content-Type": "application/json", "Origin": "https://radar.protezionecivile.it"}
    with urllib.request.urlopen(urllib.request.Request(API, data=corpo, headers=testa), timeout=60) as r: d = json.load(r)
    u = urlparse(d["url"])
    if d["key"] != chiave or u.scheme != "https" or u.hostname not in DEPOSITI or unquote(u.path) != "/"+chiave: raise ValueError("file inatteso")
    with urllib.request.urlopen(urllib.request.Request(d["url"], headers={"User-Agent": "raccolta-stazioni/1.0"}), timeout=120) as r: return r.read()


def leggi_griglia(tif, elenco):
    """{regione: [mm o None]} nei nodi."""
    import numpy as np
    from rasterio.io import MemoryFile
    with MemoryFile(tif) as m, m.open() as r:
        if r.count != 1 or r.crs.to_epsg() != 4326: raise ValueError("griglia inattesa")
        a, t = r.read(1).astype(float), r.transform
    a[~np.isfinite(a) | (a < 0) | (a > 1000)] = np.nan
    def media(i, j):
        la, lo, m = ORIGINE[0]+i*PASSO, ORIGINE[1]+j*PASSO, PASSO/2
        r0, r1, c0, c1 = round((la+m-t.f)/t.e), round((la-m-t.f)/t.e), round((lo-m-t.c)/t.a), round((lo+m-t.c)/t.a)
        q = a[max(r0, 0):max(r1, 0), max(c0, 0):max(c1, 0)]; q = q[~np.isnan(q)]
        return round(float(q.mean()), 1) if q.size else None
    return {r: [media(i, j) for i, j in n] for r, n in elenco.items()}


def aggiorna(oggi, scarica=scarica, elenco=None):
    """Restituisce i giorni cambiati: gli ultimi si riscaricano, come in stazioni.py; quelli mancanti si recuperano pochi per volta."""
    ultimi = [oggi-dt.timedelta(days=k) for k in range(1, stazioni.RIFAI+1)]
    persi = sorted((g for f in stazioni.USCITA.glob("*.json.gz") if not (USCITA/f.name).exists() and (g := dt.date.fromisoformat(f.name[:10])) not in ultimi), reverse=True)
    elenco = elenco or nodi(); USCITA.mkdir(exist_ok=True); cambiati = []
    for g in ultimi+persi[:ARRETRATI]:
        f = USCITA/f"{g}.json.gz"; prima = stazioni.leggi(f) if f.exists() else None
        try: d = {"giorno": str(g), "mm": leggi_griglia(scarica(g), elenco)}
        except Exception as e: print(g, "Protezione civile non disponibile:", type(e).__name__, flush=True); continue
        if all(v is None for v in d["mm"][SEMPRE]): print(g, "Protezione civile: griglia vuota", flush=True); continue
        if d != prima: stazioni.scrivi(f, d); cambiati.append(str(g))
    return cambiati


def per_giorno(giorni, dati, elenco=None):
    """{indice del giorno: {(i, j): mm}}, i nodi in cui la stima della Protezione civile sostituisce quella dalle stazioni."""
    elenco = elenco or nodi(); fuori = {}
    for t, (g, d) in enumerate(zip(giorni, dati)):
        f = USCITA/f"{g}.json.gz"
        if not f.exists(): continue
        mm = stazioni.leggi(f)["mm"]; n = lambda rete: sum(d["staz"].get(k, {}).get("net") == rete for k in d["p"])
        usate = [SEMPRE]+[r for r, (rete, minimo) in SE_VUOTA.items() if n(rete) < minimo]
        fuori[t] = {ij: v for r in usate if r in mm for ij, v in zip(elenco[r], mm[r], strict=True) if v is not None}
    return fuori
