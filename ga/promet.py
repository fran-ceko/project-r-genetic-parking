import numpy as np
import pandas as pd

from parking import data
from simulator import napravi_promet, simuliraj, metrike, fitness


BROJ_ZA_UCENJE = 10
BROJ_ZA_TEST = 5
SEED_UCENJE = 1
SEED_TEST = 2

MIN_UDIO_VOZILA, MAX_UDIO_VOZILA = 0.7, 1.5
POMAK_VREMENA_STD = 10 * 60     # s
MAX_ZATVORENIH = 10


def promijeni_broj_vozila(D, udio, rng):    #manje vozila = nasumicni dio, vise vozila = dodane kopije postojecih voznji
    broj = round(len(D) * udio)
    if broj <= len(D):
        return D.iloc[rng.choice(len(D), broj, replace=False)].reset_index(drop=True)
    kopije = D.iloc[rng.choice(len(D), broj - len(D), replace=True)].copy()
    kopije["veh_id"] = [v + "_kopija_%d" % i for i, v in enumerate(kopije.veh_id)]
    return pd.concat([D, kopije], ignore_index=True)


def pomakni_vremena(D, rng):    #polazak i odlazak istog auta pomicemo za isto vrijeme
    pomak = rng.normal(0, POMAK_VREMENA_STD, len(D))
    D = D.copy()
    D["depart"] = D.depart + pomak
    D["until"] = D.until + pomak
    return D


def zatvori_parkinge(P, broj, rng):     #zatvoreni parkinzi se izbacuju, kapacitet 0 bi davao dijeljenje s nulom
    zatvoreni = rng.choice(len(P), broj, replace=False)
    return P.drop(index=P.index[zatvoreni]).reset_index(drop=True)


def napravi_verziju(D, P, rng):
    udio = rng.uniform(MIN_UDIO_VOZILA, MAX_UDIO_VOZILA)
    broj_zatvorenih = int(rng.integers(0, MAX_ZATVORENIH + 1))
    nove_voznje = pomakni_vremena(promijeni_broj_vozila(D, udio, rng), rng)
    novi_parkinzi = zatvori_parkinge(P, broj_zatvorenih, rng)
    return dict(udio=udio, zatvoreno=broj_zatvorenih, promet=napravi_promet(nove_voznje, novi_parkinzi))


def napravi_verzije(broj, SEED):
    D = data.load_demand()
    P = data.load_parkings()
    rng = np.random.default_rng(SEED)
    return [napravi_verziju(D, P, rng) for _ in range(broj)]


def verzije_za_ucenje():
    return napravi_verzije(BROJ_ZA_UCENJE, SEED_UCENJE)


def verzije_za_test():
    return napravi_verzije(BROJ_ZA_TEST, SEED_TEST)


if __name__ == "__main__":
    print("ucenje")
    for v in verzije_za_ucenje():
        promet = v["promet"]
        m = metrike(simuliraj((1, 0.7, 16.8), promet), promet)
        print("  udio %.2f, vozila %d, zatvoreno %d, mjesta %d, fitness %.1f" % (
            v["udio"], len(promet["dolazak"]), v["zatvoreno"], promet["kapacitet"].sum(), fitness(m)), m)

    #na testnim verzijama se nista ne pokrece dok ne odaberemo konacne tezine
    print("test")
    for v in verzije_za_test():
        promet = v["promet"]
        print("  udio %.2f, vozila %d, zatvoreno %d, mjesta %d" % (
            v["udio"], len(promet["dolazak"]), v["zatvoreno"], promet["kapacitet"].sum()))
