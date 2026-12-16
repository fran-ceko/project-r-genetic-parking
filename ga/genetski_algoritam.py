import argparse

import numpy as np

from parking import data
from simulator import simuliraj, metrike, fitness, napravi_promet
from promet import verzije_za_ucenje, verzije_za_test

verzije = verzije_za_ucenje()

VJEROJATNOST_MUTACIJE = 0.3     # za svaki gen posebno
SIGMA_MUTACIJE = [0.5, 10.0]    # std normalnog pomaka za svaki gen (tezina_popunjenost, tezina_velicina)
MAX_TEZINA = 100
VELICINA_TURNIRA = 3
VELICINA_POPULACIJE = 20
BROJ_GENERACIJA = 20             # zadano, moze se promijeniti s --generacije
BROJ_ELITNIH = 2


def ocijeni(jedinka):
    tezine = (1, jedinka[0], jedinka[1])

    rezultati = []
    for verzija in verzije:

        rezultati.append(fitness(metrike(simuliraj(tezine, verzija["promet"]), verzija["promet"])))

    return np.mean(rezultati)

def random_jedinka(rng):     #tezina_popunjenost iz uzeg raspona jer joj je optimum oko 1
    return np.array([rng.uniform(0, 20), rng.uniform(0, 100)])

def turnir(populacija, ocjene, rng):     #od nekoliko nasumicnih jedinki pobjeduje ona s najmanjim fitnessom
    sudionici = rng.choice(len(populacija), VELICINA_TURNIRA, replace=False)     #indeksi nasumicno odabranih jedinki
    ocjene_sudionika = ocjene[sudionici]
    najbolji = np.argmin(ocjene_sudionika)      #koji od sudionika ima najmanji fitness
    pobjednik = sudionici[najbolji]             #njegov indeks u cijeloj populaciji
    return populacija[pobjednik]


def krizanje(jedinka1, jedinka2, rng):     #svaki gen djeteta je nasumicna tocka izmedu gena roditelja
    udio = rng.uniform(0, 1, len(jedinka1))     #za svaki gen koliki dio uzimamo od prvog roditelja
    dijete = udio * jedinka1 + (1 - udio) * jedinka2
    return dijete

def mutacija(jedinka, rng):     #nekim genima dodajemo normalno distribuiran pomak
    nova = jedinka.copy()
    for i in range(len(nova)):
        if rng.uniform(0, 1) < VJEROJATNOST_MUTACIJE:
            pomak = rng.normal(0, SIGMA_MUTACIJE[i])     #mali pomaci su cesci, veliki rjedi
            nova[i] = nova[i] + pomak
            nova[i] = max(min(nova[i], MAX_TEZINA), 0)     #tezina mora ostati izmedu 0 i 100
    return nova


