"""Vizualizacija popunjenosti parkinga: karta (boja = popunjenost, crveno = pun) + broj punih kroz vrijeme.

Ulaz je "occupancy" tablica sa stupcima time, parking_id, occupancy, capacity
(log iz skaliranje_sumo.py ili occupancy_from_states() za spremljena stanja 05-13 h).
"""
import numpy as np
import pandas as pd

from . import data, paths

FULL = 0.95  # prag za "pun" parking

# Sekvencijalna plava (prazno -> puno) i statusna crvena za pune parkinge.
BLUE_RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
CRITICAL = "#d03b3b"
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
RUN_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#6250d6"]  # za usporedbu više pokretanja


def _hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def ratio_rgb(ratio):
    """Popunjenost 0..1 -> (r, g, b) 0-255; pun parking -> crvena."""
    if ratio >= FULL:
        return _hex_rgb(CRITICAL)
    pos = min(max(ratio, 0.0), 1.0) * (len(BLUE_RAMP) - 1)
    i = min(int(pos), len(BLUE_RAMP) - 2)
    a, b, f = _hex_rgb(BLUE_RAMP[i]), _hex_rgb(BLUE_RAMP[i + 1]), pos - i
    return tuple(int(round(x + (y - x) * f)) for x, y in zip(a, b))


