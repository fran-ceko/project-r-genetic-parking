"""Prikaz popunjenosti parkinga na karti, s klizačem kroz vrijeme.

  python ga/viz.py                                   # spremljena stanja 05-13 h (bez simulacije)
  python ga/viz.py ga/out/occupancy_05h_stock_420min.csv  # log iz skaliranje_sumo.py
  python ga/viz.py a.csv b.csv                       # usporedba dva pokretanja jedno do drugog
  python ga/viz.py a.csv --time 08:30 --save slika.png --print   # bez prozora, + popis punih
"""
import argparse
import os

import numpy as np
import pandas as pd

from parking import viz


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="*", help="occupancy_*.csv iz skaliranje_sumo.py (bez = spremljena stanja)")
    ap.add_argument("--time", help="HH:MM početni trenutak (zadano: zadnji)")
    ap.add_argument("--save", help="spremi PNG umjesto otvaranja prozora")
    ap.add_argument("--print", action="store_true", help="ispiši pune parkinge u tom trenutku")
    a = ap.parse_args()

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
    if a.logs:
        logs = [pd.read_csv(f, dtype={"parking_id": str}) for f in a.logs]
        names = [os.path.basename(f).removeprefix("occupancy_").removesuffix(".csv") for f in a.logs]
    else:
        logs, names = [viz.occupancy_from_states()], ["spremljena stanja"]

    v = viz.OccupancyViewer(logs, names)
    ti = len(v.times) - 1
    if a.time:
        h, m = map(int, a.time.split(":"))
        ti = int(np.argmin(np.abs(v.times - (h * 3600 + m * 60))))
        v.slider.set_val(ti)
    if a.print:
        print("Puni parkinzi u %s:" % viz.hhmm(v.times[ti]))
        print(v.full_table(ti).to_string(index=False))
    if a.save:
        v.fig.savefig(a.save, dpi=130, facecolor=viz.SURFACE)
        print("Spremljeno:", a.save)
    else:
        v.plt.show()


if __name__ == "__main__":
    main()
