import numpy as np

from parking import data


BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA = 8

P = data.load_parkings()
D = data.load_demand()
kapacitet = P.capacity.to_numpy()
hod = data.walk_distances(D, P)
n = len(D)

kandidati = np.argsort(hod, axis=1) [:, :BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA]     #sortiramo i uzimamo k najblizik parkinga za svaku voZnju --> dobijemo indekse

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

dolazak = (D.depart + D.est_travel_time).to_numpy()
odlazak = D.until.to_numpy()

redoslijed = np.argsort(dolazak)       # auti sortirani po vremenu dolaska
red_odlazaka = np.argsort(odlazak)     # auti sortirani po vremenu odlaska

def simuliraj(tezine):
    tezina_hod, tezina_popunjenost = tezine
    zauzetost_parkinga = np.zeros(len(P), dtype = 0)
    dodjela = np.zeros(n, dtype=int)
    iduci_auto_koji_odlazi = 0

    for trenutno_rasporedujemo in redoslijed:

        #oslobodi mjesta auta koji su otisli
        while iduci_auto_koji_odlazi < n and odlazak[iduci_auto_koji_odlazi] >= dolazak[trenutno_rasporedujemo]:
            zauzetost_parkinga[dodjela[iduci_auto_koji_odlazi]] -= 1
            iduci_auto_koji_odlazi += 1

        kandidati_za_trenutni = kandidati[trenutno_rasporedujemo]
        slobodni = kandidati_za_trenutni[(zauzetost_parkinga[kandidati_za_trenutni] + 1) <= kapacitet[kandidati_za_trenutni] * 0.95]




if __name__ == "__main__":
    for tezine in [(1, 0), (1, 0.5), (1, 1), (1, 2), (1, 5)]:
        print(tezine, metrike(simuliraj(tezine)))