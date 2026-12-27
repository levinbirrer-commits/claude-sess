#!/usr/bin/env python3
"""Compare all businesses without a website with every page that was visited anywhere in the country.

A page opened for one business often belongs to another one that is listed under a different name: it shows their phone
number, their e-mail address, or their name together with their full address. Run once after the last "build.py XX guess"
and before the export (guess would overwrite the findings).

  python3 elsewhere.py [show]     show = only print what would be found
"""
import collections
import concurrent.futures as cf
import gzip
import json
import pickle
import random
import re
import sys

from build import DATA, VERSION, WORKING, listed, stage
from export import CANTON
from find_site import digits, has_street, names_it, plain_street, words
from hosts import FREEMAIL, by_host
from names import GENERIC
from normalize import ascii_fold, host_of

PHONE, MAIL, PLACE = {}, {}, {}  # what to look for; filled before the workers start


def tokens(s):
    return set(re.findall(r"[a-z0-9]+", s))


def name_words(r):
    """What is special about a name: not the trade, not the town, not the street."""
    known = {ascii_fold(x) for x in (r["locality"], r["municipality"]) if x} | tokens(plain_street(r["street"]))
    return [x for x in words(r["name"]) if x not in GENERIC and x not in known and len(x) > 2]


def raw(f):
    version, old = pickle.loads(gzip.decompress(f.read_bytes()))
    return {u: a for u, (_, a) in old.items() if a} if version == VERSION else {}


def carries(own, title, host, page=frozenset()):
    """Another business can be in the same house, so with an address only a name in the title or domain counts, or a full name."""
    return bool(own) and (all(x in title or len(x) > 3 and x in host for x in own) or
                          len(own) > 1 and len("".join(own)) > 9 and all(x in page for x in own))


def scan(f):
    """All matches on the pages of one file: (business, proof, address of the page, host, is it their own website)."""
    out = []
    for u, a in raw(f).items():
        if a["status"] not in WORKING or len(a["phones"]) > 5:  # a directory
            continue
        found = [(b, "phone") for p in a["phones"] for b in PHONE.get(digits(p), ())]
        found += [(b, "email") for e in a["emails"][:6] for b in MAIL.get(e.lower(), ())]
        text = " ".join((a.get("title") or "", a["text"], a.get("contact_text") or ""))
        codes = set(re.findall(r"\b[1-9]\d{3}\b", text)) & PLACE.keys()
        host = host_of(a["final_url"] or u)
        title, plain = tokens(ascii_fold(a.get("title") or "")), host.replace("-", "")
        if 0 < len(codes) <= 4:
            page = plain_street(text)
            on_page = tokens(page)
            for b in (b for c in codes for b in PLACE[c]):
                if carries(b[3], title, plain, on_page) and has_street(b[4], page):
                    found.append((b, "address"))
        if found and by_host(u, a)["status"] in WORKING:
            for b, why in found:  # the photographer's e-mail address on the page of the butcher is no proof
                theirs = why == "address" or any(len(x) > 3 and x in plain for x in b[3]) or carries(b[3], title, plain) or \
                    why == "phone" and names_it(b[2], a, host)
                out.append((b[:2], why, u, host, theirs))
    return out


def main(show=False):
    rows = {c: json.loads(stage(c).read_text()) for c in sorted(CANTON)}
    owner = {}
    for c, rs in rows.items():
        good = {u for u, a in raw(DATA / "verdicts" / f"{c}.pkl.gz").items() if a["status"] in WORKING + ("not_checkable",)}
        for i, r in enumerate(rs):
            if any(u in good for u in listed(r)):
                owner.setdefault(host_of(next(u for u in listed(r) if u in good)), r["name"])
                continue
            b = (c, i, r["name"], name_words(r), r["street"])
            if r["phone"]:
                PHONE.setdefault(digits(r["phone"]), []).append(b)
            if r["email"]:
                MAIL.setdefault(r["email"].lower(), []).append(b)
            if b[3] and r["postcode"] and re.search(r"\d", r["street"] or ""):
                PLACE.setdefault(r["postcode"], []).append(b)
    print("Betriebe ohne Website mit Telefon:", sum(map(len, PHONE.values())), "mit E-Mail:", sum(map(len, MAIL.values())), flush=True)
    files = sorted((DATA / "verdicts").glob("[A-Z][A-Z]*.pkl.gz"), key=lambda f: -f.stat().st_size)
    hits = collections.defaultdict(dict)
    with cf.ProcessPoolExecutor(3) as ex:
        for found in ex.map(scan, files):
            for b, why, u, host, named in found:
                hits[b].setdefault(host, (why, u, named))
    done, sample = collections.Counter(), []
    for (c, i), h in hits.items():
        r = rows[c][i]
        named = [(x[0] == "address", host, x) for host, x in h.items() if x[2]]
        other = [(host, x) for host, x in h.items() if x[0] != "address"]
        if len(h) > 3:  # a page of a web host or a number of a call centre
            done["zu viele"] += 1
        elif named:
            _, host, (why, u, _) = min(named)
            done["eigene Website über " + why] += 1
            done["  davon bisher als fremde geführt"] += bool(r.get("operator_site"))
            if r.get("operator_site"):
                sample.append(("bisher fremd", c, r["name"], r["locality"], r["street"], host))
            r["guessed"], r["guess_proof"] = [u], why
            r["operator_site"] = r["operator_name"] = None
            sample.append((why, c, r["name"], r["locality"], r["street"], host))
        elif not r.get("operator_site") and len(other) <= 2 and other[0][0] not in FREEMAIL:
            r["operator_site"], r["operator_name"] = other[0][1][1], owner.get(other[0][0]) or other[0][0]
            done["Website eines anderen über " + other[0][1][0]] += 1
            sample.append(("operator", c, r["name"], r["locality"], r["street"], other[0][0]))
    print(dict(done))
    if show:
        random.seed(8)
        for why in ("phone", "email", "address", "operator", "bisher fremd"):
            pick = [x for x in sample if x[0] == why]
            for x in random.sample(pick, min(40, len(pick))):
                print(*x, sep=" | ")
        return
    for c, rs in rows.items():
        stage(c).write_text(json.dumps(rs, ensure_ascii=False))


if __name__ == "__main__":
    main("show" in sys.argv)
