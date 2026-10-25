"""Statički podaci scenarija: parkinzi, potražnja (vožnje autom do parkinga) i udaljenosti.

extract_*() funkcije čitaju originalne SUMO XML datoteke (sporo, ~1 min zbog mreže),
a load_*() čitaju već izvezene CSV/NPY datoteke iz ga/data/ (brzo).
Izvoz se pokreće s:  python ga/extract_data.py
"""
import os
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

from . import paths

# Bit u StopData.stopFlags koji označava zaustavljanje na parkingAreai.
STOP_PARKING_AREA = 64


# ---------------------------------------------------------------- izvoz iz XML-a

def _load_net():
    import sumolib
    return sumolib.net.readNet(paths.NET, withInternal=False)


def extract_parkings(net):
    """Parkinzi: id, rub, kapacitet, x/y koordinate."""
    from sumolib.geomhelper import positionAtShapeOffset
    rows = []
    for pa in ET.parse(paths.PARKING_ADD).getroot().iter("parkingArea"):
        lane = net.getLane(pa.get("lane"))
        pos = min((float(pa.get("startPos")) + float(pa.get("endPos"))) / 2, lane.getLength())
        x, y = positionAtShapeOffset(lane.getShape(), pos)
        rows.append(dict(parking_id=pa.get("id"), edge=lane.getEdge().getID(), lane=lane.getID(),
                         capacity=int(pa.get("roadsideCapacity")), x=x, y=y))
    return pd.DataFrame(rows)


def extract_net_lines(net):
    """Oblik cestovne mreže kao lista segmenata (za pozadinu karte)."""
    segs = []
    for e in net.getEdges():
        if e.allows("passenger"):
            shp = e.getShape()
            segs.extend(zip(shp[:-1], shp[1:]))
    return np.array(segs, dtype=np.float32)


def extract_neighbors():
    """Rerouter liste iz scenarija: za svaki parking alternativni parkinzi poredani po udaljenosti."""
    rows = []
    for rr in ET.parse(paths.PARKING_ADD).getroot().iter("rerouter"):
        for rank, alt in enumerate(rr.iter("parkingAreaReroute")):
            rows.append(dict(parking_id=rr.get("id"), rank=rank, alt_parking_id=alt.get("id")))
    return pd.DataFrame(rows)


def extract_demand(net):
    """Sve vožnje (auto/motor) koje završavaju na parkingu.

    Stupci:
      veh_id, person_id, vtype, depart (s, polazak osobe), until (s, odlazak s parkinga),
      parking_id (originalno dodijeljen parking), origin_edge, dest_edge (krajnje odredište osobe
      nakon hoda), route_length (m), est_travel_time (s, slobodni tok), dest_x, dest_y
    """
    vehicles, persons = {}, {}
    for _, el in ET.iterparse(paths.PEDESTRIAN_ROU, events=("end",)):
        if el.tag == "vehicle":
            stop = el.find("stop")
            if stop is not None and stop.get("parkingArea"):
                edges = el.find("route").get("edges").split()
                vehicles[el.get("id")] = dict(vtype=el.get("type"), parking_id=stop.get("parkingArea"),
                                              until=float(stop.get("until")), edges=edges)
            el.clear()
        elif el.tag == "person":
            ride = el.find("ride")
            if ride is not None:
                walks = el.findall("walk")
                dest = walks[-1].get("edges").split()[-1] if walks else ride.get("to")
                persons[ride.get("lines")] = dict(person_id=el.get("id"), depart=float(el.get("depart")),
                                                  dest_edge=dest)
            el.clear()

    rows = []
    for vid, v in vehicles.items():
        p = persons.get(vid)
        if p is None:
            continue
        length = tt = 0.0
        for e in v["edges"]:
            if net.hasEdge(e):
                edge = net.getEdge(e)
                length += edge.getLength()
                tt += edge.getLength() / max(edge.getSpeed(), 1.0)
        dx, dy = _edge_center(net, p["dest_edge"])
        rows.append(dict(veh_id=vid, person_id=p["person_id"], vtype=v["vtype"], depart=p["depart"],
                         until=v["until"], parking_id=v["parking_id"], origin_edge=v["edges"][0],
                         dest_edge=p["dest_edge"], route_length=length, est_travel_time=tt,
                         dest_x=dx, dest_y=dy))
    return pd.DataFrame(rows).sort_values("depart").reset_index(drop=True)


