#!/bin/bash
# Pokrece sumo-gui od spremljenog stanja u punom satu.
# Upotreba: ./run.gui.from.sh <sat>      npr. ./run.gui.from.sh 7   (od 07:00)
# Stanja (5-13 h) su u state/, napravljena originalnim postavkama scenarija.
cd "$(dirname "$0")"
SUMO_GUI=~/projekt_R_Zagreb_map/.sumo128/sumo/bin/sumo-gui
STATE=state/most.$(printf %02d "${1:-7}")h.xml.gz
if [ ! -f "$STATE" ]; then
    echo "Nema stanja $STATE. Dostupna stanja:"; ls state/*h.xml.gz 2>/dev/null
    exit 1
fi
shift
$SUMO_GUI -c most.gui.sumocfg --load-state "$STATE" "$@"
