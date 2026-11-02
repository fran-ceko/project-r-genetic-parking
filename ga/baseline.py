import numpy as np
import pandas as pd

from parking import data

P = data.load_parkings()
D = data.load_demand()

kapacitet = P.capacity.to_numpy()
hod = data.walk_distances(D, P)   # [vožnje, parkinzi], u metrima
n = len(D)




def metrike(dodjela):   #saljemo sve voznje i racunamo metriku za njih
    zauzetost = np.bincount(dodjela, minlength=len(P))
    omjer = zauzetost / kapacitet
    pjesacenje = []
    for i in range(n):
        pjesacenje.append(hod[i, dodjela[i]])
    pjesacenje = np.array(pjesacenje)
    return dict(
        prepuni=int((omjer > 1).sum()),
        vozila_viska=int(np.maximum(zauzetost - kapacitet, 0).sum()),
        puni=int((omjer >= 0.95).sum()),
        prazni=int((zauzetost == 0).sum()),
        std_omjera=round(float(omjer.std()), 3),
        hod_prosjek=round(float(pjesacenje.mean())),
        hod_p95=round(float(np.percentile(pjesacenje, 95))),
    )


indeks = {p: i for i, p in enumerate(P.parking_id)}
print("Zadani parkinzi:", metrike(D.parking_id.map(indeks).to_numpy()))

# Stvarno stanje iz SUMO-a u 12:00, nakon što su rerouteri preusmjerili auta
s = data.load_state_snapshot(12)
s = s[s.status == "parked"]
zauzetost = np.bincount(s.parking_id.map(indeks), minlength=len(P))
omjer = zauzetost / kapacitet
print("SUMO u 12:00: parkirano %d, prepuni %d, puni %d, prazni %d, std %.3f" % (
    zauzetost.sum(), (omjer > 1).sum(), (omjer >= 0.95).sum(), (zauzetost == 0).sum(), omjer.std()))

# Pješačenje samo za vožnje iz demand.csv (ostala parkirana vozila nisu u njemu)
red = dict(zip(D.veh_id, range(n)))
u_potraznji = s[s.veh_id.isin(red)]
pjesacenje = hod[u_potraznji.veh_id.map(red).to_numpy(), u_potraznji.parking_id.map(indeks).to_numpy()]
print("Pješačenje: prosjek %.0f m, p95 %.0f m (%d vozila)" % (pjesacenje.mean(), np.percentile(pjesacenje, 95), len(pjesacenje)))
