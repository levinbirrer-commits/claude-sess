"""Combine OpenStreetMap records with Overture places: fill gaps, spot closed businesses, add missing ones."""
import re

import duckdb

from find_site import GENERIC, digits, words
from normalize import (CHAINS, CLOSED, GROUP_OF, PUBLIC, SOCIAL, ascii_fold, clean_email, clean_phone, clean_url, host_of,
                       metres)

FILE = "data/raw/overture_ch.parquet"

# Overture taxonomy -> our category (only local businesses with walk-in or household customers)
TAXO = {
    "hair_salon": "hairdresser", "barber": "hairdresser", "beauty_salon": "beauty", "nail_salon": "beauty",
    "tattoo_and_piercing": "tattoo", "massage_therapy": "massage", "massage": "massage", "day_spa": "beauty",
    "skin_care": "beauty", "tanning_salon": "tanning_salon", "bakery": "bakery", "butcher_shop": "butcher",
    "cheese_shop": "cheese", "chocolatier": "chocolate", "delicatessen": "deli", "florist": "florist",
    "flower_shop": "florist", "optician": "optician", "eyewear_and_optician": "optician", "jewelry_store": "jewelry",
    "shoe_store": "shoes", "clothing_store": "clothes", "womens_clothing_store": "clothes",
    "mens_clothing_store": "clothes", "boutique": "clothes", "childrens_clothing_store": "clothes",
    "bookstore": "books", "toy_store": "toys", "gift_shop": "gift", "bike_store": "bicycle",
    "bicycle_store": "bicycle", "bike_repair_maintenance": "bicycle", "automotive_repair": "car_repair",
    "auto_body_shop": "car_repair", "car_dealer": "car", "motorcycle_dealer": "motorcycle",
    "motorcycle_repair": "motorcycle", "tire_shop": "tyres", "dentist": "dentist", "general_dentistry": "dentist",
    "orthodontist": "dentist", "dental_hygienist": "dentist", "physical_therapy": "physiotherapist",
    "chiropractor": "alternative", "chiropractic": "alternative", "acupuncture": "alternative",
    "osteopathic_physician": "alternative", "naturopathic_holistic": "alternative", "podiatrist": "podiatrist",
    "podiatry": "podiatrist", "veterinarian": "veterinary", "pharmacy": "pharmacy", "drugstore": "chemist",
    "pet_groomer": "pet_grooming", "pet_store": "pet", "dog_trainer": "animal_training", "plumbing": "plumber",
    "electrician": "electrician", "painting": "painter", "painter": "painter", "carpenter": "carpenter",
    "carpentry": "carpenter", "roofing": "roofer", "landscaping": "gardener", "gardener": "gardener",
    "home_cleaning": "cleaning", "flooring_contractors": "floorer", "hvac_services": "hvac", "tiling": "tiler",
    "photographer": "photographer", "photography_service": "photographer", "travel_agency": "travel_agency",
    "travel_agents": "travel_agency", "driving_school": "driving_school", "music_school": "music_school",
    "language_school": "language_school", "dance_school": "dancing_school", "gym": "fitness_centre",
    "yoga_studio": "fitness_centre", "pilates_studio": "fitness_centre", "martial_arts_club": "fitness_centre",
    "hotel": "hotel", "bed_and_breakfast": "guest_house", "hostel": "hostel", "laundry_services": "laundry",
    "dry_cleaning": "dry_cleaning", "sewing_and_alterations": "tailor", "tailor": "tailor",
    "funeral_services_and_cemeteries": "funeral_directors", "caterer": "caterer", "winery": "winery",
    "brewery": "brewery", "library": "library", "art_gallery": "gallery", "child_care_and_day_care": "childcare",
    "locksmith": "locksmith", "upholstery": "upholsterer", "shoe_repair": "shoemaker",
}
BASIC = {
    "restaurant": "restaurant", "casual_eatery": "restaurant", "fast_food_restaurant": "fast_food", "cafe": "cafe",
    "coffee_shop": "cafe", "bar": "bar", "lounge": "bar", "food_truck_stand": "fast_food", "hotel": "hotel",
    "bed_and_breakfast": "guest_house", "dental_clinic": "dentist", "fitness_studio": "fitness_centre",
    "gym": "fitness_centre", "laundry_service": "laundry", "pharmacy_and_drug_store": "pharmacy",
}
FIX_CATEGORY = ((re.compile(r"\b(spa|massagen?)\b|wellness", re.I), "massage"),
                (re.compile(r"\b(naturheil|kinesiolog|akupunktur|chinesische medizin|tcm)", re.I), "alternative"),
                (re.compile(r"\bdr\.? ?m[ée]d\.? (?!dent|vet)", re.I), "doctors"),
                (re.compile(r"\b(fusspflege|podolog)", re.I), "podiatrist"))
