"""Official Swiss company register (Zefix, Federal Office of Justice) as open linked data.

Only companies that are registered today are in there, so a hit proves that the business still exists. A miss proves
nothing: sole traders only have to register above CHF 100'000 turnover a year.
"""
import concurrent.futures as cf
import gzip
import json
import pathlib
import re
import sys

import requests

from geo import Lookup
from merge import FILLER, street_key
from find_site import words

URL = "https://lindas.admin.ch/query"
HEAD = {"Accept": "application/sparql-results+json", "User-Agent": "Mozilla/5.0 (compatible; LocalSiteCheck/1.0)"}
RAW = pathlib.Path(__file__).parent / "data" / "raw"
QUERY = """PREFIX s: <http://schema.org/>
SELECT ?c ?name ?street ?zip ?place ?purpose WHERE {{ GRAPH <https://lindas.admin.ch/foj/zefix> {{
  ?c a <https://schema.ld.admin.ch/ZefixOrganisation> ; s:legalName ?name ;
     <https://schema.ld.admin.ch/municipality> <https://ld.admin.ch/municipality/{0}> .
  OPTIONAL {{ ?c s:address ?a . OPTIONAL {{ ?a s:streetAddress ?street }} OPTIONAL {{ ?a s:postalCode ?zip }}
             OPTIONAL {{ ?a s:addressLocality ?place }} }}
  OPTIONAL {{ ?c s:description ?purpose }}
}} }}"""


def municipality(bfs):
    r = requests.post(URL, data={"query": QUERY.format(bfs)}, headers=HEAD, timeout=55)
    r.raise_for_status()
    out = {}
    for b in r.json()["results"]["bindings"]:
        v = {k: x["value"] for k, x in b.items()}
        out.setdefault(v["c"], {"id": v["c"].rsplit("/", 1)[1], "name": v["name"], "street": v.get("street"),
                                "postcode": v.get("zip"), "place": v.get("place"), "purpose": (v.get("purpose") or "")[:300]})
    return list(out.values())


def load(canton):
    f = RAW / f"register_{canton}.json.gz"
    if not f.exists():
        ids = sorted({m["bfs"] for m in Lookup().m if m["canton"] == canton})
        with cf.ThreadPoolExecutor(4) as ex:
            rows = [x for part in ex.map(municipality, ids) for x in part]
        f.write_bytes(gzip.compress(json.dumps(rows, ensure_ascii=False).encode()))
    return json.loads(gzip.decompress(f.read_bytes()))


GROUP = {
    "gastronomy": r"restaurant|gastro|gastwirt|gaststätt|wirtschaftsbetrieb|caf[ée]|\bbars?\b|imbiss|take[- ]?away|pizz|kebab|bistro|speise|glac[ée]",
    "accommodation": r"hotel|beherberg|pension|gastro|ferienwohnung|zimmer",
    "beauty_wellness": r"coiffeu|coiffure|friseu|haar|barber|kosmeti|beauty|nagel|nail|massage|wellness|tattoo|körperpflege",
    "food_shop": r"lebensmittel|bäcker|metzger|fleisch|konditor|confiser|käse|milch|wein|getränk|landwirtschaft|delikatess|kiosk|spezialität",
    "health": r"praxis|arzt|ärzt|medizin|zahn|physio|therap|apothek|drogerie|optik|hörger|podolog",
    "vehicles": r"fahrzeug|auto|garage|carrosserie|karosserie|motorr|velo|fahrr|zweir|pneu|reifen",
    "sport_leisure": r"sport|fitness|yoga|pilates|tanz|training|reit|pferd|golf|bowling",
    "culture_education": r"kinderbetreu|kindertages|kita|krippe|schul|unterricht|musik|theater|kino|film|museum|galerie|fahrlehr",
    "services": r"reise|bestattung|reinigung|wäscherei|druck|foto",
}
CATEGORY = {
    "dentist": r"zahn|dental", "veterinary": r"tierarzt|tierärzt|veterin|tiermedi|kleintier", "pharmacy": r"apothek",
    "florist": r"blume|florist|gärtner", "optician": r"optik|brille", "jewelry": r"schmuck|uhren|bijou|goldschmied",
    "clothes": r"mode|bekleid|kleid|textil|fashion", "shoes": r"schuh", "books": r"buch|bücher", "bicycle": r"velo|fahrr|zweir",
    "furniture": r"möbel|einrichtung", "interior_decoration": r"einrichtung|möbel|dekorat|vorhang|vorhäng", "toys": r"spielwaren|spielzeug",
    "electronics": r"elektro|elektron", "computer": r"informatik|computer|hardware", "sports": r"sport", "pet": r"tier",
    "mobile_phone": r"mobil|telekom|handy|telefon", "art": r"kunst|galerie", "gallery": r"kunst|galerie",
    "tailor": r"schneider|änderung|näh", "dry_cleaning": r"reinigung|wäsch", "laundry": r"reinigung|wäsch",
    "carpenter": r"schrein|zimmer|holz|innenausbau", "painter": r"maler|gips", "plumber": r"sanitär|heizung|spengler",
    "electrician": r"elektr", "gardener": r"garten|gärtner|landschaft", "cleaning": r"reinigung|facility", "roofer": r"dach|spengler",
    "hvac": r"heizung|lüftung|klima|kälte", "metal_construction": r"metall|schlosser|stahl", "floorer": r"boden|parkett|teppich",
    "travel_agency": r"reise", "stationery": r"papeterie|papier|büro", "beverages": r"getränk", "farm": r"landwirtschaft|hof",
}
LEGAL = re.compile(r"\b(AG|GmbH|S\.?A\.?|S[àa]rl|KLG|KlG|Genossenschaft)\b")


