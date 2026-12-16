"""Histogram popunjenosti parkinga u odabranom trenutku, za jedan ili više logova (usporedba).

  python ga/viz_histogram.py ga/out/occupancy_A.csv ga/out/occupancy_B.csv
  python ga/viz_histogram.py A.csv B.csv --time 12:00 --save slika.png

Klizač kao u viz.py: ←/→ minuta, ↑/↓ puni sat.
"""
import argparse
import os

import numpy as np
import pandas as pd

from parking import data, viz

GRANICE = np.append(np.arange(0, 1.0, 0.1), [0.95, 1.0001])     # razredi po 10 %, zadnji je 95-100 %
GRANICE = np.sort(np.unique(GRANICE))
OZNAKE = ["0" if a == 0 else "%d" % round(a * 100) for a in GRANICE[:-1]]


class HistogramViewer:
    def __init__(self, logs, names):
        import matplotlib.pyplot as plt
        from matplotlib.widgets import Slider

        self.plt = plt
        P = data.load_parkings()
        self.kapacitet = P.capacity.to_numpy()
        self.names = names
        self.times = np.array(sorted(set.intersection(*[set(l.time.unique()) for l in logs])))
        self.ratio = [l.astype({"parking_id": str}).pivot(index="time", columns="parking_id", values="occupancy")
                      .reindex(index=self.times, columns=P.parking_id).fillna(0).to_numpy() / self.kapacitet
                      for l in logs]

        self.fig = plt.figure(figsize=(11, 6.5), facecolor=viz.SURFACE)
        self.ax = self.fig.add_axes([0.08, 0.25, 0.88, 0.6], facecolor=viz.SURFACE)
        self.fig.text(0.08, 0.95, "Raspodjela popunjenosti parkinga", color=viz.INK, fontsize=13, weight="bold", va="center")
        self.fig.text(0.08, 0.91, "koliko parkinga je u kojem rasponu popunjenosti; zadnji stupac (95-100 %) su puni",
                      color=viz.INK_2, fontsize=9, va="center")

        sax = self.fig.add_axes([0.1, 0.08, 0.8, 0.03], facecolor=viz.GRID)
        self.slider = Slider(sax, "vrijeme", 0, len(self.times) - 1, valinit=len(self.times) - 1, valstep=1,
                             color=viz.BLUE_RAMP[3])
        self.slider.valtext.set_visible(False)
        self.slider.on_changed(lambda v: self.show(int(v)))
        self.hour_idx = np.where(self.times % 3600 == 0)[0]
        for k in self.hour_idx:
            sax.axvline(k, color=viz.INK, lw=1.2, zorder=5)
            self.fig.text(0.1 + 0.8 * k / max(len(self.times) - 1, 1), 0.05, viz.hhmm(self.times[k]),
                          ha="center", va="center", fontsize=8, color=viz.INK_2)
        for key in ("keymap.back", "keymap.forward"):
            plt.rcParams[key] = [k for k in plt.rcParams[key] if k not in ("left", "right")]
        self.fig.canvas.mpl_connect("key_press_event", self._on_key)
        self.fig.text(0.9, 0.135, "←/→ minuta   ↑/↓ puni sat", ha="right", va="center", fontsize=8, color=viz.INK_2)
        self.show(len(self.times) - 1)

    def _on_key(self, ev):
        ti = int(self.slider.val)
        if ev.key == "right":
            ti = min(ti + 1, len(self.times) - 1)
        elif ev.key == "left":
            ti = max(ti - 1, 0)
        elif ev.key == "up":
            later = self.hour_idx[self.hour_idx > ti]
            ti = later[0] if len(later) else ti
        elif ev.key == "down":
            earlier = self.hour_idx[self.hour_idx < ti]
            ti = earlier[-1] if len(earlier) else ti
        else:
            return
        self.slider.set_val(ti)

    def show(self, ti):
        ax = self.ax
        ax.clear()
        n = len(self.names)
        sirina = 0.8 / n
        x = np.arange(len(OZNAKE))
        najvise = 0
        for i, name in enumerate(self.names):
            r = self.ratio[i][ti]
            broj, _ = np.histogram(np.minimum(r, 1.0), bins=GRANICE)
            boja = viz.RUN_COLORS[i % len(viz.RUN_COLORS)]
            stupci = ax.bar(x - 0.4 + sirina * (i + 0.5), broj, width=sirina, color=boja,
                            label="%s   (std %.2f, puni %d)" % (name, r.std(), (r >= viz.FULL).sum()))
            ax.bar_label(stupci, labels=[str(b) if b else "" for b in broj], fontsize=7, color=viz.INK_2, padding=1)
            najvise = max(najvise, broj.max())
        ax.set_xticks(x)
        ax.set_xticklabels([a + "-" + b + " %" for a, b in zip(OZNAKE, OZNAKE[1:] + ["100"])], fontsize=8, color=viz.INK_2)
        ax.set_ylabel("broj parkinga", color=viz.INK_2, fontsize=9)
        ax.set_ylim(0, max(najvise * 1.12, 1))
        ax.axvspan(len(OZNAKE) - 1.5, len(OZNAKE) - 0.5, color=viz.CRITICAL, alpha=0.08, zorder=0)
        ax.grid(axis="y", color=viz.GRID, lw=0.6)
        ax.set_axisbelow(True)
        for s in ["top", "right"]:
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=viz.INK_2, labelsize=8)
        ax.legend(frameon=False, fontsize=9, loc="upper right")
        ax.set_title(viz.hhmm(self.times[ti]), color=viz.INK, fontsize=11, loc="left")
        self.fig.canvas.draw_idle()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+", help="occupancy_*.csv iz skaliranje_sumo.py")
    ap.add_argument("--time", help="HH:MM početni trenutak (zadano: zadnji)")
    ap.add_argument("--save", help="spremi PNG umjesto otvaranja prozora")
    a = ap.parse_args()

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
    logs = [pd.read_csv(f, dtype={"parking_id": str}) for f in a.logs]
    names = [os.path.basename(f).removeprefix("occupancy_").removesuffix(".csv") for f in a.logs]
    v = HistogramViewer(logs, names)
    if a.time:
        h, m = map(int, a.time.split(":"))
        v.slider.set_val(int(np.argmin(np.abs(v.times - (h * 3600 + m * 60)))))
    if a.save:
        v.fig.savefig(a.save, dpi=130, facecolor=viz.SURFACE)
        print("Spremljeno:", a.save)
    else:
        v.plt.show()


if __name__ == "__main__":
    main()
