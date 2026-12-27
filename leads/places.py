"""Give every Overture place in Switzerland its municipality by position (the canton is missing for one in six).

Usage: python3 places.py      writes data/raw/places_ch.parquet
"""
import json
import pathlib

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import shapely
from shapely.strtree import STRtree

from geo import Lookup, wgs84_to_lv95

RAW = pathlib.Path(__file__).parent / "data" / "raw"


def main():
    look = Lookup()
    t = duckdb.connect().execute(f"""
        select id, (bbox.ymin + bbox.ymax) / 2 lat, (bbox.xmin + bbox.xmax) / 2 lon
        from '{RAW}/overture_ch.parquet'""").to_arrow_table()
    lat, lon = t["lat"].to_numpy(), t["lon"].to_numpy()
    e, n = wgs84_to_lv95(lat, lon)
    point, area = look.tree.query(shapely.points(e, n), predicate="within")
    best = np.full(len(lat), -1)
    people = np.array([m["population"] or 0 for m in look.m])
    for p, a in zip(point, area):  # a lake is no municipality: prefer the one with inhabitants
        if best[p] < 0 or people[a] > people[best[p]]:
            best[p] = a
    keep = best >= 0
    ids = pa.table({"id": t["id"].filter(pa.array(keep)),
                    "bfs": pa.array([look.m[a]["bfs"] for a in best[keep]]),
                    "canton": pa.array([look.m[a]["canton"] for a in best[keep]])})
    con = duckdb.connect()
    con.register("ids", ids)
    con.execute(f"""copy (select p.*, i.bfs, i.canton from '{RAW}/overture_ch.parquet' p join ids i using (id))
                    to '{RAW}/places_ch.parquet' (format parquet, compression zstd)""")
    print(con.execute(f"""select canton, count(*), sum((addresses[1].region is null)::int) without_region
                          from '{RAW}/places_ch.parquet' group by 1 order by 2""").fetchall())


if __name__ == "__main__":
    main()
