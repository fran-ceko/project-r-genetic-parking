"""SUMO od 5:00 do 12:00 s pojačanim prometom: originalnim vožnjama dodaju se kopije postojećih vožnji.

  python ga/skaliranje_sumo.py FAKTOR stock|pravilo [MINUTA]     (FAKTOR 1.0 = zadani promet)

Kopija ima isto polazište, odredište osobe, zadani parking i vrijeme odlaska kao original,
a polazak joj je pomaknut za 0-2 min. Kod "stock" kopija ide na zadani parking (rerouteri uključeni),
kod "pravilo" parking bira pravilo s težinama TEZINE (rerouteri isključeni).
"""
import json
import os
import sys
import time

import numpy as np

from parking import data, paths
from parking.env import ParkingSim
from simulator import napravi_promet, BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA

TEZINE = (1, 0.85, 24.1)
SEED = 0

FAKTOR = float(sys.argv[1])
NACIN = sys.argv[2]
MINUTA = float(sys.argv[3]) if len(sys.argv) > 3 else 7 * 60

P = data.load_parkings()
D = data.load_demand()
promet = napravi_promet(D, P)
kapacitet = promet["kapacitet"]
hod = promet["hod"]
kandidati = promet["kandidati"]
poredak_parkinga = promet["poredak_parkinga"]
parking_ids = P.parking_id.to_numpy()
rub_parkinga = dict(zip(P.parking_id, P.edge))

# kopije vožnji
rng = np.random.default_rng(SEED)
broj_kopija = round((FAKTOR - 1) * len(D))
izvor = rng.choice(len(D), broj_kopija, replace=True)
kopije = D.iloc[izvor].copy()
kopije["red"] = izvor
kopije["veh_id"] = ["kopija_%d" % i for i in range(broj_kopija)]
kopije["depart"] = kopije.depart + rng.uniform(0, 120, broj_kopija)
kopije = kopije.sort_values("depart").reset_index(drop=True)

red_voznje = dict(zip(D.veh_id, range(len(D))))     # veh_id --> redak u D i hod
red_voznje.update(zip(kopije.veh_id, kopije.red))   # kopija ima isto odredište kao original


def pravilo(sim, veh_id):   #poziva se kad auto krene, vraca parking_id (None = ostaje zadani)
    if veh_id not in red_voznje:
        return None
    i = red_voznje[veh_id]
    tezina_hod, tezina_popunjenost, tezina_velicina = TEZINE

    def zauzetost(kandidati_za_trenutni):
        return np.array([sim.traci.parkingarea.getVehicleCount(p) + sim.pending[p] for p in parking_ids[kandidati_za_trenutni]])

    kandidati_za_trenutni = kandidati[i]
    zauzetost_kandidata = zauzetost(kandidati_za_trenutni)
    slobodni = (zauzetost_kandidata + 1) <= kapacitet[kandidati_za_trenutni] * 0.95
    pocetak = BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA
    while not slobodni.any() and pocetak < len(P):
        kandidati_za_trenutni = poredak_parkinga[i, pocetak:pocetak + BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA]
        zauzetost_kandidata = zauzetost(kandidati_za_trenutni)
        slobodni = (zauzetost_kandidata + 1) <= kapacitet[kandidati_za_trenutni] * 0.95
        pocetak += BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA
    if not slobodni.any():     # nigdje mjesta ni do 95 % -> ostaje zadani parking
        return None

    kandidati_za_trenutni = kandidati_za_trenutni[slobodni]
    zauzetost_kandidata = zauzetost_kandidata[slobodni]
    ocjena = tezina_hod * hod[i, kandidati_za_trenutni] / 1000 + tezina_popunjenost * zauzetost_kandidata / kapacitet[kandidati_za_trenutni] + tezina_velicina / kapacitet[kandidati_za_trenutni]
    return parking_ids[kandidati_za_trenutni[np.argmin(ocjena)]]


