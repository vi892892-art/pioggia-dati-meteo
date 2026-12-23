"""Un giro della raccolta: stazioni, previsioni, calcolo. Si può rilanciare quante volte si vuole.
Uso: python ciclo.py <cartella di uscita> [--se-serve]
Con --se-serve esce subito se i dati di oggi sono già pronti. Scrive «pubblica=si» in GITHUB_OUTPUT solo dopo un calcolo riuscito."""
import sys, os, json, hashlib, subprocess, datetime as dt
from pathlib import Path
import stazioni
QUI = Path(__file__).resolve().parent; STATO = QUI/"stato.json"


def pronto(stato, oggi):
    """Ieri misurato e previsioni che partono da oggi."""
    return stato.get("misure") == str(oggi-dt.timedelta(days=1)) and stato.get("previsioni") == str(oggi)


def main():
    oggi = dt.datetime.now(stazioni.ROMA).date(); uscita = Path(sys.argv[1]).resolve(); uscita.mkdir(parents=True, exist_ok=True)
    stato = json.loads(STATO.read_text(encoding="utf-8")) if STATO.exists() else {}
    if "--se-serve" in sys.argv and pronto(stato, oggi): print("dati di oggi già pronti"); return
    cambiati = stazioni.aggiorna(oggi)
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
