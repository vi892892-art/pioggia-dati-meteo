"""Piogge, temperature ed evaporazione da sole stazioni MeteoHub (CC BY 4.0), un pacchetto per regione, a passo 0,05 gradi.
Un giorno senza stazioni utili resta «mancante», mai zero. Con il file di previsioni.py aggiunge tre giorni ICON-2I.
Uso: python -W ignore calcola.py <cartella di uscita> [previsioni.npz]
Scrive piogge-<sha256>.json per 18 regioni, meteo-v350it.json (Campania e Basilicata) e piogge-indice.json, per ultimo."""
import sys, os, json, gzip, base64, hashlib, math, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
QUI = Path(__file__).resolve().parent; BASE, STAZ, usc = QUI/"base", QUI/"stazioni", Path(sys.argv[1]).resolve(); usc.mkdir(parents=True, exist_ok=True)
import numpy as np, rasterio, cumulate
from rasterio.transform import from_origin
from rasterio.features import rasterize
from shapely.geometry import Point, shape
PASSO, ORIGINE, FINE, CB = .05, (35.0, 6.5), 200, ("Campania", "Basilicata")      # FINE: celle per grado di quota e bosco
VICINA, LONTANA, AMATORIALE = 15, 40, 40                                          # km: buona, debole, limite delle sole amatoriali

# ---------- stazioni ----------
F = {f.name[:10]: json.loads(gzip.decompress(f.read_bytes())) for f in sorted(STAZ.glob("*.json.gz"))}; g0, g1 = (dt.date.fromisoformat(x) for x in (min(F), max(F)))
G = [str(g0+dt.timedelta(days=k)) for k in range((g1-g0).days+1)]; buchi = [g for g in G if g not in F]   # un giorno mai arrivato resta mancante
D = [F.get(g, {"staz": {}, "p": {}, "t": {}}) for g in G]
if buchi: print("giorni mancanti", buchi)
DPC = cumulate.per_giorno(G, D)          # Abruzzo sempre, Toscana nei giorni senza rete
st = {}
for d in D: st.update(d["staz"])
S = [k for k in st if any(k in d["p"] or k in d["t"] for d in D)]; ix = {k: i for i, k in enumerate(S)}
X = np.array([[st[k]["lat"], st[k]["lon"]] for k in S], float); am = np.array([k.startswith("mnw_") for k in S]); uff = ~am   # la rete dalla chiave: chi l'ultimo giorno ha dato solo la temperatura non ha «net» e passerebbe per ufficiale
O = np.full((len(G), len(S)), np.nan); TT = np.full((3, len(G), len(S)), np.nan)
for i, d in enumerate(D):
    for k, v in d["p"].items():
        if k in ix and v is not None and v >= 0: O[i, ix[k]] = v
    for k, v in d["t"].items():
        if k in ix and v and all(isinstance(x, (int, float)) and -40 < x < 50 for x in v[:3]) and v[1] <= v[0] <= v[2]: TT[:, i, ix[k]] = v[:3]
def d2(A, C): return ((A[:, None, 0]-C[None, :, 0])*111.3)**2 + ((A[:, None, 1]-C[None, :, 1])*111.3*np.cos(np.radians(A[:, None, 0])))**2
DSS = d2(X, X).astype(np.float32); np.fill_diagonal(DSS, np.inf)
haP = ~np.isnan(O).all(0); Z = np.where(haP[None], DSS, np.inf); v8 = np.argpartition(Z, 8, 1)[:, :8]
M8 = np.nanmax(np.where(np.isnan(O[:, v8]), 0, O[:, v8]), 2)
matte = (O > 100) & (O > 5*M8); zero = (np.nansum(O, 0) == 0) & ((~np.isnan(O)).sum(0) > 60) & (M8.max(0) > 50)
scartate = [int(matte.sum()), int(zero.sum())]; O[matte] = np.nan; O[:, zero] = np.nan
vuoti = np.array([sum(1 for k in d["p"] if k.startswith("dpcn")) for d in D]) < 300
def media(W, V): ok = ~np.isnan(V); n = np.where(ok, V, 0) @ W.T; q = ok @ W.T; return np.where(q > 0, n/np.where(q > 0, q, 1), np.nan)
peso = lambda D: np.where(D <= 3600, 1/(D+4)**1.5, 0)
a = np.flatnonzero(am); D_ = DSS[a].copy(); D_[D_ < .25] = np.inf; e = media(peso(D_[:, uff]), O[:, uff])
# Un'amatoriale si confronta con le ufficiali entro 60 km. Dove quel giorno non ce n'è nessuna si tiene com'è, con qualità debole.
V = O.copy(); V[:, a] = np.where((np.abs(O[:, a]-e) <= np.maximum(3, .5*e)) | vuoti[:, None] | np.isnan(e), O[:, a], np.nan)

