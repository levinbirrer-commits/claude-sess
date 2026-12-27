"""Nearest official building address for a position (swisstopo address directory, open government data).

Split once per canton with: python3 addresses.py <path to csv>
"""
import csv
import gzip
import math
import pathlib
import sys

from shapely import Point
from shapely.strtree import STRtree

from geo import wgs84_to_lv95

DIR = pathlib.Path(__file__).parent / "data" / "addresses"


def split(path):
    DIR.mkdir(parents=True, exist_ok=True)
    files = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            if r["ADR_STATUS"] != "real" or r["ADR_OFFICIAL"] != "true" or not r["ADR_EASTING"]:
                continue
            c = r["COM_CANTON"]
            if c not in files:
                files[c] = gzip.open(DIR / f"{c}.tsv.gz", "wt", encoding="utf-8", compresslevel=3)
            files[c].write("\t".join((r["STN_LABEL"], r["ADR_NUMBER"], r["ZIP_LABEL"], r["COM_FOSNR"],
                                      r["ADR_EASTING"], r["ADR_NORTHING"])) + "\n")
    for f in files.values():
        f.close()
    return sorted(files)


class Addresses:
    def __init__(self, canton):
        with gzip.open(DIR / f"{canton}.tsv.gz", "rt", encoding="utf-8") as fh:
            self.rows = [line.rstrip("\n").split("\t") for line in fh]
        self.tree = STRtree([Point(float(r[4]), float(r[5])) for r in self.rows])

    def nearest(self, lat, lon, limit=40):
        """Return (street, number, postcode, place, metres) or None if nothing is close enough."""
        e, n = wgs84_to_lv95(lat, lon)
        r = self.rows[self.tree.nearest(Point(e, n))]
        d = math.hypot(float(r[4]) - e, float(r[5]) - n)
        if d > limit:
            return None
        postcode, _, place = r[2].partition(" ")
        return r[0], r[1], postcode, place, round(d)

    def place(self, lat, lon):
        """Postcode and place only, tolerant for remote locations."""
        r = self.rows[self.tree.nearest(Point(*wgs84_to_lv95(lat, lon)))]
        postcode, _, place = r[2].partition(" ")
        return postcode, place


if __name__ == "__main__":
    print(split(sys.argv[1]))
