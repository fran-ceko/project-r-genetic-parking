"""Putanje do datoteka scenarija i izlaza."""
import os

GA_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(GA_DIR)
SCENARIO = os.path.join(ROOT, "scenario")

NET = os.path.join(SCENARIO, "in", "most.net.xml")
PARKING_ADD = os.path.join(SCENARIO, "in", "add", "most.parking.allvisible.add.xml")
PEDESTRIAN_ROU = os.path.join(SCENARIO, "in", "route", "most.pedestrian.rou.xml")
STATE_DIR = os.path.join(SCENARIO, "state")

DATA_DIR = os.path.join(GA_DIR, "data")
OUT_DIR = os.path.join(GA_DIR, "out")

# Sati za koje postoje spremljena stanja (state/most.HHh.xml.gz).
HOURS = list(range(5, 14))


def state_file(hour):
    return os.path.join(STATE_DIR, "most.%02dh.xml.gz" % hour)
