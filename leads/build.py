#!/usr/bin/env python3
"""Pipeline for one canton. Steps can be repeated, everything that was fetched is remembered.

Several cantons can run side by side: every file they write carries the canton in its name.

  python3 build.py ZG merge    combine sources, clean, remove chains
  python3 build.py ZG refresh  apply improved matching rules to a finished canton, then guess again
  python3 build.py ZG fetch    visit all listed websites
  python3 build.py ZG guess    look for unlisted websites of businesses without a working one (run usual.py first)
  python3 build.py ZG render   write the list for render.js (real browser check)
  python3 build.py ZG export   grade all businesses (data/out/ZG.json); deliver.py turns that into the finished files
"""
import collections
import concurrent.futures as cf
import gzip
import hashlib
import json
import pathlib
import pickle
import re
import sys

import numpy as np

import design
import fetch_sites
import find_site
import merge
import register
import resolver
from addresses import Addresses
import analyze as pages
from analyze import DIRECTORY, analyze
from fetch_sites import DATA
from geo import Lookup
from hosts import FREEMAIL, by_host, ordinary_words
from names import GENERIC, TRADE, umlauts
from normalize import ascii_fold, host_of, records, town_page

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
    lang = json.loads((DATA / "languages.json").read_text())
    common = merge.Common(rows, lookup.m)
    places = merge.load(canton)
    used = merge.enrich(rows, places, common)
    add = merge.additions(rows, places, used, lookup, canton, common)
    for a in add:  # official place name for the postcode of the position
        a["postcode"], a["locality"] = adr.place(a["lat"], a["lon"])
    hosts = collections.Counter(host_of(r["website"]) for r in rows + add if r["website"])
    chains = merge.multi_location_hosts()
    keep = no_chains(rows + add, chains, hosts, stats)
    drop = review(canton)["exclude"]
    stats["not a small local business (checked by hand)"] = sum(1 for r in keep if r["name"] in drop)
    keep = [r for r in keep if r["name"] not in drop]
    n = len(keep)
    keep = merge.unite(keep, common)
    for r in keep:
        r["lang"] = lang.get(str(r["bfs"]), "de")
    stats["same business listed twice"] = n - len(keep)
    keep = in_register(keep, canton, common, stats)
    known_by_phone(keep, chains)
    stats["website known by phone number"] = sum(bool(r["phone_sites"]) for r in keep)
    stats["found in the company register"] = sum(bool(r["register"]) for r in keep)
    stats["only in Overture"] = sum(1 for r in keep if not r["osm"])
    stage(canton).write_text(json.dumps(keep, ensure_ascii=False))
    (DATA / f"stats_{canton}.json").write_text(json.dumps(stats))
    print(canton, len(keep), "businesses", dict(stats))


def no_chains(rows, chains, hosts, stats):
    """Leave out branches of chains and businesses that a source reports as closed."""
    keep = []
    for r in rows:
        o = r.get("overture") or {}
        h = next((host_of(w) for w in [r["website"]] + o.get("websites", []) if w), None)
        if h and h not in ("bit.ly",) and not DIRECTORY.search(h) and (chains.get(h, 0) >= 6 or hosts[h] >= 4):
            stats["chain (many locations)"] += 1
        elif o.get("status") == "permanently_closed" and (r["osm_updated"] or "") < "2026-06":
            stats["closed according to Overture"] += 1
        else:
            keep.append(r)
    return keep


def in_register(rows, canton, common, stats):
    """Compare with the company register and leave out companies that are being dissolved."""
    register.attach(rows, canton, common)
    ended = [r for r in rows if r["register"] and r["register"]["liquidation"] and r["register"]["match"].startswith("name")
             and r["register"]["same_firm"]]
    stats["company in liquidation"] = len(ended)
    print("in liquidation:", [(r["name"], r["register"]["name"]) for r in ended][:12])
    return [r for r in rows if r not in ended]


def known_by_phone(rows, chains):
    by_phone = merge.sites_by_phone()
    for r in rows:  # no website, but the phone number is listed with one under another name
        found = by_phone.get(find_site.digits(r["phone"]), {}) if r["phone"] and not listed(r) else {}
        r["phone_sites"] = [x for x in found.values() if chains.get(host_of(x[0]), 0) < 6] if len(found) <= 2 else []


