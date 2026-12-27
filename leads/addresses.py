"""Nearest official building address for a position (swisstopo address directory, open government data).

Prepare once with: python3 addresses.py <path to csv>     (also notes the main language of every municipality)
"""
import json
import pathlib
import sys

import duckdb
import numpy as np
import pyarrow.parquet as pq
import shapely
from shapely.strtree import STRtree

from geo import wgs84_to_lv95

DATA = pathlib.Path(__file__).parent / "data"
DIR = DATA / "addresses"


def prepare(path):
    DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    # several cantons have hardly any address marked "official"; sub-numbers such as 31.1 are sheds and garages
    con.execute(f"""create table a as
        select STN_LABEL street, ADR_NUMBER number, split_part(ZIP_LABEL, ' ', 1) postcode,
               trim(substr(ZIP_LABEL, 5)) place, COM_FOSNR::int bfs, COM_CANTON canton,
               ADR_EASTING::double e, ADR_NORTHING::double n
        from read_csv('{path}', delim=';', quote='"', header=true, all_varchar=true, strict_mode=false)
        where ADR_STATUS = 'real' and ADR_EASTING is not null and STN_LABEL is not null
          and (ADR_OFFICIAL = 'true' or regexp_matches(ADR_NUMBER, '^[0-9]+ ?[A-Za-z]?$'))""")
    for (c,) in con.execute("select distinct canton from a order by 1").fetchall():
        con.execute(f"copy (select * exclude canton from a where canton = '{c}') to '{DIR}/{c}.parquet' (format parquet)")
    rows = con.execute(r"""
        with s as (select distinct bfs, lower(street) s from a)
        select bfs,
          sum(regexp_matches(s, '(strasse|gasse|weg|platz|str\.|rain|matt|halde|acker|hof|wies|dorf)')::int) de,
          sum(regexp_matches(s, '^(rue|chemin|ch\.|route|rte|avenue|av\.|place|impasse|ruelle|quai|sentier|boulevard|passage|clos) ')::int) fr,
          sum(regexp_matches(s, '^(via|strada|piazza|vicolo|viale|salita|contrada|sentiero|ra |stradón|stráda|carà|al |ai |ul |in )')::int) it
        from s group by 1""").fetchall()
    lang = {bfs: max((("de", de), ("fr", fr), ("it", it)), key=lambda x: x[1])[0] for bfs, de, fr, it in rows}
    (DATA / "languages.json").write_text(json.dumps(lang))
    return con.execute("select canton, count(*) from a group by 1 order by 1").fetchall(), lang


class Addresses:
    def __init__(self, canton):
        t = pq.read_table(DIR / f"{canton}.parquet").to_pydict()
        self.rows = list(zip(t["street"], t["number"], t["postcode"], t["place"]))
        self.xy = np.column_stack([t["e"], t["n"]])
        self.tree = STRtree(shapely.points(self.xy))

    def nearest(self, lat, lon, limit=40):
        """Return (street, number, postcode, place, metres) or None if nothing is close enough."""
        p = np.array(wgs84_to_lv95(lat, lon))
        i = self.tree.nearest(shapely.Point(p))
        d = float(np.hypot(*(self.xy[i] - p)))
        return (*self.rows[i], round(d)) if d <= limit else None

    def place(self, lat, lon):
        """Postcode and place only, tolerant for remote locations."""
        return self.rows[self.tree.nearest(shapely.Point(*wgs84_to_lv95(lat, lon)))][2:4]


if __name__ == "__main__":
    counts, lang = prepare(sys.argv[1])
    print(counts)
    names = {m["bfs"]: (m["name"], m["canton"]) for m in json.loads((DATA / "municipalities.json").read_text())}
    by = {}
    for bfs, l in lang.items():
        by.setdefault((names.get(bfs, ("?", "?"))[1], l), []).append(names.get(bfs, ("?",))[0])
    for k in sorted(by, key=str):
        print(k, len(by[k]), by[k][:9])
