"""Scarica da MeteoHub (Agenzia ItaliaMeteo, CC BY 4.0) pioggia e temperatura di ieri e dei giorni mancanti dell'ultima settimana.
Senza accesso: MeteoHub apre a tutti gli ultimi giorni. Un file compresso per giorno in stazioni/, mai peggiorato da uno scarico parziale.
In Toscana la pioggia di ieri viene dal Servizio idrologico regionale (sir.py), quando risponde.
Uso: python stazioni.py [oggi AAAA-MM-GG]"""
import sys, json, gzip, time, statistics, datetime as dt, urllib.parse, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
import sir
QUI = Path(__file__).resolve().parent; USCITA = QUI/"stazioni"; ROMA = ZoneInfo("Europe/Rome")
MH = "https://meteohub.agenziaitaliameteo.it/api/observations"
MINIME, RIFAI = 1500, 2          # stazioni di pioggia perché un giorno sia valido; ultimi giorni riscaricati per i dati in ritardo
COPERTURA = 20*3600              # una stazione vale se copre almeno 20 ore su 24
# Riquadri lat min, lat max, lon min, lon max: l'Italia intera in una sola richiesta dà errore 502.
RIQUADRI = [(45.6, 47.2, 6.5, 9.0), (45.6, 47.2, 9.0, 11.0), (45.6, 47.2, 11.0, 12.3), (45.6, 47.2, 12.3, 14.2),
            (44.4, 45.6, 6.5, 9.0), (44.4, 45.6, 9.0, 11.0), (44.4, 45.6, 11.0, 14.2), (43.0, 44.4, 7.0, 10.6),
            (43.0, 44.4, 10.6, 11.8), (43.0, 44.4, 11.8, 14.2), (41.6, 43.0, 9.6, 12.6), (41.6, 43.0, 12.6, 16.5),
            (39.8, 41.6, 11.5, 15.0), (39.8, 41.6, 15.0, 18.7), (37.8, 39.8, 15.6, 18.7), (38.4, 41.6, 7.9, 10.0),
            (35.4, 38.4, 11.8, 14.0), (35.4, 38.4, 14.0, 15.6), (38.4, 39.8, 12.5, 15.6)]


def limiti(g):
    """Mezzanotte italiana di inizio e fine giorno, in UTC."""
    f = lambda x: dt.datetime.combine(x, dt.time(), ROMA).astimezone(dt.timezone.utc).replace(tzinfo=None)
    return f(g), f(g+dt.timedelta(days=1))


def chiedi(prodotti, g, q):
    a, b = limiti(g)
    par = {"q": f"reftime: >={a:%Y-%m-%d %H:%M},<={b:%Y-%m-%d %H:%M};product:{prodotti};license:CCBY_COMPLIANT",
           "latmin": q[0], "latmax": q[1], "lonmin": q[2], "lonmax": q[3], "output_format": "JSON", "reliabilityCheck": "true"}
    with urllib.request.urlopen(urllib.request.Request(MH+"?"+urllib.parse.urlencode(par), headers={"User-Agent": "raccolta-stazioni/1.0"}), timeout=300) as r:
        dati = json.load(r).get("data") or []
    for e in dati:
        s = e.get("stat") or {}
        if s.get("lat") is not None:
            yield "%s_%d_%d" % (s.get("net"), round(s["lat"]*1e4), round(s["lon"]*1e4)), s, next((d["val"] for d in s.get("details", []) if d.get("var") == "B01019"), ""), e.get("prod") or [], a, b


def pioggia(g, q):
    staz, val = {}, {}
    for sid, s, nome, prod, a, b in chiedi("B13011", g, q):
        somme, cop, visti = {}, {}, set()
        for p in prod:
            tr = (p.get("trange") or "").split(",")
            if p.get("var") != "B13011" or len(tr) != 3 or tr[0] != "1" or not tr[2].isdigit() or int(tr[2]) <= 0: continue
            per = int(tr[2])
            for v in p.get("val") or []:
                mm = v.get("val")
                if mm is None or mm < 0 or v.get("rel") == 0: continue
                if a < dt.datetime.fromisoformat(v["ref"]) <= b and (per, v["ref"]) not in visti:   # una lettura ripetuta conta una volta
                    visti.add((per, v["ref"])); somme[per] = somme.get(per, 0)+mm; cop[per] = cop.get(per, 0)+per
        if cop and cop[(m := max(cop, key=cop.get))] >= COPERTURA:
            staz[sid] = {"n": nome, "net": s.get("net"), "lat": s["lat"], "lon": s["lon"]}; val[sid] = round(somme[m], 1)
    return staz, val


