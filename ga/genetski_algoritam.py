import sys
import time

import numpy as np

from simulator import simuliraj, metrike, fitness
from promet import verzije_za_ucenje

verzije = verzije_za_ucenje()


def ocijeni(jedinka):
    tezine = (1, jedinka[0], jedinka[1])

    rezultati = []
    for verzija in verzije:

        rezultati.append(fitness(metrike(simuliraj(tezine, verzija["promet"]), verzija["promet"])))

    return np.mean(rezultati)

def random_jedinka(rng):
    return np.array([rng.uniform(0, 100), rng.uniform(0, 100)])

#def turnir(populacija, ocjene, rng):


#def krizanje(jedinka1, jedinka2, rng)

#def mutacija(jedinka, rng)


#def genetski_algoritam():
    



if __name__ == "__main__":
    jedinka = (1.0, 0.5)
    print(ocijeni(jedinka))

    #if len(sys.argv) > 1:
    #    seed = int(sys.argv[1])
    #else:
    #    seed = np.random.SeedSequence().entropy
    #print("seed:", seed)
    #rng = np.random.default_rng(seed)


    rng = np.random.default_rng(0)
    print(random_jedinka(rng))
    print(random_jedinka(rng))