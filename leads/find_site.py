"""Look for a website the map does not know: e-mail domain first, then obvious domain names.

A guess counts only if the page itself proves that it belongs to this business (phone, street or postcode + name).
"""
import concurrent.futures as cf
import json
import re
import threading
import time

import requests

from analyze import analyze
from fetch_sites import DATA, load
from normalize import FREEMAIL, ascii_fold, host_of

DROP = set("gmbh ag sa sarl sagl kg klg gmbhcokg co cie dr med dent vet prof dipl und and et e the der die das le la les "
           "il by inh fmh frau herr mag phil lic eidg".split())
PREFIX = {
    "restaurant": ("restaurant", "gasthaus", "gasthof", "hotel"), "cafe": ("cafe", "restaurant"), "bar": ("bar",),
    "pub": ("pub",), "fast_food": ("restaurant",), "hairdresser": ("coiffure", "coiffeur", "salon"),
    "beauty": ("kosmetik", "beauty"), "bakery": ("baeckerei",), "butcher": ("metzgerei",), "florist": ("blumen",),
    "doctors": ("praxis", "dr", "arztpraxis"), "doctor": ("praxis", "dr", "arztpraxis"),
    "dentist": ("zahnarzt", "zahnarztpraxis", "praxis", "dr"), "veterinary": ("tierarzt", "tierarztpraxis"),
    "pharmacy": ("apotheke",), "chemist": ("drogerie",), "physiotherapist": ("physio", "physiotherapie"),
    "car_repair": ("garage",), "car": ("garage", "auto"), "bicycle": ("velo", "bike"), "hotel": ("hotel", "restaurant"), "guest_house": ("gasthaus", "hotel"),
    "massage": ("massage",), "tailor": ("schneiderei",), "carpenter": ("schreinerei",), "painter": ("maler",),
    "plumber": ("sanitaer",), "electrician": ("elektro",), "optician": ("optik",), "farm": ("hofladen", "hof"),
    "clothes": ("boutique", "mode"), "shoes": ("schuhe",), "jewelry": ("goldschmied",),
}
GENERIC = set("restaurant gasthaus gasthof cafe bar pub coiffure coiffeur salon hair kosmetik beauty baeckerei metzgerei "
              "blumen praxis zahnarzt zahnarztpraxis arztpraxis tierarzt tierarztpraxis apotheke drogerie physio "
              "physiotherapie garage auto velo bike hotel massage schneiderei schreinerei maler sanitaer elektro optik "
              "hofladen hof boutique mode schuhe pizzeria pizza kebab kebap imbiss take away takeaway bistro shop laden "
              "studio center zentrum nails nail thai asia food haus kita kinderkrippe bibliothek galerie sport fitness "
              "yoga atelier design art wine wein weine kiosk markt dorf stadt zug swiss schweiz".split())


def words(name):
    w = [x for x in re.split(r"[^a-z0-9]+", ascii_fold(name.replace("'", "").replace("’", ""))) if x]
    return [x for x in w if x not in DROP]


def candidates(b, limit=26):
    out = _candidates(b, b["name"], 20)
    reg = b.get("register") or {}
    if reg.get("match", "").startswith("name"):
        legal = re.sub(r",.*|\bin liquidation\b", "", reg["name"], flags=re.I)
        out += [x for x in _candidates({**b, "email": None}, legal, 8) if x not in out]
    return out[:limit]


def _candidates(b, name, limit):
    out = []
    if b["email"] and b["email"].split("@")[1] not in FREEMAIL:
        out.append(b["email"].split("@")[1])
    w = words(re.split(r"[|/(]| - ", name)[0])[:5]
    if not w:
        return out
    towns = list(dict.fromkeys(ascii_fold(re.split(r"[ (/]", x)[0]) for x in (b["locality"], b["municipality"]) if x))
    core = [x for x in w if x not in GENERIC] or w
    pre = [p for p in PREFIX.get(b["category"], ()) if p not in w]
    stems = []
    if len(w) > 1 or w[0] not in GENERIC:
        stems.append(w)
    stems += [[p] + w for p in pre]
    if core != w:
        stems += [[p] + core for p in pre[:1]] + ([core] if len("".join(core)) > 5 else [])
    if len(core) > 1 and b["category"] in ("doctors", "doctor", "dentist", "veterinary"):
        stems += [[p, core[-1]] for p in ("praxis", "dr")]
    names = []
    for s in stems:
        names += ["-".join(s), "".join(s)]
    for t in [t for t in towns if t not in w][:2]:
        names += [f"{'-'.join(w)}-{t}", f"{''.join(w)}{t}", f"{''.join(w)}-{t}"]
        if core != w:
            names += [f"{'-'.join(core)}-{t}", f"{''.join(core)}{t}"]
    out += [n + ".ch" for n in dict.fromkeys(names) if 4 < len(n) < 45]
    if len("".join(w)) > 7:
        out.append("".join(w) + ".com")
    return list(dict.fromkeys(out))[:limit]


