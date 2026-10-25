"""Pokreće simulaciju od punog sata s odabranom politikom dodjele parkinga i sprema logove.

Primjeri:
  python ga/run_sim.py --hour 8 --minutes 60 --policy original
  python ga/run_sim.py --hour 8 --minutes 60 --assignment moja_dodjela.csv --no-rerouters
  python ga/run_sim.py --hour 8 --minutes 10 --gui
"""
import argparse
import os
import time

import pandas as pd

from parking import env, paths


def summary(occ, veh):
    last = occ[occ.time == occ.time.max()]
    ratio = last.occupancy / last.capacity
    s = {
        "parkinga punih (>=95%) na kraju": int((ratio >= 0.95).sum()),
        "std popunjenosti na kraju": round(float(ratio.std()), 3),
        "max popunjenost": round(float((occ.occupancy / occ.capacity).max()), 3),
        "vozila odlučeno": len(veh),
    }
    if len(veh):
        parked = veh.dropna(subset=["parked_at"])
        s["vozila parkirano"] = len(parked)
        s["parkirano na dodijeljenom"] = int((parked.parked_at == parked.assigned).sum())
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hour", type=int, default=8, choices=paths.HOURS)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--policy", default="original", choices=["original"])
    ap.add_argument("--assignment", help="CSV sa stupcima veh_id,parking_id (nadjačava --policy)")
    ap.add_argument("--no-rerouters", action="store_true")
    ap.add_argument("--gui", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--tag", default=None, help="naziv izlaznih datoteka")
    a = ap.parse_args()

    if a.assignment:
        df = pd.read_csv(a.assignment, dtype={"parking_id": str})
        policy, name = env.policy_from_assignment(dict(zip(df.veh_id, df.parking_id))), "assignment"
    else:
        policy, name = getattr(env, "policy_" + a.policy), a.policy
    tag = a.tag or "%02dh_%s%s" % (a.hour, name, "_norr" if a.no_rerouters else "")

    t0 = time.time()
    sim = env.ParkingSim(a.hour, rerouters=not a.no_rerouters, gui=a.gui, seed=a.seed)
    sim.run(a.minutes, policy)
    occ, veh = sim.occupancy_log, sim.vehicle_log
    sim.close()

    os.makedirs(paths.OUT_DIR, exist_ok=True)
    occ.to_csv(os.path.join(paths.OUT_DIR, "occupancy_%s.csv" % tag), index=False)
    veh.to_csv(os.path.join(paths.OUT_DIR, "vehicles_%s.csv" % tag), index=False)
    print("Trajanje: %.0f s" % (time.time() - t0))
    for k, v in summary(occ, veh).items():
        print("  %s: %s" % (k, v))
    print("Logovi: %s/*_%s.csv" % (paths.OUT_DIR, tag))


if __name__ == "__main__":
    main()