class SkaliraniSim(ParkingSim):
    """ParkingSim koji prije svakog koraka ubaci kopije čije je vrijeme polaska došlo."""

    def pripremi_kopije(self, kopije):
        self.kopije = kopije
        self.iduca_kopija = 0
        self.neuspjelo_dodavanje = 0

    def dodaj_kopije(self):
        t = self.traci
        while self.iduca_kopija < len(self.kopije) and self.kopije.depart.iat[self.iduca_kopija] <= self.time:
            k = self.kopije.iloc[self.iduca_kopija]
            self.iduca_kopija += 1
            try:
                ruta = t.simulation.findRoute(k.origin_edge, rub_parkinga[k.parking_id], vType=k.vtype).edges
                if not ruta:
                    raise ValueError("nema rute")
                t.route.add("r_" + k.veh_id, ruta)
                t.vehicle.add(k.veh_id, "r_" + k.veh_id, typeID=k.vtype, departLane="best")
                t.vehicle.setParkingAreaStop(k.veh_id, k.parking_id, until=k.until)
            except Exception:
                self.neuspjelo_dodavanje += 1

    def simulationStep(self):
        self.dodaj_kopije()
        self._step()


def pokreni(sim, minutes, policy):
    # kao ParkingSim.run, ali se prije svakog koraka dodaju kopije
    t = sim.traci
    sim._step = t.simulationStep
    t_step = sim.simulationStep
    end = sim.time + minutes * 60
    for v in t.vehicle.getIDList():
        if t.vehicle.getStopState(v) == 0:
            sim._decide(v, policy)
    next_log = sim.time
    while sim.time < end:
        if sim.time >= next_log:
            sim._log_occupancy()
            next_log += 60
        t_step()
        for v in t.simulation.getArrivedIDList():
            sim._deferred.pop(v, None)
        sim._process_deferred()
        for v in t.simulation.getDepartedIDList():
            sim._decide(v, policy)
        for v in t.simulation.getParkingStartingVehiclesIDList():
            stops = t.vehicle.getStops(v, 1)
            pid = stops[0].stoppingPlaceID if stops else None
            if v in sim._target:
                sim.pending[sim._target.pop(v)] -= 1
            if v in sim._veh_rows:
                sim._veh_rows[v].update(parked_at=pid, parked_time=sim.time)
    sim._log_occupancy()


def metrike_sumo(occ, veh):
    kraj = occ[occ.time == occ.time.max()].set_index("parking_id").loc[parking_ids]
    zauzetost = kraj.occupancy.to_numpy()
    omjer = zauzetost / kapacitet
    nase = veh[veh.veh_id.isin(red_voznje)]
    parkirani = nase.dropna(subset=["parked_at"])
    indeks = {p: j for j, p in enumerate(parking_ids)}
    pjesacenje = hod[parkirani.veh_id.map(red_voznje).to_numpy().astype(int), parkirani.parked_at.map(indeks).to_numpy()]
    return dict(
        faktor=FAKTOR, nacin=NACIN, voznji=len(D) + broj_kopija,
        prepuni=int((omjer > 1).sum()),
        puni=int((omjer >= 0.95).sum()),
        prazni=int((zauzetost == 0).sum()),
        std_omjera=round(float(omjer.std()), 3),
        max_omjer=round(float(omjer.max()), 3),
        hod_prosjek=round(float(pjesacenje.mean())),
        hod_p95=round(float(np.percentile(pjesacenje, 95))),
        parkirano=len(parkirani),
        na_zadanom_ili_odabranom=int((parkirani.parked_at == parkirani.assigned).sum()),
        nije_parkirano=len(nase) - len(parkirani),
    )


if __name__ == "__main__":
    t0 = time.time()
    sim = SkaliraniSim(hour=5, rerouters=(NACIN == "stock"))
    sim.pripremi_kopije(kopije)
    pokreni(sim, MINUTA, pravilo if NACIN == "pravilo" else None)
    occ, veh = sim.occupancy_log, sim.vehicle_log
    neuspjelo, preusmjeravanja = sim.neuspjelo_dodavanje, sim.failed_reroutes
    sim.close()

    mapa = os.path.join(paths.OUT_DIR, "skaliranje")
    os.makedirs(mapa, exist_ok=True)
    oznaka = "x%.2f_%s_%gmin" % (FAKTOR, NACIN, MINUTA)
    occ.to_csv(os.path.join(mapa, "occupancy_%s.csv" % oznaka), index=False)
    veh.to_csv(os.path.join(mapa, "vehicles_%s.csv" % oznaka), index=False)
    rez = metrike_sumo(occ, veh)
    rez.update(neuspjelo_dodavanje=neuspjelo, neuspjelih_preusmjeravanja=preusmjeravanja,
               trajanje_s=round(time.time() - t0))
    with open(os.path.join(mapa, "rezultat_%s.json" % oznaka), "w") as f:
        json.dump(rez, f)
    print(rez)
