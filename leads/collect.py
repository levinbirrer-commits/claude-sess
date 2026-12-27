#!/usr/bin/env python3
"""Step 1: collect local businesses of one canton from OpenStreetMap.

Usage: python3 collect.py ZG [LU ...]
Writes data/raw/<canton>_poi.json (cantons that are already there are skipped).
Data (c) OpenStreetMap contributors, ODbL.
"""
import json
import pathlib
import sys
import time

import requests

OVERPASS = "https://overpass.kumi.systems/api/interpreter"
RAW = pathlib.Path(__file__).parent / "data" / "raw"
UA = {"User-Agent": "local-business-research/1.0"}

AMENITY = ("restaurant|cafe|bar|pub|biergarten|fast_food|ice_cream|nightclub|library|dentist|doctors|"
           "veterinary|pharmacy|driving_school|childcare|kindergarten|music_school|language_school|"
           "dancing_school|cinema|theatre|arts_centre|studio|animal_boarding|animal_training|"
           "car_wash|boat_rental|bicycle_rental|events_venue|clinic")
LEISURE = ("fitness_centre|dance|sports_centre|bowling_alley|escape_game|sauna|miniature_golf|"
           "horse_riding|tanning_salon|indoor_play|amusement_arcade|trampoline_park")
TOURISM = "hotel|guest_house|hostel|motel|camp_site|gallery|museum|chalet"
HEALTH = ("physiotherapist|alternative|psychotherapist|podiatrist|optometrist|dentist|doctor|midwife|"
          "occupational_therapist|speech_therapist|nutrition_counselling|audiologist")
OFFICE = "travel_agent"

# three small questions per canton: the server lets them in much sooner than a big one
PARTS = (
    'nwr(area.ct)["shop"]["name"];',
    f'nwr(area.ct)["amenity"~"^({AMENITY})$"]["name"];',
    f'nwr(area.ct)["craft"]["name"]; nwr(area.ct)["healthcare"~"^({HEALTH})$"]["name"]; '
    f'nwr(area.ct)["leisure"~"^({LEISURE})$"]["name"]; nwr(area.ct)["tourism"~"^({TOURISM})$"]["name"]; '
    f'nwr(area.ct)["office"~"^({OFFICE})$"]["name"];',
)
POI = """[out:json][timeout:{timeout}][maxsize:{maxsize}];
area["ISO3166-2"="CH-{c}"]->.ct;
({what});
out center meta;"""


def fetch_part(canton, part):
    # The server admits a query only if the declared limits fit its free capacity,
    # so ask for little first and raise the limits only when a query really needs more.
    timeout, maxsize = 90, 64 * 2**20
    for attempt in range(40):
        query = POI.format(c=canton, what=PARTS[part], timeout=timeout, maxsize=maxsize)
        try:
            r = requests.post(OVERPASS, data={"data": query}, headers=UA, timeout=timeout + 60)
            if r.status_code == 200:
                data = r.json()
                remark = data.get("remark", "")
                if "error" not in remark.lower():
                    return data["elements"]
                timeout, maxsize = min(timeout * 2, 600), min(maxsize * 2, 2**30)
                err = remark[:150]
            else:
                err = f"HTTP {r.status_code}"
        except Exception as e:  # network trouble or bad JSON: wait and retry
            err = repr(e)[:150]
        wait = min(10 + 3 * attempt, 40)
        print(f"  {canton} {part + 1}/{len(PARTS)}: {err}, retry in {wait}s ({maxsize >> 20} MB)", flush=True)
        time.sleep(wait)
    return None


def fetch(canton):
    out = {}
    for part in range(len(PARTS)):
        f = RAW / f"{canton}_poi_{part}.json"  # finished parts survive an interruption
        els = json.loads(f.read_text()) if f.exists() else fetch_part(canton, part)
        if not els:
            return None
        f.write_text(json.dumps(els, ensure_ascii=False))
        out.update({(e["type"], e["id"]): e for e in els})
        time.sleep(3)
    for part in range(len(PARTS)):
        (RAW / f"{canton}_poi_{part}.json").unlink()
    return list(out.values())


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    failed = []
    for c in (a.upper() for a in sys.argv[1:]):
        out = RAW / f"{c}_poi.json"
        if out.exists():
            print(f"{c}: cached", flush=True)
            continue
        t = time.time()
        els = fetch(c)
        if not els:
            failed.append(c)
            print(f"{c}: FAILED", flush=True)
            continue
        for e in els:  # drop who edited the map, keep only when
            for k in ("user", "uid", "changeset", "version"):
                e.pop(k, None)
        out.write_text(json.dumps(els, ensure_ascii=False))
        print(f"{c}: {len(els)} elements in {time.time()-t:.0f}s", flush=True)
        time.sleep(5)
    print("DONE, failed:", failed or "none", flush=True)


if __name__ == "__main__":
    main()