# ---------- quote e bosco a 0,005 gradi: ricavati da TINITALY 1.1 (INGV) e WorldCover 2021 (ESA), CC BY 4.0 ----------
La0, La1, Lo0, Lo1 = 35, 48, 6, 19; H, L = (La1-La0)*FINE, (Lo1-Lo0)*FINE
z = np.load(BASE/"quota_bosco.npz"); dem, bos = z["dem"], z["bos"]
def quotaA(P): i, j = ((La1-P[:, 0])*FINE).astype(int), ((P[:, 1]-Lo0)*FINE).astype(int); return dem[np.clip(i, 0, H-1), np.clip(j, 0, L-1)]
QN = json.loads((BASE/"quote_stazioni.json").read_text(encoding="utf-8"))   # quota a 10 m; una stazione nuova prende la media della cella
qs = np.array([np.nan if QN.get(k) is None else QN[k] for k in S], float); nuove = np.array([k not in QN for k in S]); qs[nuove] = quotaA(X)[nuove]
print("stazioni", len(S), "senza quota", int(np.isnan(qs).sum()), "scartate", scartate, "bosco medio", round(float(bos.mean()), 1))

# ---------- temperatura: riportata a quota zero con 0,65 gradi ogni 100 m, come in confronto_cb.py ----------
g_ = .0065; TZ = TT + g_*np.where(np.isnan(qs), np.nan, qs); pt = lambda D: np.where(D <= 3600, 1/(D+4), 0)
Dt = DSS.copy(); Dt[Dt < .25] = np.inf; stimaT = media(pt(Dt), TZ[0]); male = np.abs(np.nanmedian(TZ[0]-stimaT, 0)) > 4
TZ[:, :, male] = np.nan; r_ = np.abs(media(pt(Dt), TZ[0])-TZ[0]); print("temperatura: stazioni scartate", int(male.sum()), "errore con stazione tolta", round(float(np.nanmean(r_)), 2), "gradi")
def Ra(lat, g):
    J = dt.date.fromisoformat(g).timetuple().tm_yday; f = np.radians(lat); d = .409*np.sin(2*np.pi*J/365-1.39); w = np.arccos(-np.tan(f)*np.tan(d))
    return .408*24*60/np.pi*.082*(1+.033*np.cos(2*np.pi*J/365))*(w*np.sin(f)*np.sin(d)+np.cos(f)*np.cos(d)*np.sin(w))
def stima(P, quote=None):
    """Pioggia, qualità (0 buona, 1 debole, 2 mancante), temperatura ed evaporazione nei punti P; righe = giorni."""
    Q = d2(P, X); W = peso(Q); p = media(W, V); ok = ~np.isnan(V)
    vic = lambda chi: np.stack([np.sqrt(np.where(ok[t] & chi, Q, np.inf).min(1)) for t in range(len(G))])
    du, da = vic(uff), vic(am); q = np.where(du <= VICINA, 0, np.where((du <= LONTANA) | (da <= AMATORIALE), 1, 2)); p[q == 2] = np.nan; q[np.isnan(p)] = 2
    z = quotaA(P) if quote is None else quote; w = pt(Q); tm, tn, tx = (media(w, x) for x in TZ); T = tm-g_*np.nan_to_num(z)
    ET = np.maximum(0, .0023*np.array([Ra(P[:, 0], g) for g in G])*(T+17.8)*np.sqrt(np.maximum(0, tx-tn)))
    return p, q, T, ET, z