LOCAL = threading.local()


def resolves(domain, wait=8):
    """True / False, or None when there was no clear answer (an overloaded name server is not a "no")."""
    if not hasattr(LOCAL, "http"):
        LOCAL.http = requests.Session()
    try:
        r = LOCAL.http.get("https://cloudflare-dns.com/dns-query", params={"name": domain, "type": "A"},
                           headers={"Accept": "application/dns-json"}, timeout=wait)
        d = r.json() if r.ok else {}
    except (requests.RequestException, ValueError):
        return None
    if d.get("Status") == 0:
        return any(x["type"] == 1 for x in d.get("Answer", []))
    return False if d.get("Status") == 3 else None


def mail_works(domain):
    """Can this domain receive mail at all? None = no clear answer."""
    for kind, code in (("MX", 15), ("A", 1)):
        try:
            d = requests.get("https://cloudflare-dns.com/dns-query", params={"name": domain, "type": kind},
                             headers={"Accept": "application/dns-json"}, timeout=10).json()
        except (requests.RequestException, ValueError):
            return None
        if d.get("Status") == 3:
            return False
        if d.get("Status") != 0:
            return None
        if any(x["type"] == code and x["data"].strip() != "0 ." for x in d.get("Answer", [])):
            return True
    return False


def existing(domains, workers=32, budget=60):
    """Which domains exist; answers are remembered, so an interrupted run continues where it stopped."""
    cache_file = DATA / "dns.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    todo, end = [d for d in sorted(domains) if d not in cache], time.time() + budget
    with cf.ThreadPoolExecutor(workers) as ex:
        for d, ok in zip(todo, ex.map(lambda d: resolves(d) if time.time() < end else None, todo)):
            if ok is not None:
                cache[d] = ok
        slow = [d for d in todo if d not in cache][:200]  # slow name servers get a second, patient try
        for d, ok in zip(slow, ex.map(lambda d: resolves(d, 15) if time.time() < end + 20 else None, slow)):
            if ok is not None:
                cache[d] = ok
    cache_file.write_text(json.dumps(cache))
    return {d for d in domains if cache.get(d)}, [d for d in domains if d not in cache]


def digits(p):
    return re.sub(r"\D", "", p or "")[-9:]


def proof(b, domain):
    """Why this page belongs to business b, or None."""
    d = load(f"https://{domain}/")
    if not d:
        return None
    a = analyze(d)
    if a["status"] not in ("ok", "dated", "outdated"):
        return None
    page = ascii_fold(" ".join((a["title"] or "", a["text"], a.get("contact_text", ""))))
    phones = {digits(p) for p in a["phones"]}
    if b["phone"] and digits(b["phone"]) in phones | {digits(x) for x in re.findall(r"[\d+][\d\s/().\-]{8,18}\d", page)}:
        return "phone"
    if b["email"] and b["email"].split("@")[1] == host_of(f"https://{domain}/") and b["email"] in page + " ".join(a["emails"]):
        return "email"
    street = ascii_fold(b["street"] or "")
    street = re.sub(r"str\.?\b", "strasse", re.sub(r"\s+", " ", street)).strip()
    norm = re.sub(r"str\.", "strasse", page)
    core = [x for x in words(b["name"]) if x not in GENERIC] or words(b["name"])
    named = all(x in page or x in domain.replace("-", "") for x in core)
    if named and street and re.search(r"\d", street) and street in norm:
        return "address"
    towns = {ascii_fold(x) for x in (b["locality"], b["municipality"]) if x}
    if not [x for x in core if x not in towns and x not in GENERIC]:
        return None  # "Restaurant Zugerberg" on zugerberg.ch: the place, not the business
    here = any(re.search(rf"\b{re.escape(t)}\b", page) for t in towns)
    if named and here and b["postcode"] and re.search(rf"\b{b['postcode']}\b", page):
        return "postcode+name"
    # weaker: right name and right place, but no address on the page
    stem, full = domain.rsplit(".", 1)[0].replace("-", ""), "".join(words(b["name"]))
    if named and here and len("".join(core)) >= 6 and (full in stem or any(t in stem for t in towns)):
        return "likely"
    return None
