# Dati meteo giornalieri

Ogni mattina scarica le misure delle stazioni italiane e le previsioni a tre giorni, stima pioggia, temperatura ed evaporazione su una griglia di 0,05 gradi e pubblica i file con GitHub Pages. Le stime tra le stazioni sono approssimate e non sono dati ufficiali.

| File | Contenuto |
|---|---|
| `stazioni.py` | misure di ieri e dei giorni mancanti dell'ultima settimana, senza accesso |
| `previsioni.py` | tre giorni di ICON-2I dalla corsa delle 00 UTC |
| `calcola.py` | stime sulla griglia, un pacchetto per regione |
| `ciclo.py` | un giro completo, ripetibile |
| `prove.py` | prove senza rete |

Pubblicati: `piogge-indice.json`, `piogge-<sha256>.json`, `meteo-v350it.json`.

## Fonti
- Misure: reti regionali e MeteoNetwork, tramite [MeteoHub](https://meteohub.agenziaitaliameteo.it/), Agenzia ItaliaMeteo, CC BY 4.0. Medie e stime sono elaborazioni.
- Previsioni: ICON-2I, Agenzia ItaliaMeteo e Arpae Emilia-Romagna, CC BY 4.0, elaborate.
- Quote: TINITALY 1.1, INGV, CC BY 4.0. Bosco: ESA WorldCover 2021, CC BY 4.0. Entrambi ridotti a 0,005 gradi.
- Confini: ISTAT, tramite geojson-italy, CC BY 4.0.