# ---------- previsioni: media delle celle ICON-2I dentro la maglia, temperatura riportata alla quota del nodo ----------
GP = []
if len(sys.argv) > 2:
    N_ = np.load(sys.argv[2]); GP = [str(x) for x in N_["giorni"]]
    assert (dt.date.fromisoformat(GP[0])-dt.date.fromisoformat(G[-1])).days == 1, f"le previsioni partono dal {GP[0]}, le misure finiscono il {G[-1]}"
def previsioni(P, z):
    """Pioggia, temperatura ed evaporazione previste nei punti P; righe = giorni. Senza file: zero righe."""
    if not GP: return (np.empty((0, len(P))),)*3
    x0, dx, y0, dy = N_["geo"]; q = np.arange(5)*PASSO/5-PASSO*.4; la, lo = (P[:, 0, None, None]+q[:, None]), (P[:, 1, None, None]+q)
    r, c = np.broadcast_arrays(np.floor((la-y0)/dy).astype(int), np.floor((lo-x0)/dx).astype(int)); assert r.min() >= 0 and c.min() >= 0 and r.max() < N_["h"].shape[0] and c.max() < N_["h"].shape[1]
    m = lambda a: a[..., r, c].mean((-2, -1)); p = m(N_["p"]); tm, tn, tx = m(N_["t"]); T = tm+g_*(m(N_["h"])-np.nan_to_num(z))
    return p, T, np.maximum(0, .0023*np.array([Ra(P[:, 0], g) for g in GP])*(T+17.8)*np.sqrt(np.maximum(0, tx-tn)))
z64 = lambda a: base64.b64encode(gzip.compress(np.ascontiguousarray(a).tobytes(), 9, mtime=0)).decode()
i16 = lambda a: np.where(np.isnan(a), -32768, np.round(np.nan_to_num(a)*10)).astype("<i2")
indice, riepilogo = {}, {}; nuovi = set()
for f in json.loads((BASE/"regioni.geojson").read_text(encoding="utf-8"))["features"]:
    nome = f["properties"]["reg_name"].split("/")[0]; geo = shape(f["geometry"])
    if nome in CB: continue
    o, s, e_, n = geo.bounds; m = PASSO*1.2; amp = geo.buffer(m); i0, i1 = math.floor((s-m-ORIGINE[0])/PASSO), math.ceil((n+m-ORIGINE[0])/PASSO); j0, j1 = math.floor((o-m-ORIGINE[1])/PASSO), math.ceil((e_+m-ORIGINE[1])/PASSO)
    den = rasterize([(amp, 1)], out_shape=(i1-i0+1, j1-j0+1), transform=from_origin(ORIGINE[1]+(j0-.5)*PASSO, ORIGINE[0]+(i1+.5)*PASSO, PASSO, PASSO), dtype="uint8")[::-1]
    I, J = np.nonzero(den); P = np.stack([ORIGINE[0]+(I+i0)*PASSO, ORIGINE[1]+(J+j0)*PASSO], 1); p, q, T, ET, z = stima(P)
    # Dove c'è la stima della Protezione civile si usa quella; la qualità non migliora oltre «debole» se le stazioni sono lontane.
    posto = {(int(a)+i0, int(b)+j0): n_ for n_, (a, b) in enumerate(zip(I, J))}
    for t, valori in DPC.items():
        for ij, mm in valori.items():
            if (n_ := posto.get(ij)) is not None: p[t, n_] = mm; q[t, n_] = min(q[t, n_], 1)
    p, T, ET = (np.vstack(x) for x in zip((p, T, ET), previsioni(P, z)))
    R0, R1, C0, C1 = math.floor((La1-n)*FINE)-1, math.ceil((La1-s)*FINE)+1, math.floor((o-Lo0)*FINE)-1, math.ceil((e_-Lo0)*FINE)+1
    sel = [k for k in np.flatnonzero((~np.isnan(O)).any(0)) if geo.intersects(Point(X[k, 1], X[k, 0]))]
    # quota e bosco solo dentro la regione: fuori -32768 e 255, cosi' al confine non si leggono i dati di un'altra
    terra = rasterize([(geo, 1)], out_shape=(R1-R0, C1-C0), transform=from_origin(Lo0+C0/FINE, La1-R0/FINE, 1/FINE, 1/FINE), dtype="uint8", all_touched=True) > 0
    fq = np.where(terra & ~np.isnan(dem[R0:R1, C0:C1]), np.round(np.nan_to_num(dem[R0:R1, C0:C1])), -32768).astype("<i2"); fb = np.where(terra, bos[R0:R1, C0:C1], 255).astype(np.uint8)
    d = {"schema": 1, "tipo": "piogge", "regione": nome, "inizio": G[0], "giorni": len(G), "prev": len(GP), "passo": PASSO, "origine": ORIGINE, "nodi": len(P),
         "ij": z64(np.stack([I+i0, J+j0], 1).astype("<i2")), "quota": z64(np.round(np.nan_to_num(z)).astype("<i2")), "p": z64(i16(p).T), "t": z64(i16(T).T), "et": z64(i16(ET).T), "q": z64(q.astype(np.uint8).T),
         "fine": {"o": [La1-R0/FINE, Lo0+C0/FINE], "s": 1/FINE, "n": [R1-R0, C1-C0], "dem": z64(fq), "bosco": z64(fb)},
         "staz": [[st[S[k]].get("n") or S[k], round(X[k, 0], 5), round(X[k, 1], 5), int(am[k])] for k in sel], "ps": z64(i16(O[:, sel]).T)}
    b = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode(); h = hashlib.sha256(b).hexdigest(); (usc/f"piogge-{h}.json").write_bytes(b); nuovi.add(h); indice[nome] = [h, len(b)]
    dentro = rasterize([(geo, 1)], out_shape=den.shape, transform=from_origin(ORIGINE[1]+(j0-.5)*PASSO, ORIGINE[0]+(i1+.5)*PASSO, PASSO, PASSO), dtype="uint8")[::-1][I, J] > 0
    riepilogo[nome] = {"nodi": int(dentro.sum()), "stazioni": len(sel), "deboli_%": round(100*float((q[:, dentro] == 1).mean()), 1), "mancanti_%": round(100*float((q[:, dentro] == 2).mean()), 2), "MB": round(len(b)/1e6, 2)}; print(nome, riepilogo[nome], flush=True)
