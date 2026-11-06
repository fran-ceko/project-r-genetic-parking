# Raspodjela vozila po parkinzima (GA) - MoST

Priprema za razvoj genetskog algoritma koji vozila šalje na parkinge tako da se popunjavaju
ravnomjerno (bez prepunih parkinga): pristup podacima scenarija, pokretanje simulacije od
punog sata s vlastitom dodjelom parkinga i vizualni prikaz popunjenosti.

Raniji prototip s brzom procjenom (fitness) i predloškom GA nalazi se u grani `ga-prototip`.

## Postavljanje (jednom)

```bash
python3 -m venv --without-pip .venv
curl -sSfL https://bootstrap.pypa.io/get-pip.py | .venv/bin/python
.venv/bin/pip install -r ga/requirements.txt
.venv/bin/python ga/extract_data.py       # ~30 s, piše ga/data/
```

## Podaci (`ga/data/`)

| datoteka | sadržaj |
|---|---|
| `parkings.csv` | 127 parkinga: `parking_id, edge, lane, capacity, x, y` |
| `parking_neighbors.csv` | alternativni parkinzi iz SUMO rerouter-a, po udaljenosti (`rank`) |
| `net_lines.npy` | oblik cestovne mreže (za crtanje karte) |
| `parking_dist.npy` | matrica zračnih udaljenosti parking-parking [127x127] |
| `demand.csv` | 18 110 vožnji do parkinga: `veh_id, vtype, depart, until, parking_id` (originalni), `dest_edge, dest_x, dest_y` (krajnje odredište osobe), `route_length, est_travel_time` |
| `state_snapshots.csv` | za svaki sat 05-13: tko je parkiran gdje (`parked`) i tko je na putu (`driving`) |

Vremena su u sekundama od ponoći (8:00 = 28800).

```python
from parking import data
P = data.load_parkings()
D = data.load_demand(8*3600, 9*3600)        # vožnje koje krenu između 8 i 9 h
occ = data.load_initial_occupancy(8)        # zauzetost u 8:00 iz spremljenog stanja
W = data.walk_distances(D, P)               # [vožnja x parking] udaljenost do odredišta (m)
```

## Provjera u simulaciji (`run_sim.py`)

```bash
.venv/bin/python ga/run_sim.py --hour 8 --minutes 60 --policy original      # SUMO kako je
.venv/bin/python ga/run_sim.py --hour 8 --minutes 60 --assignment moja_dodjela.csv --no-rerouters
.venv/bin/python ga/run_sim.py --hour 8 --minutes 10 --gui                           # sumo-gui
```

Logovi u `ga/out/`: `occupancy_*.csv` (zauzetost svake minute) i `vehicles_*.csv`
(dodijeljen i stvarni parking za svako vozilo). `--no-rerouters` isključuje SUMO-ovo automatsko
preusmjeravanje s punih parkinga, tako da se vidi stvarni učinak vlastite dodjele.
`moja_dodjela.csv` ima stupce `veh_id,parking_id`. Jedan sat simulacije traje ~8-9 min.

Vlastita politika u Pythonu (npr. online odluke):

```python
from parking.env import ParkingSim
sim = ParkingSim(hour=8, rerouters=False)
sim.run(minutes=60, policy=lambda sim, veh: "1109")   # vrati parking_id ili None
sim.occupancy_log; sim.vehicle_log; sim.close()
```

## Vizualizacija (`viz.py`)

Karta parkinga (boja = popunjenost, crveno s tamnim rubom = pun ≥95%), broj punih/praznih
parkinga kroz vrijeme i popis punih parkinga. Klizačem se ide kroz vrijeme, prelaskom miša
preko parkinga vidi se zauzetost.

```bash
.venv/bin/python ga/viz.py                                         # spremljena stanja 05-13 h
.venv/bin/python ga/viz.py ga/out/occupancy_08h_original.csv       # log iz run_sim.py
.venv/bin/python ga/viz.py ga/out/occupancy_A.csv ga/out/occupancy_B.csv   # usporedba
.venv/bin/python ga/viz.py LOG.csv --time 08:30 --save slika.png --print   # PNG + popis punih
```

S `run_sim.py --gui` oznake parkinga u sumo-gui uživo mijenjaju boju istom skalom.

## Polazna statistika (`baseline.py`)

```bash
.venv/bin/python ga/baseline.py
```

Uspoređuje zadani plan iz `demand.csv` (svako vozilo na svoj originalni parking) sa stvarnim
stanjem u SUMO-u u 12:00, nakon što su rerouteri preusmjerili vozila s punih parkinga.

| | prepuni | vozila_viska | puni | prazni | std_omjera | hod_prosjek | hod_p95 |
|---|---|---|---|---|---|---|---|
| zadani plan | 22 | 7071 | 22 | 85 | 3.129 | 187 m | 473 m |
| SUMO u 12:00 | 0 | 0 | 37 | 60 | 0.450 | 346 m | 917 m |

## Brzi model (`simulator.py`)

Umjesto SUMO-a (~8-9 min po satu) vožnje se raspoređuju u nekoliko sekundi: auta se obrađuju po
vremenu dolaska, a mjesta se oslobađaju po vremenu odlaska (`until`).

Pravilo odlučivanja za svako auto:
- `kandidati` su `BROJ_NAJBLIZIH_PROMATRANIH_PARKINGA = 8` parkinga najbližih krajnjem odredištu
  osobe (iz `poredak_parkinga`); ako nijedan nije slobodan, gleda se idućih 8 najbližih itd.
- parking je slobodan ako je `zauzetost_parkinga + 1 <= kapacitet * 0.95` (5 % mjesta ostaje rezerva)
- bira se parking s najmanjom ocjenom
  `tezina_hod * hod / 1000 + tezina_popunjenost * zauzetost_parkinga / kapacitet` (hod u km)

Parking se broji kao `puni` kad u njega po tom pravilu više ne može ući nijedno auto
(`zauzetost + 1 > kapacitet * 0.95`).
Zadani `parking_id` iz `demand.csv` pravilo ne koristi.

```bash
.venv/bin/python ga/simulator.py
```

| (tezina_hod, tezina_popunjenost) | prepuni | puni | prazni | std_omjera | hod_prosjek | hod_p95 |
|---|---|---|---|---|---|---|
| (1, 0) | 0 | 33 | 67 | 0.412 | 137 m | 275 m |
| (1, 0.5) | 0 | 6 | 64 | 0.340 | 136 m | 282 m |
| (1, 0.8) | 0 | 1 | 64 | 0.313 | 142 m | 304 m |
| (1, 1) | 0 | 0 | 64 | 0.302 | 146 m | 316 m |
| (1, 2) | 0 | 0 | 63 | 0.280 | 161 m | 353 m |
| (1, 5) | 0 | 0 | 63 | 0.260 | 191 m | 408 m |

Za ovaj scenarij odabrane su težine **(1, 0.8)**: samo jedan parking dođe do granice od 95 %
(i dalje ima 5 % slobodnih mjesta), a prosječni hod ostaje ispod 150 m. S dvije težine bitan
je samo njihov omjer, pa genetski algoritam ima smisla tek kad pravilo dobije više svojstava.
