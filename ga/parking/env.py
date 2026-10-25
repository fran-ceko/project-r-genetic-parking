"""Pokretanje MoST simulacije od spremljenog stanja uz vlastitu dodjelu parkinga.

    sim = ParkingSim(hour=8)                       # libsumo, bez GUI-ja (najbrže)
    sim.run(minutes=60, policy=moja_politika)      # policy(sim, veh_id) -> parking_id ili None
    sim.occupancy_log  # DataFrame: time, parking_id, occupancy, capacity
    sim.vehicle_log    # DataFrame: veh_id, decided_at, assigned, parked_at, parked_time

S gui=True oznake parkinga u sumo-gui mijenjaju boju po popunjenosti (svakih log_every s).

Politika se poziva kad vozilo s parkingom krene (i jednom na početku za vozila koja su
u hour:00 već na putu). Vraćanje None ostavlja originalni parking.
"""
import os

import pandas as pd

from . import data, paths
from .data import STOP_PARKING_AREA

_ADD_NO_REROUTERS = ",".join("in/add/" + f for f in [
    "most.poly.xml", "most.busstops.add.xml", "most.trainstops.add.xml",
    "most.parking.norerouters.add.xml", "basic.vType.xml"])


class ParkingSim:
    def __init__(self, hour, rerouters=True, gui=False, seed=42, extra_args=()):
        """rerouters=False isključuje SUMO-ovo automatsko preusmjeravanje s punih parkinga
        (tada vozilo čeka na punom parkingu - dobro za strogu provjeru vlastite dodjele)."""
        if gui:
            import traci
            binary = os.path.join(os.environ.get("SUMO_HOME", ""), "bin", "sumo-gui")
            cfg = "most.gui.sumocfg"
        else:
            import libsumo as traci
            binary, cfg = "sumo", "most.sumocfg"
        self.traci = traci
        self.gui = gui
        args = [binary, "-c", os.path.join(paths.SCENARIO, cfg), "--load-state", paths.state_file(hour),
                "--seed", str(seed), "--no-step-log", "--verbose", "false", "--no-warnings",
                "--log", os.devnull]
        if not rerouters:
            args += ["--additional-files", _ADD_NO_REROUTERS + (",in/add/most.parking.markers.add.xml" if gui else "")]
        cwd = os.getcwd()
        os.chdir(paths.SCENARIO)  # relativne putanje u .sumocfg
        try:
            traci.start(args + list(extra_args))
        finally:
            os.chdir(cwd)

        parkings = data.load_parkings()
        self.capacity = dict(zip(parkings.parking_id, parkings.capacity))
        self.parking_ids = list(parkings.parking_id)
        self._parking_edge = dict(zip(parkings.parking_id, parkings.edge))
        self.demand = data.load_demand().set_index("veh_id")
        self.pending = {p: 0 for p in self.parking_ids}  # vozila na putu prema parkingu
        self._target = {}
        self._deferred = {}  # vozila na raskrižju, preusmjeravaju se kad izađu na običan rub
        self.failed_reroutes = 0
        self._occ_rows, self._veh_rows = [], {}

    # ------------------------------------------------------------ stanje

    @property
    def time(self):
        return self.traci.simulation.getTime()

    def occupancy(self):
        """{parking_id: broj parkiranih vozila}"""
        return {p: self.traci.parkingarea.getVehicleCount(p) for p in self.parking_ids}

    def next_parking(self, veh_id):
        for s in self.traci.vehicle.getStops(veh_id):
            if s.stopFlags & STOP_PARKING_AREA:
                return s.stoppingPlaceID
        return None

    def assign(self, veh_id, parking_id):
        """Preusmjeri vozilo na parking (SUMO preračuna rutu)."""
        self._set_target(veh_id, parking_id)
        if parking_id == self.next_parking(veh_id):
            return
        # Preusmjeravanje dok je vozilo unutar raskrižja (interni rub ':...') SUMO ne preračuna
        # rutu, a stop promijeni -> segfault kasnije. Zato čekamo da izađe na običan rub.
        if self.traci.vehicle.getRoadID(veh_id).startswith(":"):
            self._deferred[veh_id] = parking_id
            return
        old = self.next_parking(veh_id)
        self.traci.vehicle.rerouteParkingArea(veh_id, parking_id)
        t = self.traci.vehicle
        if self._parking_edge[parking_id] not in t.getRoute(veh_id)[t.getRouteIndex(veh_id):]:
            # sigurnosna provjera: ruta ne vodi do novog parkinga -> vrati staro
            self.failed_reroutes += 1
            t.rerouteParkingArea(veh_id, old)
            self._set_target(veh_id, old)

    def _process_deferred(self):
        for veh_id, parking_id in list(self._deferred.items()):
            if veh_id not in self._target:  # u međuvremenu parkirano ili nestalo
                del self._deferred[veh_id]
            elif not self.traci.vehicle.getRoadID(veh_id).startswith(":"):
                del self._deferred[veh_id]
                self.assign(veh_id, parking_id)

    def _set_target(self, veh_id, parking_id):
        old = self._target.get(veh_id)
        if old is not None:
            self.pending[old] -= 1
        self._target[veh_id] = parking_id
        self.pending[parking_id] += 1

    # ------------------------------------------------------------ petlja

    def _decide(self, veh_id, policy):
        current = self.next_parking(veh_id)
        if current is None:
            return
        choice = policy(self, veh_id) if policy else None
        if choice is not None and choice != current:
            self.assign(veh_id, choice)
        else:
            self._set_target(veh_id, current)
        self._veh_rows[veh_id] = dict(veh_id=veh_id, decided_at=self.time, original=current,
                                      assigned=self._target[veh_id], parked_at=None, parked_time=None)

    def run(self, minutes=60, policy=None, log_every=60):
        t = self.traci
        end = self.time + minutes * 60
        for v in t.vehicle.getIDList():
            if t.vehicle.getStopState(v) == 0:  # nije parkiran -> na putu
                self._decide(v, policy)
        next_log = self.time
        while self.time < end:
            if self.time >= next_log:
                self._log_occupancy()
                next_log += log_every
            t.simulationStep()
            for v in t.simulation.getArrivedIDList():
                self._deferred.pop(v, None)
            self._process_deferred()
            for v in t.simulation.getDepartedIDList():
                self._decide(v, policy)
            for v in t.simulation.getParkingStartingVehiclesIDList():
                stops = t.vehicle.getStops(v, 1)
                pid = stops[0].stoppingPlaceID if stops else None
                if v in self._target:
                    self.pending[self._target.pop(v)] -= 1
                if v in self._veh_rows:
                    self._veh_rows[v].update(parked_at=pid, parked_time=self.time)
        self._log_occupancy()

    def _log_occupancy(self):
        tm = self.time
        for p, n in self.occupancy().items():
            self._occ_rows.append(dict(time=tm, parking_id=p, occupancy=n, capacity=self.capacity[p]))
            if self.gui:
                self._color_marker(p, n)

    def _color_marker(self, parking_id, n):
        """U sumo-gui oboji oznaku parkinga po popunjenosti (plavo -> crveno kad je pun)."""
        from .viz import ratio_rgb
        poi = "P_" + parking_id
        self.traci.poi.setColor(poi, ratio_rgb(n / self.capacity[parking_id]) + (255,))
        self.traci.poi.setType(poi, "%s %d/%d" % (parking_id, n, self.capacity[parking_id]))

    @property
    def occupancy_log(self):
        return pd.DataFrame(self._occ_rows)

    @property
    def vehicle_log(self):
        return pd.DataFrame(list(self._veh_rows.values()))

    def close(self):
        self.traci.close()


# ---------------------------------------------------------------- primjeri politika

def policy_original(sim, veh_id):
    """Ne mijenja ništa (originalni parking + SUMO rerouteri ako su uključeni)."""
    return None


def policy_from_assignment(assignment):
    """Politika iz gotove dodjele {veh_id: parking_id} (npr. rješenje GA-a)."""
    return lambda sim, veh_id: assignment.get(veh_id)
