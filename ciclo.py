"""Un giro della raccolta: stazioni, previsioni, calcolo. Si può rilanciare quante volte si vuole.
Uso: python ciclo.py <cartella di uscita> [--se-serve]
Con --se-serve esce subito se i dati di oggi sono già pronti. Scrive «pubblica=si» in GITHUB_OUTPUT solo dopo un calcolo riuscito."""
import sys, os, json, hashlib, subprocess, urllib.request, datetime as dt
from pathlib import Path
import cumulate, stazioni
QUI = Path(__file__).resolve().parent; STATO = QUI/"stato.json"


def pronto(stato, oggi):
    """Ieri misurato e previsioni che partono da oggi."""
    return stato.get("misure") == str(oggi-dt.timedelta(days=1)) and stato.get("previsioni") == str(oggi)


def corsa_uscita(g):
    """La corsa ICON-2I delle 00 UTC di quel giorno è già in rete? Di solito esce tra le 01:45 e le 02:50 UTC."""
    u = f"https://meteohub.agenziaitaliameteo.it/nwp/ICON-2I_SURFACE_PRESSURE_LEVELS/{g:%Y%m%d}00/TOT_PREC/"
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "raccolta-previsioni/1.0"}), timeout=60) as r: return b".grib" in r.read()
    except Exception: return False


def troppo_presto(ora, uscita):
    """Prima delle 6 italiane si aspettano le previsioni di oggi: intanto arrivano anche le ultime misure di ieri."""
    return ora < 6 and not uscita()


def main():
    oggi = dt.datetime.now(stazioni.ROMA).date(); uscita = Path(sys.argv[1]).resolve(); uscita.mkdir(parents=True, exist_ok=True)
    stato = json.loads(STATO.read_text(encoding="utf-8")) if STATO.exists() else {}
    if "--se-serve" in sys.argv and pronto(stato, oggi): print("dati di oggi già pronti"); return
    if "--se-serve" in sys.argv and troppo_presto(dt.datetime.now(stazioni.ROMA).hour, lambda: corsa_uscita(oggi)): print("previsioni di oggi non ancora uscite: ci pensa il prossimo avvio"); return
    cambiati = stazioni.aggiorna(oggi)
    try: cambiati += cumulate.aggiorna(oggi)
    except Exception as e: print("Protezione civile saltata:", type(e).__name__)
    ultimo = dt.date.fromisoformat(max(f.name[:10] for f in (QUI/"stazioni").glob("*.json.gz")))
    parte, npz = ultimo+dt.timedelta(days=1), uscita.parent/"previsioni.npz"; npz.unlink(missing_ok=True)
    try: subprocess.run([sys.executable, "-W", "ignore", str(QUI/"previsioni.py"), str(parte), str(npz)], check=True, timeout=1500)
    except Exception as e: print("previsioni non disponibili:", type(e).__name__); npz.unlink(missing_ok=True)
    nuovo = {"misure": str(ultimo), "previsioni": str(parte) if npz.exists() else None,
             "regole": hashlib.sha256((QUI/"calcola.py").read_bytes()).hexdigest()[:12]}   # regole nuove: si ricalcola anche a misure invariate
    if not cambiati and nuovo == stato: print("niente di nuovo"); return
    if not npz.exists() and not cambiati and stato.get("previsioni"): print("tengo la versione pubblicata"); return
    subprocess.run([sys.executable, "-W", "ignore", str(QUI/"calcola.py"), str(uscita), *([str(npz)] if npz.exists() else [])], check=True, timeout=1500)
    STATO.write_text(json.dumps(nuovo)+"\n", encoding="utf-8"); print("fatto", nuovo)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write("pubblica=si\n")


if __name__ == "__main__": main()