def temperatura(g, q):
    """[media, minima, massima, umidità media, umidità minima], se la stazione copre almeno 20 ore."""
    staz, val = {}, {}
    for sid, s, nome, prod, a, b in chiedi("B12101 or B13003", g, q):
        T, U = [], []
        for p in prod:
            if p.get("trange") != "254,0,0": continue
            for v in p.get("val") or []:
                x = v.get("val")
                if x is None or v.get("rel") == 0 or not a < dt.datetime.fromisoformat(v["ref"]) <= b: continue
                if p.get("var") == "B12101" and 230 < x < 320: T.append((v["ref"][:13], x-273.15))
                elif p.get("var") == "B13003" and 0 <= x <= 100: U.append((v["ref"][:13], x))
        if len({h for h, _ in T}) < 20: continue
        t = [x for _, x in T]; val[sid] = [round(sum(t)/len(t), 1), round(min(t), 1), round(max(t), 1)]
        if len({h for h, _ in U}) >= 20: u = [x for _, x in U]; val[sid] += [round(sum(u)/len(u)), round(min(u))]
        staz[sid] = {"n": nome, "lat": s["lat"], "lon": s["lon"]}
    return staz, val


def italia(funzione, g):
    staz, val = {}, {}
    for q in RIQUADRI:
        for prova in range(4):
            try: s, v = funzione(g, q); break
            except Exception as e:
                print(g, q, "errore", type(e).__name__, str(e)[:80], flush=True)
                if prova == 3: raise
                time.sleep(15*(prova+1))
        staz.update(s); val.update(v); time.sleep(.5)
    return staz, val


def leggi(f): return json.loads(gzip.decompress(f.read_bytes()))
def scrivi(f, d):
    t = f.with_suffix(".tmp"); t.write_bytes(gzip.compress(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0)); t.replace(f)


def per_rete(d):
    """Stazioni ufficiali di pioggia per rete (dpcn-sardegna, sir-toscana, arpafvg...): tutte tranne le amatoriali."""
    n = {}
    for k in d["p"]:
        r = d["staz"].get(k, {}).get("net") or ""
        if r and r != "mnw": n[r] = n.get(r, 0)+1
    return n


def mancano(d, storia):
    """Reti regionali quasi vuote: meno della metà della mediana dei giorni precedenti. In Italia possono esserci
    3.700 stazioni e nessuna in Sardegna, come il 22 dicembre 2026: il totale nazionale non basta."""
    prima, oggi = [per_rete(x) for x in storia], per_rete(d)
    reti = {r for x in prima for r in x}; tipica = {r: statistics.median(x.get(r, 0) for x in prima) for r in reti}
    return sorted(r for r, m in tipica.items() if m >= 5 and oggi.get(r, 0) < m/2)


def unisci(prima, d):
    """Aggiunge lo scarico nuovo a quello già salvato. Le letture del SIR, elencate in «sir», non si sostituiscono con quelle di
    MeteoHub, che in Toscana salta spesso delle mezz'ore e quindi misura meno pioggia."""
    u = {"giorno": d["giorno"], **{c: {**prima[c], **d[c]} for c in ("staz", "p", "t")}}
    vecchie, nuove = prima.get("sir", []), d.get("sir", [])
    u["p"].update({k: prima["p"][k] for k in vecchie if k not in nuove})
    if vecchie or nuove: u["sir"] = sorted({*vecchie, *nuove})
    return u


def aggiorna(oggi, scarica=italia, toscana=sir.ieri):
    """Restituisce i giorni cambiati. Un giorno con poche stazioni si scarta e si riprova al prossimo avvio; un giorno con una
    rete regionale quasi vuota si tiene, ma si richiede ancora finché MeteoHub lo lascia leggere (7 giorni)."""
    cambiati = []
    for k in range(7, 0, -1):
        g = oggi-dt.timedelta(days=k); f = USCITA/f"{g}.json.gz"; prima = leggi(f) if f.exists() else None
        storia = [leggi(x) for j in range(1, 15) if (x := USCITA/f"{g-dt.timedelta(days=j)}.json.gz").exists()]
        if prima and k > RIFAI and not mancano(prima, storia): continue
        try: (sp, p), (st, t) = scarica(pioggia, g), scarica(temperatura, g)
        except Exception as e: print(g, "non scaricato:", type(e).__name__, flush=True); continue
        if len(p) < MINIME: print(g, "scartato: stazioni", len(p), len(t), flush=True); continue
        # Si aggiunge a ciò che c'è già: uno scarico parziale non cancella una regione arrivata prima, e viceversa.
        d = {"giorno": str(g), "staz": {**st, **sp}, "p": p, "t": t}
        if k == 1:                       # il SIR pubblica i quarti d'ora solo da ieri
            try: ss, ps = toscana(g, (prima or {}).get("sir", []))
            except Exception as e: print(g, "SIR Toscana non disponibile:", type(e).__name__, flush=True); ss, ps = {}, {}
            if ps: d["staz"] = {**ss, **d["staz"]}; d["p"] = {**p, **ps}; d["sir"] = sorted(ps)
        if prima: d = unisci(prima, d)
        if (vuote := mancano(d, storia)): print(g, "incompleto, si riprova:", ", ".join(vuote), flush=True)
        if d != prima: scrivi(f, d); cambiati.append(str(g)); print(g, "pioggia", len(d["p"]), "temperatura", len(d["t"]), flush=True)
    return cambiati


if __name__ == "__main__":
    aggiorna(dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.datetime.now(ROMA).date())
