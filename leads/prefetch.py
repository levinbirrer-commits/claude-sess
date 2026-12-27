"""Fetch the websites that Overture lists, while the map data is still being collected (the later steps reuse them).

Usage: python3 prefetch.py [--count] AI AR ...
"""
import sys

import duckdb

import fetch_sites
import merge
from analyze import DIRECTORY
from normalize import CHAINS, CLOSED, PUBLIC, host_of


def urls(canton, chains):
    out = set()
    for o in merge.load(canton):
        if (o["conf"] < 0.75 or not o["cat"] or o["status"] in ("permanently_closed", "temporarily_closed") or o["brand"]
                or merge.NOT_LOCAL.search(o["name"]) and o["cat"] not in ("veterinary", "dentist") or CHAINS.search(o["name"])
                or PUBLIC.search(o["name"]) or CLOSED.search(o["name"]) or not o["street"]):
            continue
        for u in o["websites"][:2]:
            h = host_of(u)
            if not DIRECTORY.search(h) and chains.get(h, 0) < 6:
                out.add(u)
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--count"]
    chains, total = merge.multi_location_hosts(duckdb.connect()), 0
    for c in args:
        u = urls(c, chains)
        total += len({fetch_sites.key(x) for x in u})
        if "--count" in sys.argv:
            print(c, len({fetch_sites.key(x) for x in u}), end=" | ", flush=True)
        else:
            print(c, end=": ", flush=True)
            fetch_sites.run(u, workers=32)
    print("total", total)