for f in usc.glob("piogge-*.json"):
    if f.stem[7:] not in nuovi and f.stem != "piogge-indice": f.unlink()
# ---------- Campania e Basilicata: griglia propria, temperatura alla quota che l'app dà a ogni nodo ----------
M = json.loads((BASE/"griglia_campania_basilicata.json").read_text(encoding="utf-8")); P = np.array(M["pts"], float); assert M["inizio"] == G[0]
p, q, Tc, Ec, zc = stima(P, np.array(M["elev"], float)); p, Tc, Ec = (np.vstack(x) for x in zip((p, Tc, Ec), previsioni(P, zc)))
righe = lambda a: [[None if np.isnan(x) else round(float(x), 1) for x in r] for r in a]; agg = dt.datetime.now(ZoneInfo("Europe/Rome")).strftime("%d/%m/%Y %H:%M")
sg = {g: {k: float(O[t, ix[k]]) for k in M["staz"] if k in ix and not np.isnan(O[t, ix[k]])} for t, g in enumerate(G)}
M.update(v={"p": righe(p), "tm": righe(Tc), "et": righe(Ec)}, fc=len(G), sg=sg, lr={}, q=["".join(map(str, r)) for r in q.tolist()], agg=agg, modello="ICON-2I", pioggia="stazioni", temperatura="stazioni")
(usc/"meteo-v350it.json").write_text(json.dumps({"schema": 1, "tipo": "meteo", "D": M}, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
assert len(indice) == 18, len(indice)
(usc/"piogge-indice.json").write_text(json.dumps({"schema": 1, "tipo": "piogge-indice", "agg": agg, "inizio": G[0], "fine": G[-1], "previsioni": GP, "regioni": indice}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("Campania e Basilicata", p.shape, "deboli", round(100*float((q == 1).mean()), 1), "mancanti", int((q == 2).sum()), "· totale", round(sum(v[1] for v in indice.values())/1e6, 1), "MB")