TRADES = set("plumber electrician painter carpenter roofer gardener cleaning floorer hvac tiler photographer tailor "
             "caterer winery brewery upholsterer shoemaker".split())


def load(canton, con=None):
    con = con or duckdb.connect()
    rows = con.execute(f"""
        select id, names.primary, basic_category, taxonomy.primary, confidence, websites, socials, emails, phones,
               addresses[1].freeform, addresses[1].postcode, addresses[1].locality, operating_status,
               list_distinct(list_transform(sources, lambda x: x.dataset)), brand.names.primary,
               (bbox.ymin + bbox.ymax) / 2, (bbox.xmin + bbox.xmax) / 2
        from '{FILE}' where addresses[1].region in ('CH-{canton}', '{canton}')""").fetchall()
    keys = ("id name basic taxo conf websites socials emails phones street postcode locality status datasets brand "
            "lat lon").split()
    out = []
    for r in rows:
        o = dict(zip(keys, r))
        if not o["name"]:
            continue
        o["datasets"] = [d for d in o["datasets"] or [] if d != "Overture"]
        o["phones"] = [p for p in (clean_phone(x) for x in o["phones"] or []) if p]
        o["emails"] = [e for e in (clean_email(x) for x in o["emails"] or []) if e]
        webs = [w for w in (clean_url(x) for x in o["websites"] or []) if w]
        o["socials"] = list(o["socials"] or []) + [w for w in webs if SOCIAL.search(host_of(w))]
        o["websites"] = [w for w in webs if not SOCIAL.search(host_of(w))]
        o["w"] = words(o["name"])
        o["cat"] = TAXO.get(o["taxo"]) or BASIC.get(o["basic"])
        out.append(o)
    return out


def street_key(s):
    """'2 Erlenstrasse' and 'Erlenstr. 2' -> ('erlenstrasse', '2')"""
    s = re.sub(r"str\.?(?=\s|\d|$)", "strasse", ascii_fold(s or ""))
    num = re.search(r"\b(\d+)\s?([a-z])?\b", s)
    return re.sub(r"[^a-z]", "", re.sub(r"\b\d+\s?[a-z]?\b", "", s)), (num.group(1) if num else None)


STOP = set("im am zum zur zu bei beim an in auf vom von du de di da del la le il lo los les des the your my mein unser "
           "und and et e for fuer mit by new neu alte alter altes old gmbh ag".split())
FILLER = GENERIC | STOP


def similar(a, b, towns):
    """0..1: how well two names (as word lists) agree. Trade words, filler and place names never count as agreement."""
    if "".join(a) == "".join(b):
        return 1.0
    ca, cb = ([x for x in w if x not in FILLER and x not in towns] for w in (a, b))
    if not ca or not cb:
        # e.g. "Bibliothek Zug" or "Dorf Café": only the very same name will do
        return 1.0 if set(a) == set(b) and len(set(a)) > 1 else 0.0
    ja, jb = "".join(ca), "".join(cb)
    if ja == jb and len(ja) > 2:
        return 1.0
    common = {x for x in set(ca) & set(cb) if len(x) > 2}
    if common:
        lo, hi = sorted((len(set(ca)), len(set(cb))))
        return len(common) / lo if len(common) / hi >= 0.34 else 0.4
    return 0.8 if min(len(ja), len(jb)) >= 7 and (ja in jb or jb in ja) else 0.0


class Grid:
    """Places by position, so that only the neighbourhood has to be compared."""

    def __init__(self, places, step=0.01):
        self.step, self.cells = step, {}
        for o in places:
            self.cells.setdefault((int(o["lat"] / step), int(o["lon"] / step)), []).append(o)

    def near(self, lat, lon):
        y, x = int(lat / self.step), int(lon / self.step)
        return [o for dy in (-1, 0, 1) for dx in (-1, 0, 1) for o in self.cells.get((y + dy, x + dx), ())]


