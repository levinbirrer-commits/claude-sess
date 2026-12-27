"""Official municipality lookup: coordinates -> municipality, canton, population.

Source: swisstopo swissBOUNDARIES3D (open government data), attribute einwohnerzahl.
Build once with: python3 geo.py <path to swissBOUNDARIES3D.gpkg>
"""
import json
import pathlib
import sqlite3
import sys

import shapely
from shapely.strtree import STRtree

DATA = pathlib.Path(__file__).parent / "data"
CANTONS = dict(enumerate("ZH BE LU UR SZ OW NW GL ZG FR SO BS BL SH AR AI SG GR AG TG TI VD VS NE GE JU".split(), 1))


def wgs84_to_lv95(lat, lon):
    """swisstopo approximation formula, accurate to about 1 m."""
    p = (lat * 3600 - 169028.66) / 10000
    l = (lon * 3600 - 26782.5) / 10000
    e = 2600072.37 + 211455.93 * l - 10938.51 * l * p - 0.36 * l * p**2 - 44.54 * l**3
    n = 1200147.07 + 308807.95 * p + 3745.25 * l**2 + 76.63 * p**2 - 194.56 * l**2 * p + 119.79 * p**3
    return e, n


def _gpkg_wkb(blob):
    envelope = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
    return blob[8 + envelope:]


def build(gpkg):
    con = sqlite3.connect(f"file:{gpkg}?mode=ro", uri=True)
    rows = con.execute("select bfs_nummer, name, kantonsnummer, objektart, einwohnerzahl, icc, geom "
                       "from tlm_hoheitsgebiet").fetchall()
    munis = {}
    for bfs, name, kt, art, pop, icc, geom in rows:
        if icc != "CH":
            continue
        g = shapely.force_2d(shapely.from_wkb(_gpkg_wkb(geom)))
        m = munis.setdefault(bfs, {"bfs": bfs, "name": name, "canton": CANTONS.get(kt), "kind": art,
                                   "population": None, "geoms": []})
        if pop:
            m["population"] = max(m["population"] or 0, pop)
        m["geoms"].append(g)
    out = []
    for m in munis.values():
        m["wkb"] = shapely.to_wkb(shapely.union_all(m.pop("geoms")), hex=True)
        out.append(m)
    DATA.mkdir(exist_ok=True)
    (DATA / "municipalities.json").write_text(json.dumps(out, ensure_ascii=False))
    return out


class Lookup:
    def __init__(self):
        self.m = json.loads((DATA / "municipalities.json").read_text())
        self.g = [shapely.from_wkb(x.pop("wkb")) for x in self.m]
        self.tree = STRtree(self.g)

    def find(self, lat, lon):
        pt = shapely.Point(*wgs84_to_lv95(lat, lon))
        hit = self.tree.query(pt, predicate="within")
        if len(hit) == 0:
            hit = self.tree.query(pt, predicate="dwithin", distance=30)
        # lakes belong to a canton, not to a municipality: prefer entries with inhabitants
        hit = sorted(hit, key=lambda i: -(self.m[i]["population"] or 0))
        return self.m[hit[0]] if len(hit) else None


if __name__ == "__main__":
    res = build(sys.argv[1])
    print(len(res), "municipalities,", sum(m["population"] or 0 for m in res), "inhabitants")
    print([(m["name"], m["population"]) for m in res if m["canton"] == "ZG"])
    print("without population:", [(m["name"], m["kind"]) for m in res if not m["population"]][:15])
