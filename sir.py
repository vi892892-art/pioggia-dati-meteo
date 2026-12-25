"""Pioggia di ieri dai pluviometri del Servizio idrologico della Toscana (SIR, CC BY-SA 4.0), sul giorno civile italiano.
MeteoHub riceve le stesse stazioni ma perde spesso delle mezz'ore. base/sir_toscana.json lega ogni codice SIR alla stazione MeteoHub.
Il sito pubblica le letture da ieri a mezzanotte a ora: i giorni più vecchi non si possono ricostruire da qui."""
import re, json, time, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo
ELENCO = Path(__file__).resolve().parent/"base"/"sir_toscana.json"; ROMA = ZoneInfo("Europe/Rome")
PAGINA = "https://www.sir.toscana.it/monitoraggio/dettaglio.php?type=pluvio&id="
RIGA = re.compile(r'new Array\("\d+","(\d\d/\d\d/\d{4} \d\d\.\d\d)","[^"]*","([^"]*)"\)')
COMPLETA = 23*3600               # sotto le 23 ore si tiene MeteoHub
TEMPO = 8*60                     # secondi in tutto: un sito lento non deve fermare la raccolta (da GitHub può servire più di un avvio)


def letture(pagina):
    """[(ora di fine, mm)]: la quarta colonna è la pioggia dell'intervallo, vuota quando è zero."""
    return [(dt.datetime.strptime(q, "%d/%m/%Y %H.%M"), float(mm) if mm.strip() else 0.0) for q, mm in RIGA.findall(pagina)]


def giorno(righe, g, sposta=dt.timedelta()):
    """Millimetri dalla mezzanotte italiana di g alla successiva, oppure None se le letture coprono meno di 23 ore.
    sposta: quanto aggiungere alle ore del sito per avere l'ora italiana (un'ora d'estate, se il sito resta sull'ora solare)."""
    if len(righe) < 2: return None
    a = dt.datetime.combine(g, dt.time()); b = a+dt.timedelta(days=1)
    passo = min((y[0]-x[0] for x, y in zip(righe, righe[1:]) if y[0] > x[0]), default=dt.timedelta())
    dentro = {t+sposta: mm for t, mm in righe if a < t+sposta <= b}
    return round(sum(dentro.values()), 1) if min(dentro.values(), default=0) >= 0 and len(dentro)*passo.total_seconds() >= COMPLETA else None


def scarica(codice):
    try:
        with urllib.request.urlopen(urllib.request.Request(PAGINA+codice, headers={"User-Agent": "raccolta-stazioni/1.0"}), timeout=30) as r: return letture(r.read().decode("latin-1"))
    except (OSError, ValueError): return []          # si riprova al prossimo avvio


def ieri(g, fatte=(), scarica=scarica, adesso=None):
    """Stazioni e millimetri, con le stesse chiavi di stazioni.py. Vuoto se g non è più ieri.
    fatte: le chiavi già salvate per quel giorno, da non richiedere: ogni avvio riprende da dove si era fermato il precedente."""
    adesso = adesso or dt.datetime.now(ROMA).replace(tzinfo=None)
    if g != adesso.date()-dt.timedelta(days=1): return {}, {}
    elenco = json.loads(ELENCO.read_text(encoding="utf-8")); codici = [c for c, s in elenco.items() if s["k"] not in set(fatte)]
    if not codici: return {}, {}
    if not any(map(scarica, codici[:5])): raise OSError("il SIR non risponde")
    fine = time.monotonic()+TEMPO; leggi = lambda c: scarica(c) if time.monotonic() < fine else []
    with ThreadPoolExecutor(6) as gruppo: tutte = dict(zip(codici, gruppo.map(leggi, codici)))
    # L'ora del sito si ricava dalle letture più recenti: se sono tutte indietro di circa un'ora, il sito è sull'ora solare.
    ultima = max((r[-1][0] for r in tutte.values() if r), default=adesso)
    estate = bool(adesso.replace(tzinfo=ROMA).dst()); sposta = dt.timedelta(hours=1) if estate and adesso-ultima > dt.timedelta(minutes=50) else dt.timedelta()
    staz, val = {}, {}
    for c in codici:
        s = elenco[c]; mm = giorno(tutte[c], g, sposta)
        if mm is not None: staz[s["k"]] = {"n": s["n"], "net": "sir-toscana", "lat": s["lat"], "lon": s["lon"]}; val[s["k"]] = mm
    print(g, "SIR Toscana:", len(val)+len(fatte), "stazioni su", len(elenco), flush=True)
    return staz, val