def genetski_algoritam(rng, broj_generacija):
    #pocetna populacija
    populacija = []
    for _ in range(VELICINA_POPULACIJE):
        populacija.append(random_jedinka(rng))
    populacija = np.array(populacija)

    ocjene = []
    for jedinka in populacija:
        ocjene.append(ocijeni(jedinka))
    ocjene = np.array(ocjene)

    for generacija in range(broj_generacija):
        poredak = np.argsort(ocjene)    #indeksi jedinki od najbolje prema najgoroj
        najbolja = populacija[poredak[0]]
        print("generacija %2d: najbolji fitness %.1f, prosjek %.1f, tezine (1, %.2f, %.2f)" % (
            generacija, ocjene[poredak[0]], ocjene.mean(), najbolja[0], najbolja[1]), flush=True)

        #najbolje jedinke prelaze nepromijenjene, ne treba ih ponovno ocjenjivati
        elita = populacija[poredak[:BROJ_ELITNIH]]
        ocjene_elite = ocjene[poredak[:BROJ_ELITNIH]]

        #ostatak nove generacije su djeca: turnir + turnir -> krizanje -> mutacija
        djeca = []
        while len(djeca) < VELICINA_POPULACIJE - BROJ_ELITNIH:
            roditelj1 = turnir(populacija, ocjene, rng)
            roditelj2 = turnir(populacija, ocjene, rng)
            dijete = krizanje(roditelj1, roditelj2, rng)
            dijete = mutacija(dijete, rng)
            djeca.append(dijete)
        djeca = np.array(djeca)

        ocjene_djece = []
        for dijete in djeca:
            ocjene_djece.append(ocijeni(dijete))
        ocjene_djece = np.array(ocjene_djece)

        populacija = np.concatenate([elita, djeca])
        ocjene = np.concatenate([ocjene_elite, ocjene_djece])

    najbolji = np.argmin(ocjene)
    return populacija[najbolji], ocjene[najbolji]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Genetski algoritam za tezine pravila odabira parkinga.")
    parser.add_argument("--seed", type=int, help="seed za ponovljivost (zadano: nasumican)")
    parser.add_argument("--generacije", type=int, default=BROJ_GENERACIJA, help="broj generacija (zadano: 20)")
    args = parser.parse_args()

    if args.seed is not None:
        seed = args.seed
    else:
        seed = np.random.SeedSequence().entropy
    print("seed:", seed)
    rng = np.random.default_rng(seed)

    najbolja, fitness_najbolje = genetski_algoritam(rng, args.generacije)
    tezine = (1, najbolja[0], najbolja[1])
    print("najbolje tezine (1, %.2f, %.2f), fitness na ucenju %.1f" % (najbolja[0], najbolja[1], fitness_najbolje))

    #provjera na 5 verzija prometa koje GA nije vidio tijekom ucenja
    rezultati_test = []
    for verzija in verzije_za_test():
        rezultati_test.append(fitness(metrike(simuliraj(tezine, verzija["promet"]), verzija["promet"])))
    print("test (5 novih verzija): prosjecni fitness %.1f" % np.mean(rezultati_test))

    #usporedba na originalnom prometu: zadani plan, stock (SUMO) i pravilo s najboljim tezinama
    D = data.load_demand()
    P = data.load_parkings()
    original = napravi_promet(D, P)
    indeks_parkinga = {p: i for i, p in enumerate(P.parking_id)}

    #zadani plan: svako auto na svoj parking iz scenarija, bez preusmjeravanja
    zadani = metrike(D.parking_id.map(indeks_parkinga).to_numpy(), original)

    #stock: stvarno stanje u SUMO-u u 12:00, nakon sto su rerouteri preusmjerili auta
    stanje = data.load_state_snapshot(12)
    stanje = stanje[stanje.status == "parked"]
    zauzetost = np.bincount(stanje.parking_id.map(indeks_parkinga), minlength=len(P))
    omjer = zauzetost / original["kapacitet"]
    red_voznje = dict(zip(D.veh_id, range(len(D))))
    nasa_auta = stanje[stanje.veh_id.isin(red_voznje)]     #samo auta iz demand.csv, za njih znamo odrediste
    pjesacenje = original["hod"][nasa_auta.veh_id.map(red_voznje).to_numpy(),
                                 nasa_auta.parking_id.map(indeks_parkinga).to_numpy()]
    stock = dict(vozila_viska=0, puni=int((omjer >= 0.95).sum()), prazni=int((zauzetost == 0).sum()),
                 std_omjera=round(float(omjer.std()), 3), hod_prosjek=round(float(pjesacenje.mean())),
                 hod_p95=round(float(np.percentile(pjesacenje, 95))))

    pravilo = metrike(simuliraj(tezine, original), original)

    print("\nusporedba na originalnom prometu (u 12:00):")
    print("%-28s %8s %5s %7s %6s %7s %7s" % ("", "visak", "puni", "prazni", "std", "hod", "hod p95"))
    for ime, m in [("zadani plan (nemoguc)", zadani), ("stock (SUMO, rerouteri)", stock),
                   ("pravilo (brzi model)", pravilo)]:
        print("%-28s %8d %5d %7d %6.3f %5d m %5d m" % (
            ime, m["vozila_viska"], m["puni"], m["prazni"], m["std_omjera"], m["hod_prosjek"], m["hod_p95"]))
    print("fitness pravila na originalu: %.1f" % fitness(pravilo))