def match(r, grid, towns):
    """Best Overture entry for record r, or None."""
    rw, rs = words(r["name"]), street_key(r["street"])
    rphone, rhost = digits(r["phone"]), host_of(r["website"]) if r["website"] else None
    best, score = None, 0
    for o in grid.near(r["lat"], r["lon"]):
        d = metres((r["lat"], r["lon"]), (o["lat"], o["lon"]))
        phone = bool(rphone) and rphone in {digits(p) for p in o["phones"]}
        host = bool(rhost) and rhost in {host_of(w) for w in o["websites"]}
        if d > 500 and not phone:
            continue
        sim = similar(rw, o["w"], towns)
        if not sim and not phone and not host:
            continue
        kind = GROUP_OF.get(o["cat"], "retail") if o["cat"] else None
        kind = "trades" if o["cat"] in TRADES else kind
        same_kind = kind == r["group"] or o["cat"] == r["category"]
        clash = kind is not None and not same_kind
        addr = bool(rs[0] and rs[1]) and street_key(o["street"]) == rs
        s = 0
        if phone and sim >= 0.4:
            s = 5 + sim
        elif host and (sim >= 0.4 or d < 60):
            s = 4 + sim
        elif sim >= 0.99 and (addr or d < 80) and not clash:
            s = 3.5 + same_kind
        elif sim >= 0.5 and (addr or d < 60) and same_kind:
            s = 3 + sim
        elif sim >= 0.99 and same_kind and len("".join(rw)) > 5:
            s = 2.5
        if s:
            s += o["conf"] * 0.3 - d / 5000
            if s > score:
                best, score = o, s
    return best


def enrich(rows, places, towns):
    """Fill missing contact data from the matching Overture entry. Returns the entries that were used."""
    used, grid = set(), Grid(places)
    for r in rows:
        o = match(r, grid, towns)
        r["overture"] = None
        if not o:
            continue
        used.add(o["id"])
        r["overture"] = {"id": o["id"], "datasets": o["datasets"], "status": o["status"], "confidence": round(o["conf"], 2),
                         "websites": o["websites"][:2], "name": o["name"]}
        r["src"] = r.get("src", {})
        if not r["phone"] and o["phones"]:
            r["phone"], r["src"]["phone"] = o["phones"][0], "overture"
        if not r["email"] and o["emails"]:
            r["email"], r["src"]["email"] = o["emails"][0], "overture"
        for s in o["socials"]:
            k = "facebook" if "facebook" in s else "instagram" if "instagram" in s else None
            if k and not r[k]:
                r[k] = s
    return used


NOT_LOCAL = re.compile(r"(taxi|verkehrsbetriebe|holding|management|consult|capital|trading|invest|pharma|biotech|"
                       r"international|global|logisti|software|solutions|systems|industr|export|import|treuhand|"
                       r"immobilien|versicherung|finanz|engineering|group\b|holdings|ventures|crypto|token|labs?\b|apartment|"
                       r"airhome|airbnb|associa|verein|stiftung|gemeinde|nothelfer|zahnarztzentrum)", re.I)


def multi_location_hosts(con=None, limit=6):
    """Websites that serve many places in Switzerland belong to chains, not to a local business."""
    con = con or duckdb.connect()
    rows = con.execute(f"""
        select regexp_replace(lower(regexp_extract(w, '^(?:https?://)?([^/?#:]+)', 1)), '^www\\.', '') h,
               count(distinct postcode) n
        from (select unnest(websites) w, addresses[1].postcode postcode from '{FILE}'
              where addresses[1].country = 'CH')
        group by 1 having n >= {limit}""").fetchall()
    return {h: n for h, n in rows if h}


