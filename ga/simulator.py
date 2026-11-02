import numpy as np

from parking import data


BROJ_NAJBLIŽIH_PROMATRANIH_PARKINGA = 8

P = data.load_parkings()
D = data.load_demand()
kapacitet = P.capacity.to_numpy()
hod = data.walk_distances(D, P)
n = len(D)

kandidati = np.argsort(hod, axis=1) [:, :BROJ_NAJBLIŽIH_PROMATRANIH_PARKINGA]     #sortiramo i uzimamo k najblizik parkinga za svaku vožnju --> dobijemo indekse

def metrike(dodjela):   #saljemo sve voznje i racunamo metriku za njih
    zauzetost = np.bincount(dodjela, minlength=len(P))
    omjer = zauzetost / kapacitet
    pjesacenje = []
    for i in range(n):
        pjesacenje.append(hod[i, dodjela[i]])
    pjesacenje = np.array(pjesacenje)
    return dict(
        prepuni=int((omjer > 1).sum()),
        vozila_viska=int(np.maximum(zauzetost - kapacitet, 0).sum()),
        puni=int((omjer >= 0.95).sum()),
        prazni=int((zauzetost == 0).sum()),
        std_omjera=round(float(omjer.std()), 3),
        hod_prosjek=round(float(pjesacenje.mean())),
        hod_p95=round(float(np.percentile(pjesacenje, 95))),
    )