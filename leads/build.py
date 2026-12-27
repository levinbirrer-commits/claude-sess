#!/usr/bin/env python3
"""Pipeline for one canton. Steps can be repeated, everything that was fetched is remembered.

  python3 build.py ZG merge    combine sources, clean, remove chains
  python3 build.py ZG fetch    visit all listed websites
  python3 build.py ZG guess    look for unlisted websites of businesses without a working one
  python3 build.py ZG render   write the list for render.js (real browser check)
  python3 build.py ZG export N write the N best leads as JSON
"""
import collections
import concurrent.futures as cf
import json
import re
import sys

import fetch_sites
import find_site
import merge
import register
from addresses import Addresses
from analyze import DIRECTORY, analyze
from fetch_sites import DATA
from geo import Lookup
from normalize import FREEMAIL, ascii_fold, host_of, records

WORKING = ("ok", "dated", "outdated")
UNKNOWN = ("not_checkable", "unreachable")
PARTIAL = ("placeholder", "under_construction", "social_only", "directory_only")


def stage(canton):
    return DATA / f"stage_{canton}.json"


def review(canton):
    """Findings from looking at the screenshots and lists by eye."""
    f = DATA / f"review_{canton}.json"
    return json.loads(f.read_text()) if f.exists() else {"design": {}, "closed": {}, "hijacked": {}, "exclude": {}}


def do_merge(canton):
    stats, lookup = collections.Counter(), Lookup()
    rows = records(json.loads((DATA / "raw" / f"{canton}_poi.json").read_text()), canton, lookup, stats)
    adr = Addresses(canton)
    for r in rows:
        if not (r["street"] and r["postcode"] and r["locality"]):
            a = adr.nearest(r["lat"], r["lon"])
            if a:
                r["postcode"], r["locality"] = r["postcode"] or a[2], r["locality"] or a[3]
                if not r["street"]:
                    r["street"], r["street_guessed"] = f"{a[0]} {a[1]}".strip(), True
            else:
                pc, place = adr.place(r["lat"], r["lon"])
                r["postcode"], r["locality"] = r["postcode"] or pc, r["locality"] or place
    towns = {ascii_fold(m["name"]) for m in lookup.m if m["canton"] == canton}
    towns |= {ascii_fold(r["locality"]) for r in rows if r["locality"]}
    # words that many businesses share (region, valley, common surnames) say nothing about who is who
    freq = collections.Counter(t for r in rows for t in set(find_site.words(r["name"])))
    towns |= {t for t, n in freq.items() if n >= 4}
    places = merge.load(canton)
    used = merge.enrich(rows, places, towns)
    add = merge.additions(rows, places, used, lookup, canton, towns)
    for a in add:  # official place name for the postcode of the position
        a["postcode"], a["locality"] = adr.place(a["lat"], a["lon"])
    chains = merge.multi_location_hosts()
    keep, hosts = [], collections.Counter(host_of(r["website"]) for r in rows + add if r["website"])
    for r in rows + add:
        o = r.get("overture") or {}
        webs = [r["website"]] + o.get("websites", [])
        h = next((host_of(w) for w in webs if w), None)
        if h and h not in ("bit.ly",) and not DIRECTORY.search(h) and (chains.get(h, 0) >= 6 or hosts[h] >= 4):
            stats["chain (many locations)"] += 1
        elif o.get("status") == "permanently_closed" and (r["osm_updated"] or "") < "2026-06":
            stats["closed according to Overture"] += 1
        else:
            keep.append(r)
    drop = review(canton)["exclude"]
    stats["not a small local business (checked by hand)"] = sum(1 for r in keep if r["name"] in drop)
    keep = [r for r in keep if r["name"] not in drop]
    n = len(keep)
    keep = merge.unite(keep, towns)
    stats["same business listed twice"] = n - len(keep)
    register.attach(keep, canton, towns)
    ended = [r for r in keep if r["register"] and r["register"]["liquidation"] and r["register"]["match"].startswith("name")]
    stats["company in liquidation"] = len(ended)
    keep = [r for r in keep if r not in ended]
    print("in liquidation:", [(r["name"], r["register"]["name"]) for r in ended])
    stats["found in the company register"] = sum(bool(r["register"]) for r in keep)
    stats["only in Overture"] = sum(1 for r in keep if not r["osm"])
    stage(canton).write_text(json.dumps(keep, ensure_ascii=False))
    (DATA / f"stats_{canton}.json").write_text(json.dumps(stats))
    print(canton, len(keep), "businesses", dict(stats))


def verdict(url):
    d = fetch_sites.load(url)
    return url, analyze(d) if d else None


def verdicts(urls):
    with cf.ProcessPoolExecutor(4) as ex:
        return dict(ex.map(verdict, urls, chunksize=8))


def listed(r):
    out = [r["website"]] + (r.get("overture") or {}).get("websites", []) + r.get("guessed", [])
    return list(dict.fromkeys(u for u in out if u))


