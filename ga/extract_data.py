"""Izvozi podatke scenarija u ga/data/ (parkings.csv, demand.csv, ...). Pokrenuti jednom."""
from parking.data import extract_all

if __name__ == "__main__":
    extract_all()
