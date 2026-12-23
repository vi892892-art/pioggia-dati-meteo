"""Previsioni ICON-2I (2,2 km, Agenzia ItaliaMeteo e Arpae, CC BY 4.0) dai dati aperti di MeteoHub, senza accesso.
Tre giorni interi dalla corsa delle 00 UTC: pioggia, temperatura media, minima e massima, quota del modello.
I giorni sono quelli UTC; le stazioni usano l'ora italiana, una o due ore di differenza.
Uso: python previsioni.py <AAAA-MM-GG> <uscita.npz>"""
import sys, re, tempfile, datetime as dt, urllib.request
import numpy as np, rasterio


def scarica(g, uscita):
    base = f"https://meteohub.agenziaitaliameteo.it/nwp/ICON-2I_SURFACE_PRESSURE_LEVELS/{g:%Y%m%d}00/"
    apri = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "raccolta-previsioni/1.0"}), timeout=300)
    rif = int(dt.datetime(g.year, g.month, g.day, tzinfo=dt.timezone.utc).timestamp())
    with tempfile.TemporaryDirectory() as tmp:
        def campo(v):
            nome = re.search(r'href="(ICON[^"/]+\.grib)"', apri(base+v+"/").read().decode())[1]; f = f"{tmp}/{v}.grib"
            with open(f, "wb") as o: o.write(apri(base+v+"/"+nome).read())
            with rasterio.open(f) as s:
                assert {int(s.tags(b)["GRIB_REF_TIME"]) for b in range(1, s.count+1)} == {rif}, "corsa diversa da quella chiesta"
                return s.read(), s.transform
        (H, tr), (T, _), (P, _) = campo("HSURF"), campo("T_2M"), campo("TOT_PREC")
    assert T.shape == P.shape and len(T) == 73 and np.diff(P, axis=0).min() > -.05 and -60 < T.min() and T.max() < 55, "campi ICON-2I inattesi"
    pr = np.stack([np.maximum(0, P[24*k+24]-P[24*k]) for k in range(3)]); ore = [T[24*k:24*k+24] for k in range(3)]
    np.savez_compressed(uscita, giorni=[(g+dt.timedelta(days=k)).isoformat() for k in range(3)], p=pr.astype("f4"),
                        t=np.stack([[o.mean(0), o.min(0), o.max(0)] for o in ore], 1).astype("f4"), h=H[0].astype("f4"), geo=[tr.c, tr.a, tr.f, tr.e])
    print("previsioni", g, "pioggia media", pr.mean((1, 2)).round(2))


if __name__ == "__main__": scarica(dt.date.fromisoformat(sys.argv[1]), sys.argv[2])
