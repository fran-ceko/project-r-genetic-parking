import numpy as np

from parking import data


BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA = 8

def napravi_promet(D, P):    #sve sto simulaciji treba za jednu verziju prometa
    hod = data.walk_distances(D, P)
    poredak_parkinga = np.argsort(hod, axis=1)     #svi parkinzi za svaku voznju sortirani od najblizeg
    dolazak = (D.depart + D.est_travel_time).to_numpy()
    odlazak = D.until.to_numpy()
    return dict(
        kapacitet=P.capacity.to_numpy(),
        hod=hod,
        poredak_parkinga=poredak_parkinga,
        kandidati=poredak_parkinga[:, :BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA],     #sortiramo i uzimamo k najblizik parkinga za svaku voZnju --> dobijemo indekse
        dolazak=dolazak,
        odlazak=odlazak,
        redoslijed=np.argsort(dolazak),       # auti sortirani po vremenu dolaska
        red_odlazaka=np.argsort(odlazak),     # auti sortirani po vremenu odlaska
    )

def najveca_zauzetost(dodjela, promet):   #najveci broj auta istovremeno na svakom parkingu
    n = len(dodjela)
    vremena = np.concatenate([promet["dolazak"], promet["odlazak"]])
    promjene = np.concatenate([np.ones(n, dtype=int), -np.ones(n, dtype=int)])
    parkinzi = np.concatenate([dodjela, dodjela])
    trenutno = np.zeros(len(promet["kapacitet"]), dtype=int)
    najveca = np.zeros(len(promet["kapacitet"]), dtype=int)
    for dogadaj in np.lexsort((promjene, vremena)):     #kod istog vremena prvo odlazak, kao u simuliraj
        parking = parkinzi[dogadaj]
        trenutno[parking] += promjene[dogadaj]
        najveca[parking] = max(najveca[parking], trenutno[parking])
    return najveca

def metrike(dodjela, promet):   #saljemo sve voznje i racunamo metriku za njih
    kapacitet = promet["kapacitet"]
    hod = promet["hod"]
    n = len(dodjela)
    zauzetost = najveca_zauzetost(dodjela, promet)
    omjer = zauzetost / kapacitet
    pjesacenje = []
    for i in range(n):
        pjesacenje.append(hod[i, dodjela[i]])
    pjesacenje = np.array(pjesacenje)
    return dict(
        prepuni=int((omjer > 1).sum()),
        vozila_viska=int(np.maximum(zauzetost - kapacitet, 0).sum()),
        puni=int((zauzetost + 1 > kapacitet * 0.95).sum()),
        prazni=int((zauzetost == 0).sum()),
        std_omjera=round(float(omjer.std()), 3),
        hod_prosjek=round(float(pjesacenje.mean())),
        hod_p95=round(float(np.percentile(pjesacenje, 95))),
    )

def simuliraj(tezine, promet):
    tezina_hod, tezina_popunjenost, tezina_velicina = tezine
    kapacitet = promet["kapacitet"]
    hod = promet["hod"]
    poredak_parkinga = promet["poredak_parkinga"]
    kandidati = promet["kandidati"]
    dolazak = promet["dolazak"]
    odlazak = promet["odlazak"]
    redoslijed = promet["redoslijed"]
    red_odlazaka = promet["red_odlazaka"]
    n = len(dolazak)
    broj_parkinga = len(kapacitet)

    zauzetost_parkinga = np.zeros(broj_parkinga, dtype=int)
    dodjela = np.zeros(n, dtype=int)
    iduci_auto_koji_odlazi = 0

    for trenutno_rasporedujemo in redoslijed:

        #oslobodi mjesta auta koji su otisli
        while iduci_auto_koji_odlazi < n and odlazak[red_odlazaka[iduci_auto_koji_odlazi]] <= dolazak[trenutno_rasporedujemo]:
            zauzetost_parkinga[dodjela[red_odlazaka[iduci_auto_koji_odlazi]]] -= 1
            iduci_auto_koji_odlazi += 1

        kandidati_za_trenutni = kandidati[trenutno_rasporedujemo]
        slobodni = kandidati_za_trenutni[(zauzetost_parkinga[kandidati_za_trenutni] + 1) <= kapacitet[kandidati_za_trenutni] * 0.95]

        #ako nijedan od k najblizih nije slobodan gledaj iducih k najblizih
        pocetak = BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA
        while len(slobodni) == 0 and pocetak < broj_parkinga:
            kandidati_za_trenutni = poredak_parkinga[trenutno_rasporedujemo, pocetak:pocetak + BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA]
            slobodni = kandidati_za_trenutni[(zauzetost_parkinga[kandidati_za_trenutni] + 1) <= kapacitet[kandidati_za_trenutni] * 0.95]
            pocetak += BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA

        ocjena = tezina_hod * hod[trenutno_rasporedujemo, slobodni] / 1000 + tezina_popunjenost * zauzetost_parkinga[slobodni] / kapacitet[slobodni] + tezina_velicina / kapacitet[slobodni]
        odabrani = slobodni[np.argmin(ocjena)]

        zauzetost_parkinga[odabrani] += 1
        dodjela[trenutno_rasporedujemo] = odabrani

    return dodjela

def fitness(metrika):
    metara_za_1_posto = 5
    return metrika["hod_prosjek"] + metara_za_1_posto * 100 * metrika["std_omjera"] + 1000 * metrika["vozila_viska"]


if __name__ == "__main__":
    promet = napravi_promet(data.load_demand(), data.load_parkings())
    for tezine in [(1, 0, 0), (1, 0.5, 0), (1, 1.2, 0), (1, 1.2, 1.2), (1, 0.7, 16.8)]:
        m = metrike(simuliraj(tezine, promet), promet)
        print(tezine, fitness(m), m)