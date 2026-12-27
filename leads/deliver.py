#!/usr/bin/env python3
"""Turn the graded cantons into the files to hand over: one folder per canton with files of 1000 businesses, the best first,
plus the best leads of the whole country in one file. Branches of one firm are linked, chains are left out.

  python3 deliver.py [size of the top list]
"""
import collections
import html
import json
import pathlib
import re
import sys
import zipfile

from analyze import DIRECTORY
from export import ABROAD, CANTON, DATA, TODAY, document
from find_site import digits
from hosts import PORTAL
from normalize import SOCIAL, host_of

SIZE = 1000
NOT_THEIR_OWN = ("none", "social_only", "directory_only", "placeholder", "operator_site", "unconfirmed")
SHARED = ("sites.google.com", "bit.ly", "linktr.ee")
GOODBYE = re.compile(r"geschlossen|schliessung|geschäftsaufgabe|betriebsaufgabe|auf wiedersehen|ruhestand|pensionierung|"
                     r"\bferm(é|ée|eture)\b|cessation|\bchius[oa]\b|\bclosed\b", re.I)


def tidy(x, key=None):
    """No line breaks, double spaces, HTML codes or broken street names from the sources; Swiss streets are written with ss."""
    if isinstance(x, dict):
        return {k: tidy(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [tidy(v, key) for v in x]
    if isinstance(x, str):
        x = " ".join(html.unescape(x).split())
        if key == "street":
            x = x.replace("ß", "ss") if "\ufffd" not in x else ""
        return x or None
    return x


def load(f):
    """The graded businesses of a canton, without shops and phone numbers from overseas that a source has mixed up."""
    leads = [tidy(x) for x in json.loads(f.read_text())["businesses"]]
    leads = [x for x in leads if x["source_ids"]["osm"] or not ABROAD.search(x["address"]["street"] or "")]
    ashore = {x["address"]["city"]: (x["address"]["municipality"], x["city_population"]) for x in leads if x["city_population"]}
    for x in leads:
        if not x["city_population"] and x["address"]["city"] in ashore:  # ships and bathing places, mapped in the lake
            x["address"]["municipality"], x["city_population"] = ashore[x["address"]["city"]]
        if GOODBYE.search(x["website"]["title"] or "") and not any("schliesst" in v for v in x["verify_first"]):
            x["verify_first"].insert(0, f"Titel der Website: «{x['website']['title'][:80]}». Prüfen, ob der Betrieb noch offen ist")
        if x["contact"]["phone"] and not re.match(r"\+[34]", x["contact"]["phone"]):
            x["contact"].update(has_phone=False, phone=None, phone_source=None)
    return leads


def own_host(x):
    w = x["website"]
    h = host_of(w["url"]) if w["url"] and w["status"] not in NOT_THEIR_OWN else None
    return h if h and h not in SHARED and not SOCIAL.search(h) and not DIRECTORY.search(h) and not PORTAL.search(h) else None


def marks(x):
    """What tells that two entries belong to one customer: website, phone number, e-mail address, registered company."""
    reg, h = x["commercial_register"], own_host(x)
    if h:
        yield "host", h
    if x["contact"]["phone"]:
        yield "phone", digits(x["contact"]["phone"])
    if x["contact"]["email"]:
        yield "email", x["contact"]["email"].lower()
    if (reg["match"] or "").startswith("name"):
        yield "firm", x["address"]["canton"], reg["company"]


def customers(leads):
    """Group the entries by customer (all that are linked by a mark, directly or through another entry)."""
    first, parent = {}, list(range(len(leads)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, x in enumerate(leads):
        for m in marks(x):
            parent[root(i)] = root(first.setdefault(m, i))
    groups = collections.defaultdict(list)
    for i, x in enumerate(leads):
        groups[root(i)].append(x)
    return list(groups.values())


def chains(leads, towns=4):
    """Websites that serve several towns belong to a chain that has somebody for its website already."""
    at = collections.defaultdict(set)
    for x in leads:
        if own_host(x):
            at[own_host(x)].add((x["address"]["canton"], x["address"]["municipality"]))
    return {h for h, t in at.items() if len(t) >= towns}


def main(top):
    out, table = DATA / "deliver", {}
    out.mkdir(exist_ok=True)
    every = {c: load(f) for c in sorted(CANTON) if (f := DATA / "out" / f"{c}.json").exists()}
    print("fehlt:", sorted(set(CANTON) - set(every)) or "nichts")
    chain = chains([x for leads in every.values() for x in leads])
    every = {c: [x for x in leads if own_host(x) not in chain] for c, leads in every.items()}
    rank = lambda x: (-x["improvement"]["score"], -x["_rank"], x["id"])
    best = []
    for group in customers([x for leads in every.values() for x in leads]):
        group.sort(key=rank)
        best.append(group[0])
        for x in group:
            x["same_customer"] = [y["id"] for y in group if y is not x][:10]
    best.sort(key=rank)

    pack = out / f"leads_schweiz_{TODAY}.zip"
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for c, leads in every.items():
            parts = [leads[i:i + SIZE] for i in range(0, len(leads), SIZE)]
            if len(parts) > 1 and len(parts[-1]) < SIZE // 5:  # no file with a handful of businesses
                parts[-2:] = [parts[-2] + parts[-1]]
            for i, part in enumerate(parts):
                a, b = i * SIZE + 1, i * SIZE + len(part)
                doc = document(part, f"Kleine lokale Betriebe im Kanton {CANTON[c]}, sortiert nach Website-Bedarf: Rang {a} bis {b}",
                               canton=c, part=i + 1, parts=len(parts), businesses_in_canton=len(leads))
                z.writestr(f"{c}_{CANTON[c].replace('. ', '-').replace(' ', '-')}/leads_{c}_{a:05d}-{b:05d}.json",
                           json.dumps(doc, ensure_ascii=False, indent=1))
            g = collections.Counter(x["improvement"]["grade"] for x in leads)
            table[c] = {"name": CANTON[c], "businesses": len(leads), **{k: g.get(k, 0) for k in "ABCDE"}}
        n = sum(len(leads) for leads in every.values())
        z.writestr("uebersicht.json", json.dumps({"created": TODAY.isoformat(), "businesses": n, "cantons": table},
                                                 ensure_ascii=False, indent=1))
    f = out / f"leads_schweiz_top{top}_{TODAY}.json"
    f.write_text(json.dumps(document(best[:top], f"Die {top} besten Leads der ganzen Schweiz, sortiert nach Website-Bedarf "
                                                 "(jeder Kunde nur einmal)", businesses_found_in_switzerland=n), ensure_ascii=False, indent=1))
    print(n, "Betriebe,", len(best), "Kunden;", *(f"{p.name} {p.stat().st_size / 1e6:.1f} MB" for p in (pack, f)))
    print("Ketten:", len(chain), sorted(chain))
    for c, t in table.items():
        print(c, t)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