def do_refresh(canton):
    """Apply improved matching rules to a finished canton without losing the websites already found for it."""
    rows, stats, chains = json.loads(stage(canton).read_text()), collections.Counter(), merge.multi_location_hosts()
    for r in rows:
        r["name"] = umlauts(r["name"]) if r.get("lang") == "de" else r["name"]
    common = merge.Common(rows, Lookup().m)
    have = lambda r: [r[k] for k in ("phone", "email", "website")]
    bare = [r for r in rows if r["osm"] and not r["overture"]]
    before, taken = {id(r): have(r) for r in bare}, {r["overture"]["id"] for r in rows if r["overture"]}
    merge.enrich(bare, [o for o in merge.load(canton) if o["id"] not in taken], common)
    new = [r for r in bare if r["overture"]]
    hosts = collections.Counter(host_of(r["website"]) for r in rows if r["website"])
    stay = {id(r) for r in no_chains(new, chains, hosts, stats)}
    rows = [r for r in rows if id(r) in stay or id(r) not in {id(x) for x in new}]
    changed = [r for r in rows if id(r) in stay and have(r) != before[id(r)]]
    known_by_phone([r for r in changed if not r.get("guessed")], chains)
    rows = in_register(rows, canton, common, stats)
    stage(canton).write_text(json.dumps(rows, ensure_ascii=False))
    print(canton, len(rows), "businesses;", len(new), "found in Overture,", len(changed), "with new contact data;",
          sum(bool(r["register"] and r["register"].get("ended")) for r in rows), "with a dissolved namesake;", dict(stats))


CODE = pathlib.Path(__file__).parent
VERSION = hashlib.sha1(b"".join((CODE / f).read_bytes() for f in ("analyze.py", "normalize.py", "design.py"))).hexdigest()


NEVER = re.compile(r"(?!)")


def verdict(url):
    d = fetch_sites.load(url)
    a = analyze(d) if d else None
    if ordinary_words(a):  # judge it like any other page
        usual, pages.BUILDING = pages.BUILDING, NEVER
        a, pages.BUILDING = analyze(d), usual
    if a and a["status"] in WORKING and town_page(a["final_url"] or url, a["text"]):
        a["status"], a["official"] = "directory_only", True
    if a and a["status"] in WORKING:
        a["look"] = np.array(design.features(d["html"], a), dtype="float32")
    if a and len(a["text"]) > 9000:  # names stand at the top, addresses at the bottom
        a["text"] = a["text"][:5000] + " … " + a["text"][-3500:]
    return url, a


def verdicts(urls, canton, workers=2):
    """Judge all pages of a canton; results are kept until a page is fetched again or the rules change."""
    f = DATA / "verdicts" / f"{canton}.pkl.gz"
    f.parent.mkdir(exist_ok=True)
    version, old = pickle.loads(gzip.decompress(f.read_bytes())) if f.exists() else (None, {})
    old = old if version == VERSION else {}
    stamp = lambda u: (fetch_sites.STORE / f"{fetch_sites.key(u)}.json.gz")
    now = {u: stamp(u).stat().st_mtime if stamp(u).exists() else None for u in urls}
    todo = [u for u in urls if u not in old or old[u][0] != now[u] or ordinary_words(old[u][1])]
    if todo:
        with cf.ProcessPoolExecutor(workers) as ex:
            for u, a in ex.map(verdict, todo, chunksize=8):
                old[u] = (now[u], a)
        f.write_bytes(gzip.compress(pickle.dumps((VERSION, old)), 1))
    return {u: by_host(u, old[u][1]) for u in urls}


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
    urls = {u for r in rows for u in listed(r)} | {x[0] for r in rows for x in r["phone_sites"]}
    return fetch_sites.run(sorted(urls), budget=budget)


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
    own = [x for x in core if x not in GENERIC]  # "Anna Muster Fotografie" at annamuster.ch
    return len(w) > 1 and stem == full or short in stem and any(t in stem for t in town) or \
        len(own) > 1 and len("".join(own)) > 8 and stem == "".join(own) or \
        stem in {t + short for t in TRADE[r["lang"]].get(r["category"], "").split()}