def hhmm(t):
    t = int(t)
    return "%02d:%02d" % (t // 3600, t % 3600 // 60)


def occupancy_from_states():
    """Popunjenost u svakom spremljenom stanju (05-13 h) - pregled bez pokretanja simulacije."""
    P = data.load_parkings()
    rows = []
    for h in paths.HOURS:
        occ = data.load_initial_occupancy(h).reindex(P.parking_id, fill_value=0)
        rows.append(pd.DataFrame(dict(time=h * 3600, parking_id=P.parking_id,
                                      occupancy=occ.to_numpy(), capacity=P.capacity)))
    return pd.concat(rows, ignore_index=True)


def summary_over_time(occ):
    """Po vremenu: broj punih, broj praznih, std popunjenosti."""
    r = occ.assign(ratio=occ.occupancy / occ.capacity)
    g = r.groupby("time").ratio
    return pd.DataFrame(dict(full=g.apply(lambda x: (x >= FULL).sum()),
                             empty=g.apply(lambda x: (x == 0).sum()),
                             std=g.std()))


class OccupancyViewer:
    """Interaktivni prikaz jednog ili više logova (usporedba) s klizačem za vrijeme."""

    def __init__(self, logs, names=None):
        import matplotlib.pyplot as plt
        from matplotlib.collections import LineCollection
        from matplotlib.widgets import Slider

        self.plt = plt
        self.logs = [l.astype({"parking_id": str}) for l in logs]
        self.names = names or ["log %d" % (i + 1) for i in range(len(logs))]
        P = data.load_parkings()
        self.P = P
        self.times = np.array(sorted(set.intersection(*[set(l.time.unique()) for l in self.logs])))
        self.ratio = [l.pivot(index="time", columns="parking_id", values="occupancy")
                      .reindex(index=self.times, columns=P.parking_id).fillna(0).to_numpy() / P.capacity.to_numpy()
                      for l in self.logs]
        self.occ = [r * P.capacity.to_numpy() for r in self.ratio]
        self.summ = [summary_over_time(l).reindex(self.times) for l in self.logs]

        n = len(self.logs)
        self.fig = plt.figure(figsize=(5.5 * n + 5, 7.5), facecolor=SURFACE)
        gs = self.fig.add_gridspec(2, n + 1, width_ratios=[1.4] * n + [1], height_ratios=[1, 1.2],
                                   hspace=0.3, wspace=0.08, left=0.03, right=0.97, top=0.82, bottom=0.12)
        lines = data.load_net_lines()
        x, y = P.x.to_numpy(), P.y.to_numpy()
        pad = 150
        self.size = 12 + 220 * np.sqrt(P.capacity.to_numpy() / P.capacity.max())
        self.maps, self.scat, self.titles = [], [], []
        for i in range(n):
            ax = self.fig.add_subplot(gs[:, i], facecolor=SURFACE)
            ax.add_collection(LineCollection(lines, colors=GRID, linewidths=0.4, zorder=0))
            ax.set_xlim(x.min() - pad, x.max() + pad)
            ax.set_ylim(y.min() - pad, y.max() + pad)
            ax.set_aspect("equal", adjustable="box")
            ax.set_xticks([]); ax.set_yticks([])
            for s in ax.spines.values():
                s.set_visible(False)
            sc = ax.scatter(x, y, s=self.size, c="w", edgecolors=SURFACE, linewidths=1.5, zorder=2)
            self.maps.append(ax); self.scat.append(sc)
            self.titles.append(ax.set_title("", color=INK, fontsize=10, loc="left"))

        # Vremenska os: broj punih parkinga (jedna os, ista jedinica za sve linije).
        self.tax = self.fig.add_subplot(gs[0, n], facecolor=SURFACE)
        hours = self.times / 3600
        for i, s in enumerate(self.summ):
            c = RUN_COLORS[i % len(RUN_COLORS)] if n > 1 else CRITICAL
            self.tax.plot(hours, s.full, color=c, lw=2, label="%s - puni" % self.names[i] if n > 1 else "puni (≥95%)")
        if n == 1:
            self.tax.plot(hours, self.summ[0]["empty"], color=BLUE_RAMP[3], lw=2, label="prazni")
        self.tax.set_title("Broj parkinga kroz vrijeme", color=INK, fontsize=10, loc="left")
        self.tax.grid(axis="y", color=GRID, lw=0.6)
        for s in ["top", "right"]:
            self.tax.spines[s].set_visible(False)
        self.tax.tick_params(colors=INK_2, labelsize=8)
        from matplotlib.ticker import FuncFormatter, MaxNLocator, MultipleLocator
        span = (self.times[-1] - self.times[0]) / 60
        step = next((m for m in [1, 2, 5, 10, 15, 30, 60, 120] if span / m <= 6), 240)
        self.tax.xaxis.set_major_locator(MultipleLocator(step / 60))
        self.tax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: hhmm(round(v * 3600))))
        self.tax.yaxis.set_major_locator(MaxNLocator(integer=True))
        self.tax.legend(frameon=False, loc="best", fontsize=8)
        self.cursor = self.tax.axvline(hours[0], color=INK_2, lw=1, ls="--")

        # Popis punih parkinga u odabranom trenutku.
        self.lax = self.fig.add_subplot(gs[1, n], facecolor=SURFACE)
        self.lax.axis("off")
        self.list_text = self.lax.text(0, 1, "", va="top", ha="left", fontsize=8, color=INK,
                                       family="monospace", transform=self.lax.transAxes)

        self._legend_bar()
        sax = self.fig.add_axes([0.1, 0.045, 0.8, 0.03], facecolor=GRID)
        self.slider = Slider(sax, "vrijeme", 0, len(self.times) - 1, valinit=len(self.times) - 1, valstep=1,
                             color=BLUE_RAMP[3])
        self.slider.valtext.set_visible(False)
        self.slider.on_changed(lambda v: self.show(int(v)))

        # Puni sati na klizaču: oznaka + natpis ispod; tipke ←/→ = minuta, ↑/↓ = sljedeći/prethodni puni sat.
        self.hour_idx = np.where(self.times % 3600 == 0)[0]
        for k in self.hour_idx:
            sax.axvline(k, color=INK, lw=1.2, zorder=5)
            self.fig.text(0.1 + 0.8 * k / max(len(self.times) - 1, 1), 0.02, hhmm(self.times[k]),
                          ha="center", va="center", fontsize=8, color=INK_2)
        for key in ("keymap.back", "keymap.forward"):
            plt.rcParams[key] = [k for k in plt.rcParams[key] if k not in ("left", "right")]
        self.fig.canvas.mpl_connect("key_press_event", self._on_key)
        self.fig.text(0.9, 0.095, "←/→ minuta   ↑/↓ puni sat", ha="right", va="center", fontsize=8, color=INK_2)

        self.hover = None
        self.fig.canvas.mpl_connect("motion_notify_event", self._on_move)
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

    def _legend_bar(self):
        from matplotlib.colors import LinearSegmentedColormap
        self.fig.text(0.03, 0.95, "Popunjenost parkinga", color=INK, fontsize=13, va="center", weight="bold")
        self.fig.text(0.03, 0.91, "veličina kruga = kapacitet, prijeđi mišem preko parkinga za detalje",
                      color=INK_2, fontsize=9, va="center")
        ax = self.fig.add_axes([0.55, 0.935, 0.16, 0.018])
        cmap = LinearSegmentedColormap.from_list("occ", BLUE_RAMP)
        ax.imshow(np.linspace(0, 1, 100)[None, :], cmap=cmap, aspect="auto")
        ax.set_xticks([0, 99]); ax.set_xticklabels(["0%", "<95%"], fontsize=8, color=INK_2)
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
        self.fig.text(0.74, 0.945, "●", color=CRITICAL, fontsize=14, va="center")
        self.fig.text(0.757, 0.945, "pun (≥95%), tamni rub", color=INK, fontsize=9, va="center")

    def show(self, ti):
        t = self.times[ti]
        self.cursor.set_xdata([t / 3600, t / 3600])
        cap = self.P.capacity.to_numpy()
        listing = []
        for i, ax in enumerate(self.maps):
            r = self.ratio[i][ti]
            full = r >= FULL
            self.scat[i].set_facecolors([np.array(ratio_rgb(v)) / 255 for v in r])
            self.scat[i].set_edgecolors([INK if f else SURFACE for f in full])
            s = self.summ[i].iloc[ti]
            self.titles[i].set_text("%s   %s\npuni: %d   prazni: %d   std popunjenosti: %.2f"
                                    % (self.names[i], hhmm(t), s.full, s["empty"], s["std"]))
            ids = ["%s %d/%d" % (self.P.parking_id[j], self.occ[i][ti, j], cap[j])
                   for j in np.argsort(-cap) if full[j]]
            head = "Puni u %s" % hhmm(t) + (" - %s" % self.names[i] if len(self.maps) > 1 else "")
            cols = 2 if len(self.maps) == 1 else 1
            rows = ["  ".join("%-14s" % x for x in ids[k:k + cols]) for k in range(0, len(ids), cols)]
            limit = max(3, 20 // len(self.maps) - 2)
            if len(rows) > limit:
                rows = rows[:limit] + ["... još %d" % (len(ids) - limit * cols)]
            listing.append("\n".join([head + " (%d):" % len(ids)] + rows))
        self.list_text.set_text("\n\n".join(listing))
        self.fig.canvas.draw_idle()

    def _on_move(self, ev):
        if self.hover is not None:
            self.hover.remove()
            self.hover = None
        if ev.inaxes in self.maps:
            i = self.maps.index(ev.inaxes)
            hit, info = self.scat[i].contains(ev)
            if hit:
                j = info["ind"][0]
                ti = int(self.slider.val)
                self.hover = ev.inaxes.annotate(
                    "parking %s\n%d / %d  (%.0f%%)" % (self.P.parking_id[j], self.occ[i][ti, j],
                                                       self.P.capacity[j], 100 * self.ratio[i][ti, j]),
                    (self.P.x[j], self.P.y[j]), xytext=(10, -30), textcoords="offset points", fontsize=8,
                    color=INK, zorder=5, bbox=dict(boxstyle="round", fc=SURFACE, ec=GRID))
        self.fig.canvas.draw_idle()

    def full_table(self, ti):
        """Tablica punih parkinga u trenutku times[ti] (za ispis u konzoli)."""
        rows = []
        for i, name in enumerate(self.names):
            r = self.ratio[i][ti]
            for j in np.where(r >= FULL)[0]:
                rows.append(dict(run=name, parking_id=self.P.parking_id[j], occupancy=int(self.occ[i][ti, j]),
                                 capacity=int(self.P.capacity[j])))
        return pd.DataFrame(rows)