WEAK = set("travel hairstyle hairstyling hairdesign tours swiss team service services center centre group company concept lounge "
           "corner point world house home style express first best gmbh immobilien holding zahnaerzte aerzte medical fashion "
           "kitchen garden gourmet burger sushi curry palace royal asia orient oriental italia".split())


def attach(rows, canton, towns):
    """Find each business in the register: by name, or the operating company of the same trade at the same address."""
    comp, at, by_word = load(canton), {}, {}
    skip = FILLER | towns
    core = lambda name: [x for x in words(name) if x not in skip and len(x) > 2]
    for c in comp:
        lines = (c["street"] or "").split("\n")
        c["w"], c["care_of"] = set(words(c["name"])), "c/o" in (c["street"] or "").lower()
        k = street_key(lines[-1])
        if k and k[0] and k[1]:
            at.setdefault((c["postcode"], k), []).append(c)
        for x in c["w"]:
            by_word.setdefault(x, []).append(c)
    codes = {}
    for r in rows:
        codes.setdefault(r["municipality"], set()).add(r["postcode"])
    for r in rows:
        w = core(r["name"])
        rx = re.compile(CATEGORY.get(r["category"]) or GROUP.get(r["group"]) or "$^", re.I)
        fits = lambda c: bool(rx.search(c["purpose"] or "") or rx.search(c["name"]))
        k = street_key(r["street"])
        door = at.get((r["postcode"], k), []) if k and k[0] and k[1] else []
        joined = "".join(w)
        solid = [x for x in w if x not in WEAK and not rx.search(x)]
        ended = lambda c: "in liquidation" in c["name"].lower()
        same = [c for c in door if w and (set(w) & c["w"] or len(joined) > 4 and joined in "".join(words(c["name"])))]
        same = [c for c in same if fits(c) or solid and set(solid) <= c["w"] and not ended(c)]
        same.sort(key=lambda c: (ended(c), not fits(c), len(c["w"])))
        hit = (same[0], "name_and_address") if same else None
        if not hit and solid:
            pool = min((by_word.get(x, []) for x in w), key=len)
            near = [c for c in pool if c["postcode"] in codes[r["municipality"]] and set(w) <= c["w"]]
            near.sort(key=lambda c: (ended(c), not fits(c), len(c["w"])))
            hit = next(((c, "name") for c in near if fits(c) or len(solid) > 1), None)
        if not hit and r["group"] not in ("sport_leisure", "culture_education"):
            here = sorted((c for c in door if fits(c) and not c["care_of"]), key=ended)
            hit = (here[0], "address_and_trade") if here else None
        r["register"] = {"name": hit[0]["name"], "id": hit[0]["id"], "match": hit[1],
                          "liquidation": "in liquidation" in hit[0]["name"].lower()} if hit else None
        # an AG or GmbH must be registered somewhere; if only another company is found here, it has moved or gone
        r["register_missing"] = bool(LEGAL.search(r["name"])) and not (hit and hit[1].startswith("name"))
    return rows


if __name__ == "__main__":
    rows = load(sys.argv[1])
    print(len(rows), "companies, with address:", sum(bool(x["street"]) for x in rows), rows[:2])