def additions(rows, places, used, lookup, canton, towns, min_conf=0.75):
    """Businesses only Overture knows (needs a clear category, contact data and more than one weak source)."""
    phones = {digits(r["phone"]) for r in rows if r["phone"]}
    hosts = {host_of(r["website"]) for r in rows if r["website"]}
    at = {}
    for r in rows:
        at.setdefault(street_key(r["street"]), []).append(words(r["name"]))
    out = []
    for o in places:
        if (o["id"] in used or o["conf"] < min_conf or not o["cat"] or o["status"] in ("permanently_closed", "temporarily_closed")
                or o["brand"] or NOT_LOCAL.search(o["name"]) or o["datasets"] == ["BrightQuery"] and o["conf"] < 0.9
                or CHAINS.search(o["name"]) or PUBLIC.search(o["name"]) or CLOSED.search(o["name"])
                or not (o["phones"] or o["websites"]) or not o["street"]):
            continue
        key = street_key(o["street"])
        if (o["phones"] and digits(o["phones"][0]) in phones or o["websites"] and host_of(o["websites"][0]) in hosts
                or any(similar(w, o["w"], towns) >= 0.5 for w in at.get(key, ()))):
            continue  # already in the list
        m = lookup.find(o["lat"], o["lon"])
        if not m or m["canton"] != canton:
            continue
        phones |= {digits(p) for p in o["phones"]}
        hosts |= {host_of(w) for w in o["websites"][:1]}
        at.setdefault(key, []).append(o["w"])
        for pat, cat in FIX_CATEGORY:
            if pat.search(o["name"] + " " + " ".join(host_of(x) for x in o["websites"][:1])):
                o["cat"] = cat
                break
        num = re.match(r"^(\d+\s?[a-z]?)\s+(\D.*)$", o["street"].strip(), re.I)
        name = o["name"].strip()
        name = name.title() if name.isupper() and len(name) > 6 else name
        out.append({
            "osm": None, "name": re.sub(r"\b(Gmbh|Ag|Sa)\b", lambda k: {"Gmbh": "GmbH", "Ag": "AG", "Sa": "SA"}[k.group(1)], name),
            "category": o["cat"], "group": "trades" if o["cat"] in TRADES else GROUP_OF.get(o["cat"], "retail"),
            "cuisine": None, "street": f"{num.group(2)} {num.group(1)}" if num else o["street"].strip(),
            "postcode": o["postcode"], "locality": o["locality"], "municipality": m["name"], "bfs": m["bfs"],
            "canton": canton, "population": m["population"], "lat": round(o["lat"], 6), "lon": round(o["lon"], 6),
            "phone": (o["phones"] or [None])[0], "email": (o["emails"] or [None])[0], "website": (o["websites"] or [None])[0],
            "facebook": next((s for s in o["socials"] if "facebook" in s), None),
            "instagram": next((s for s in o["socials"] if "instagram" in s), None), "opening_hours": None,
            "osm_updated": None, "src": {"phone": "overture", "email": "overture", "website": "overture"},
            "overture": {"id": o["id"], "datasets": o["datasets"], "status": o["status"],
                         "confidence": round(o["conf"], 2), "websites": o["websites"][:2], "name": o["name"]},
        })
    return out


HOSPITALITY = {"gastronomy", "accommodation"}


def unite(rows, towns):
    """One entry per customer: the same house listed as hotel and restaurant, shops listed twice and the like."""
    w = [words(r["name"]) for r in rows]
    key = [street_key(r["street"]) for r in rows]
    fill = lambda r: sum(bool(r[k]) for k in ("phone", "email", "website", "facebook", "opening_hours")) + bool(r["osm"])
    order = sorted(range(len(rows)), key=lambda i: -fill(rows[i]))
    kept = []
    for i in order:
        a = rows[i]
        for j in kept:
            b = rows[j]
            if abs(a["lat"] - b["lat"]) > 0.006 or abs(a["lon"] - b["lon"]) > 0.008:
                continue
            d = metres((a["lat"], a["lon"]), (b["lat"], b["lon"]))
            sim, plain = similar(w[i], w[j], towns), similar(w[i], w[j], set())
            kin = a["group"] == b["group"] or {a["group"], b["group"]} <= HOSPITALITY
            addr = bool(key[i][0] and key[i][1]) and key[i] == key[j]
            phone = bool(a["phone"]) and a["phone"] == b["phone"]
            host = bool(a["website"] and b["website"]) and host_of(a["website"]) == host_of(b["website"])
            apart = bool(key[i][1] and key[j][1]) and not addr  # two different house numbers
            same_name = "".join(w[i]) == "".join(w[j])
            if (addr and (sim >= 0.8 or kin and plain >= 0.5) or d < 30 and kin and sim >= 0.99 and not apart
                    or same_name and (d < 60 or d < 400 and a["category"] == b["category"])
                    or phone and kin and d < 200 or host and d < 150 and (kin or plain >= 0.99)):
                for k in ("phone", "email", "website", "facebook", "instagram", "opening_hours", "overture"):
                    if not b.get(k) and a.get(k):
                        b[k] = a[k]
                        if k in a.get("src", {}):
                            b.setdefault("src", {})[k] = a["src"][k]
                if a["name"] != b["name"]:
                    b.setdefault("related", []).append(a["name"])
                break
        else:
            kept.append(i)
    return [rows[i] for i in sorted(kept)]