def _edge_center(net, edge_id):
    if not net.hasEdge(edge_id):
        return np.nan, np.nan
    shape = net.getEdge(edge_id).getShape()
    return shape[len(shape) // 2]


def extract_state_snapshots():
    """Za svako spremljeno stanje: koja vozila stoje na kojem parkingu i koja su na putu do parkinga.

    Stupci: hour, veh_id, parking_id, status ('parked' ili 'driving').
    """
    import libsumo as traci
    rows = []
    for h in paths.HOURS:
        if not os.path.exists(paths.state_file(h)):
            continue
        traci.start(["sumo", "-c", os.path.join(paths.SCENARIO, "most.sumocfg"),
                     "--load-state", paths.state_file(h), "--no-step-log", "--verbose", "false",
                     "--log", os.devnull, "--no-warnings"])
        parked = set()
        for pid in traci.parkingarea.getIDList():
            for vid in traci.parkingarea.getVehicleIDs(pid):
                rows.append(dict(hour=h, veh_id=vid, parking_id=pid, status="parked"))
                parked.add(vid)
        for vid in traci.vehicle.getIDList():
            if vid in parked:
                continue
            stops = [s for s in traci.vehicle.getStops(vid) if s.stopFlags & STOP_PARKING_AREA]
            if stops:
                rows.append(dict(hour=h, veh_id=vid, parking_id=stops[0].stoppingPlaceID, status="driving"))
        traci.close()
    return pd.DataFrame(rows)


def extract_all():
    os.makedirs(paths.DATA_DIR, exist_ok=True)
    print("Učitavam mrežu...")
    net = _load_net()
    parkings = extract_parkings(net)
    parkings.to_csv(os.path.join(paths.DATA_DIR, "parkings.csv"), index=False)
    np.save(os.path.join(paths.DATA_DIR, "net_lines.npy"), extract_net_lines(net))
    extract_neighbors().to_csv(os.path.join(paths.DATA_DIR, "parking_neighbors.csv"), index=False)
    print("Parkinzi: %d, ukupni kapacitet %d" % (len(parkings), parkings.capacity.sum()))

    print("Čitam potražnju (pedestrian.rou.xml)...")
    demand = extract_demand(net)
    demand.to_csv(os.path.join(paths.DATA_DIR, "demand.csv"), index=False)
    print("Vožnji do parkinga: %d" % len(demand))

    xy = parkings[["x", "y"]].to_numpy()
    np.save(os.path.join(paths.DATA_DIR, "parking_dist.npy"),
            np.linalg.norm(xy[:, None, :] - xy[None, :, :], axis=2))

    print("Čitam spremljena stanja (tko je gdje parkiran / na putu)...")
    extract_state_snapshots().to_csv(os.path.join(paths.DATA_DIR, "state_snapshots.csv"), index=False)
    print("Gotovo ->", paths.DATA_DIR)


# ---------------------------------------------------------------- brzo učitavanje

def _csv(name, **kw):
    f = os.path.join(paths.DATA_DIR, name)
    if not os.path.exists(f):
        raise FileNotFoundError("%s ne postoji, pokreni prvo: python ga/extract_data.py" % f)
    return pd.read_csv(f, **kw)


def load_parkings():
    return _csv("parkings.csv", dtype={"parking_id": str})


def load_neighbors():
    return _csv("parking_neighbors.csv", dtype={"parking_id": str, "alt_parking_id": str})


def load_demand(t_from=None, t_to=None):
    """Potražnja, opcionalno filtrirana po vremenu polaska osobe [t_from, t_to)."""
    d = _csv("demand.csv", dtype={"parking_id": str})
    if t_from is not None:
        d = d[d.depart >= t_from]
    if t_to is not None:
        d = d[d.depart < t_to]
    return d.reset_index(drop=True)


def load_state_snapshot(hour):
    """Vozila parkirana ('parked') i na putu do parkinga ('driving') u trenutku hour:00."""
    s = _csv("state_snapshots.csv", dtype={"parking_id": str})
    return s[s.hour == hour].reset_index(drop=True)


def load_initial_occupancy(hour):
    """Broj parkiranih vozila po parkingu u trenutku hour:00 (iz spremljenog stanja)."""
    s = load_state_snapshot(hour)
    return s[s.status == "parked"].groupby("parking_id").size()


def load_net_lines():
    """Segmenti mreže [n, 2, 2] za crtanje (matplotlib LineCollection)."""
    return np.load(os.path.join(paths.DATA_DIR, "net_lines.npy"))


def load_parking_dist():
    return np.load(os.path.join(paths.DATA_DIR, "parking_dist.npy"))


def walk_distances(demand, parkings):
    """Matrica [vožnja x parking] zračne udaljenosti od parkinga do odredišta osobe (m)."""
    d = demand[["dest_x", "dest_y"]].to_numpy()
    p = parkings[["x", "y"]].to_numpy()
    return np.linalg.norm(d[:, None, :] - p[None, :, :], axis=2)