def do_guess(canton, budget):
    """Try obvious domain names for businesses without a working website. Can be repeated after a change of rules or data."""
    rows = json.loads(stage(canton).read_text())
    v = verdicts(sorted({u for r in rows for u in listed(r)}), canton)
    need = [r for r in rows if not (choose(r, v) and v[choose(r, v)]["status"] in WORKING + ("not_checkable",))]
    cand = [find_site.candidates(r) for r in need]
    exist, open_ = resolver.existing({c for cs in cand for c in cs}, canton, budget=budget)
    mail_at = {r["email"].split("@")[1] for r in need if r["email"]} - FREEMAIL - exist  # some only have a www address
    www, more_ = resolver.existing({f"www.{d}" for d in mail_at}, canton, budget=budget)
    exist, open_ = exist | {d.removeprefix("www.") for d in www}, open_ + more_
    left = fetch_sites.run([f"https://{d}/" for d in sorted(exist)], budget=budget)
    judged = verdicts([f"https://{d}/" for d in sorted(exist)], canton + "_guess")
    page = {host_of(u): a for u, a in judged.items() if a}
    seen = {c: a["status"] for c, a in page.items()}
    lost = {d for d, st in seen.items() if st == "hijacked"}
    pairs = [(i, c) for i, cs in enumerate(cand) for c in cs if c in exist and c in page]
    with cf.ProcessPoolExecutor(2) as ex:
        found = dict(zip(pairs, ex.map(find_site.proof, [need[i] for i, _ in pairs], [c for _, c in pairs],
                                       [page[c] for _, c in pairs], chunksize=20)))
    hits, wrong = collections.Counter(), review(canton).get("not_theirs", {})
    twin = verdicts(sorted({x[0] for r in need for x in r["phone_sites"]}), canton + "_phone")
    on_page = find_site.phone_index(v, judged)
    owner = {host_of(u): r["name"] for r in rows for u in listed(r)[:1]}
    for i, r in enumerate(need):
        town = {ascii_fold(x) for x in (r["locality"], r["municipality"]) if x}
        pre = TRADE[r["lang"]].get(r["category"], "").split()
        core = [x for x in find_site.words(r["name"]) if x not in GENERIC and x not in town]
        r["lost_domain"] = next((c for c in cand[i] if c in lost and core and all(x in c.replace("-", "") for x in core)
                                 and (any(t in c for t in town) or c.startswith(tuple(pre) or "#"))), None)
        c = next((c for c in cand[i] if found.get((i, c)) and wrong.get(r["name"]) != c), None)
        r["guessed"], r["guess_proof"] = ([f"https://{c}/"], found[(i, c)]) if c else ([], None)
        if c:
            hits[r["guess_proof"]] += 1
        # a fitting domain that could not be looked at, or a page at exactly this name that does not say where it is
        r["possible"] = next((f"https://{c}/" for c in cand[i] if seen.get(c) in UNKNOWN and plausible(c, r)), None)
        why = {c: find_site.exact_name(r, page[c], c) for c in cand[i] if not r["guessed"] and seen.get(c) in WORKING and plausible(c, r)}
        r["exact"] = next(([f"https://{c}/", w] for c, w in why.items() if w), None)
        one_word = "".join(find_site.words(r["name"]))
        r["maybe_site"] = next((c for c in cand[i] if seen.get(c) in UNKNOWN and c == one_word + ".ch" and one_word not in town), None)
        # the website of a parent company behind the phone number or the e-mail address
        r["operator_site"] = r["operator_name"] = None
        shown = on_page.get(find_site.digits(r["phone"]), {}) if r["phone"] and not r["guessed"] else {}
        shown = [(u, owner.get(h) or h) for h, u in shown.items()] if len(shown) <= 2 else []
        for u, other in r["phone_sites"] + shown:
            a = twin.get(u) or v.get(u) or judged.get(u) or {}
            if r["guessed"] or a.get("status") not in WORKING:
                continue
            if find_site.names_it(r["name"], a, host_of(u), other):
                r["guessed"], r["guess_proof"] = [u], "phone_directory"
                hits["phone_directory"] += 1
            elif not r["operator_name"]:
                r["operator_site"], r["operator_name"] = u, other
        mail = (r["email"] or "").split("@")[-1]
        if not r["operator_name"] and mail not in FREEMAIL and seen.get(mail) in WORKING and not r["guessed"]:
            r["operator_site"] = f"https://{mail}/"
        # a fitting domain that shows nothing but an error or a building site
        r["broken"] = next(([f"https://{c}/", seen[c]] for c in cand[i] if seen.get(c) in ("error_page", "suspended", "under_construction")
                            and plausible(c, r)), None)
        for k in ("possible", "exact", "broken"):
            hits[k] += bool(r[k] and not r["guessed"])
        hits["operator"] += bool(r["operator_site"])
    stage(canton).write_text(json.dumps(rows, ensure_ascii=False))
    print(f"{len(need)} without working website: {dict(hits)}; "
          f"open: {len(open_)} lookups, {left} fetches")


def do_render(canton):
    """List the sites whose source text looks unfit for phones or empty: only a real browser can tell for sure."""
    rows = json.loads(stage(canton).read_text())
    v = verdicts(sorted({u for r in rows for u in listed(r)}), canton)
    out = {}
    for r in rows:
        u = choose(r, v)
        if u and (v[u]["status"] == "empty" or v[u]["status"] in WORKING and any(i["code"] == "not_mobile" for i in v[u]["issues"])):
            out[fetch_sites.key(u)] = v[u]["final_url"] or u
    d = DATA / "render"
    d.mkdir(exist_ok=True)
    todo = sorted(x for x in out.items() if not (d / f"{x[0]}.json").exists())
    (d / f"list_{canton}.json").write_text(json.dumps(todo))
    print(len(out), "sites,", len(todo), "still to look at")


if __name__ == "__main__":
    c, step = sys.argv[1], sys.argv[2]
    arg = int(sys.argv[3]) if len(sys.argv) > 3 else None
    if step == "merge":
        do_merge(c)
    elif step == "refresh":
        do_refresh(c)
    elif step == "fetch":
        do_fetch(c, arg or 60)
    elif step == "guess":
        do_guess(c, arg or 60)
    elif step == "render":
        do_render(c)
    elif step == "export":
        from export import export
        export(c, arg)
