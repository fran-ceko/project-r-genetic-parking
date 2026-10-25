#!/bin/bash
# Pokrece scenarij u sumo-gui s magenta parkinzima i vecim autima
cd "$(dirname "$0")"
SUMO_GUI=~/projekt_R_Zagreb_map/.sumo128/sumo/bin/sumo-gui
$SUMO_GUI -c most.gui.sumocfg "$@"
