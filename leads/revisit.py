#!/usr/bin/env python3
"""A website that was down gets a second visit, at least half an hour later: python3 revisit.py ZG LU ...

Only pages with a server error and sites that did not answer; what was fine before is left alone. Run "build.py ZG guess"
afterwards: a fitting domain name may answer now.
"""
import collections
import json
import sys
import time

import fetch_sites
from build import listed, stage, verdicts

WAIT = 1800


def due(canton):
    rows = json.loads(stage(canton).read_text())
    unproven = {u for r in rows if not r.get("guessed")
                for u in (r.get("possible"), r.get("maybe_site") and f"https://{r['maybe_site']}/") if u}
    v = verdicts(sorted({u for r in rows for u in listed(r)}), canton)
    for u, a in [*v.items(), *verdicts(sorted(unproven), canton + "_guess").items()]:
        if a and (a["status"] == "unreachable" or a["status"] in ("error_page", "under_construction") and (a["http_status"] or 0) >= 500):
            f = fetch_sites.STORE / f"{fetch_sites.key(u)}.json.gz"
            if time.time() - f.stat().st_mtime > WAIT:
                yield u


def main():
    urls = sorted({u for c in sys.argv[1:] for u in due(c)})
    print(len(urls), "to visit again", flush=True)
    fetch_sites.run(urls, workers=24, budget=3000, retry=True)
    print("now:", dict(collections.Counter((fetch_sites.load(u) or {}).get("outcome") for u in urls)))


if __name__ == "__main__":
    main()