def choose(r, v):
    """Best website for a business: a working one wins, otherwise the first one listed."""
    urls = [u for u in listed(r) if v.get(u)]
    for ok in (WORKING, UNKNOWN[:1], PARTIAL, UNKNOWN[1:]):
        for u in urls:
            if v[u]["status"] in ok:
                return u
    return urls[0] if urls else None


def do_fetch(canton, budget):
    rows = json.loads(stage(canton).read_text())
    return fetch_sites.run(sorted({u for r in rows for u in listed(r)}), budget=budget)


def plausible(domain, r):
    """Is the domain exactly the name of this business, if need be with its trade word or its town?"""
    stem, tld = domain.rsplit(".", 1)
    stem = stem.replace("-", "")
    town = {ascii_fold(x) for x in (r["locality"], r["municipality"]) if x}
    w = find_site.words(r["name"])
    core = [x for x in w if x not in merge.FILLER and x not in town]
    if tld != "ch" or not core or len("".join(core)) < 3:
        return False
    full, short = "".join(w), "".join(core)
    return len(w) > 1 and stem == full or short in stem and any(t in stem for t in town) or \
        stem in {t + short for t in find_site.PREFIX.get(r["category"], ())}


def do_guess(canton, budget):
    rows = json.loads(stage(canton).read_text())
    v = verdicts(sorted({u for r in rows for u in listed(r)}))
    need = [r for r in rows if not (choose(r, v) and v[choose(r, v)]["status"] in WORKING + ("not_checkable",))]
    cand = {i: find_site.candidates(r) for i, r in enumerate(need)}
    exist, open_ = find_site.existing({c for cs in cand.values() for c in cs}, budget=budget)
    left = fetch_sites.run([f"https://{d}/" for d in sorted(exist)], budget=budget)
    seen = {host_of(u): a["status"] for u, a in verdicts([f"https://{d}/" for d in sorted(exist)]).items() if a}
    lost = {d for d, st in seen.items() if st == "hijacked"}
    pairs = [(i, c) for i in cand for c in cand[i] if c in exist]
    with cf.ProcessPoolExecutor() as ex:
        found = dict(zip(pairs, ex.map(find_site.proof, [need[i] for i, _ in pairs], [c for _, c in pairs], chunksize=6)))
    hits, wrong = collections.Counter(), review(canton).get("not_theirs", {})
    for i, r in enumerate(need):
        r["guessed"] = []
        town = {ascii_fold(x) for x in (r["locality"], r["municipality"]) if x}
        pre = find_site.PREFIX.get(r["category"], ())
        r["lost_domain"] = next((c for c in cand[i] if c in lost and (any(t in c for t in town) or c.startswith(tuple(pre) or "#"))), None)
        for c in cand[i]:
            if c in exist:
                p = found[(i, c)]
                if p and wrong.get(r["name"]) != c:
                    r["guessed"].append(f"https://{c}/")
                    r["guess_proof"] = p
                    hits[p] += 1
                    break
        # a fitting domain that could not be looked at, or the website of a parent company behind the e-mail address
        r["possible"] = next((f"https://{c}/" for c in cand[i] if seen.get(c) in UNKNOWN and plausible(c, r)), None)
        one_word = "".join(find_site.words(r["name"]))
        r["maybe_site"] = next((c for c in cand[i] if seen.get(c) in UNKNOWN and c == one_word + ".ch" and one_word not in town), None)
        mail = (r["email"] or "").split("@")[-1]
        r["operator_site"] = f"https://{mail}/" if mail not in FREEMAIL and seen.get(mail) in WORKING and not r["guessed"] else None
        hits["possible"] += bool(r["possible"] and not r["guessed"])
        hits["operator"] += bool(r["operator_site"])
    stage(canton).write_text(json.dumps(rows, ensure_ascii=False))
    print(f"{len(need)} without working website: {dict(hits)}; "
          f"open: {len(open_)} lookups, {left} fetches")


def do_render(canton):
    rows = json.loads(stage(canton).read_text())
    v = verdicts(sorted({u for r in rows for u in listed(r)}))
    out = {}
    for r in rows:
        u = choose(r, v)
        if u and v[u]["status"] in WORKING:
            out[fetch_sites.key(u)] = v[u]["final_url"]
    d = DATA / "render"
    d.mkdir(exist_ok=True)
    (d / f"list_{canton}.json").write_text(json.dumps(sorted(out.items())))
    print(len(out), "sites,", sum(1 for k in out if not (d / f"{k}.json").exists()), "still to render")


if __name__ == "__main__":
    c, step = sys.argv[1], sys.argv[2]
    arg = int(sys.argv[3]) if len(sys.argv) > 3 else None
    if step == "merge":
        do_merge(c)
    elif step == "fetch":
        do_fetch(c, arg or 60)
    elif step == "guess":
        do_guess(c, arg or 60)
    elif step == "render":
        do_render(c)
    elif step == "export":
        from export import export
        export(c, arg)
