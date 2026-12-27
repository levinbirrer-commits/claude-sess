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


# words in the official purpose (German, French, Italian, some Romansh companies write German)
GROUP = {
    "gastronomy": r"restaurant|gastro|gastwirt|gaststätt|wirtschaftsbetrieb|caf[ée]|\bbars?\b|imbiss|take[- ]?away|pizz|kebab|"
                  r"bistro|speise|glac[ée]|auberge|brasserie|tea[- ]?room|buvette|cafetier|restaura|pinte|ristor|osteria|"
                  r"trattoria|esercizi[o]? pubblic|esercent|gelat|grotto",
    "accommodation": r"hotel|hôtel|beherberg|pension|gastro|ferienwohnung|zimmer|auberge|chambres|alberg|garni|ostello|campeggio|camping",
    "beauty_wellness": r"coiffeu|coiffure|friseu|haar|barber|kosmeti|beauty|nagel|nail|massage|wellness|tattoo|körperpflege|"
                       r"beauté|esthéti|onglerie|tatou|parrucch|estetic|massagg|barbier",
    "food_shop": r"lebensmittel|bäcker|metzger|fleisch|konditor|confiser|käse|milch|wein|getränk|landwirtschaft|delikatess|kiosk|"
                 r"spezialität|boulanger|boucher|pâtisser|fromag|laiter|épicerie|alimenta|\bvins?\b|boissons|denrées|agricole|"
                 r"panetteria|panifici|macelleri|pasticc|formagg|casear|\bvin[oi]\b|bevande|alimentar|agricol",
    "health": r"praxis|arzt|ärzt|medizin|zahn|physio|therap|apothek|drogerie|optik|hörger|podolog|médic|médec|dentair|dentist|"
              r"pharmac|opti[cq]|thérap|vétérin|medic|farmac|ottic|fisioter|terap|veterinar|osteop|ostéop",
    "vehicles": r"fahrzeug|auto|garage|carrosserie|karosserie|motorr|velo|fahrr|zweir|pneu|reifen|véhicul|cycles|motos|voiture|"
                r"veicol|carrozz|biciclett|motocicl",
    "sport_leisure": r"sport|fitness|yoga|pilates|tanz|training|reit|pferd|golf|bowling|danse|équit|gymnas|danza|equit|palestra|loisir",
    "culture_education": r"kinderbetreu|kindertages|kita|krippe|schul|unterricht|musik|theater|kino|film|museum|galerie|fahrlehr|"
                         r"crèche|garderie|école|enseign|cours|musée|théâtre|cinéma|conduite|scuola|insegn|asilo|museo|galleria|teatro",
    "services": r"reise|bestattung|reinigung|wäscherei|druck|foto|voyage|funèbre|nettoy|blanchiss|pressing|imprim|photo|viagg|"
                r"funebr|pulizi|lavander|stampa",
}
CATEGORY = {
    "dentist": r"zahn|dental|dentair|dentist", "veterinary": r"tierarzt|tierärzt|veterin|tiermedi|kleintier|vétérin",
    "pharmacy": r"apothek|pharmac|farmac", "florist": r"blume|florist|gärtner|fleur|fior", "optician": r"optik|brille|opti[cq]|lunett|ottic|occhial",
    "jewelry": r"schmuck|uhren|bijou|goldschmied|joaill|horlog|gioiell|orolog|orafo",
    "clothes": r"mode|bekleid|kleid|textil|fashion|vêtement|habill|abbigliam|vestit|\bmoda\b", "shoes": r"schuh|chaussur|calzatur|scarp",
    "books": r"buch|bücher|livre|librair|libri", "bicycle": r"velo|fahrr|zweir|cycles|biciclett|vélo",
    "furniture": r"möbel|einrichtung|meuble|ameublem|mobil|arred", "interior_decoration": r"einrichtung|möbel|dekorat|vorhang|vorhäng|décorat|rideau|arred|tend",
    "toys": r"spielwaren|spielzeug|jouet|giocattol", "electronics": r"elektro|elektron|électr|elettr",
    "computer": r"informatik|computer|hardware|informati[qc]|ordinateur", "sports": r"sport", "pet": r"tier|animal",
    "mobile_phone": r"mobil|telekom|handy|telefon|téléph|télécom", "art": r"kunst|galerie|\barts?\b|galler|\barte\b", "gallery": r"kunst|galerie|\barts?\b|galler|\barte\b",
    "tailor": r"schneider|änderung|näh|coutur|retouch|sartor|cucit", "dry_cleaning": r"reinigung|wäsch|pressing|nettoy|lavander|pulit",
    "laundry": r"reinigung|wäsch|blanchiss|pressing|nettoy|lavander", "carpenter": r"schrein|zimmer|holz|innenausbau|menuis|ébénist|charpent|\bbois\b|falegnam|legno|carpent",
    "painter": r"maler|gips|peintur|plâtr|pittur|imbianc|gessator|verniciat", "plumber": r"sanitär|heizung|spengler|sanitair|chauffag|ferblant|sanitar|riscald|idraulic|lattonier",
    "electrician": r"elektr|électr|elettr", "gardener": r"garten|gärtner|landschaft|jardin|paysag|giardin|verde", "cleaning": r"reinigung|facility|nettoy|concierg|puliz",
    "roofer": r"dach|spengler|toitur|couvertur|ferblant|tett|lattonier|copert", "hvac": r"heizung|lüftung|klima|kälte|chauffag|ventil|climati|riscald|ventila|ramon|spazzacamin|kaminfeg",
    "metal_construction": r"metall|schlosser|stahl|métal|serrur|metal|fabbro", "floorer": r"boden|parkett|teppich|\bsols?\b|parquet|moquette|paviment",
    "tiler": r"platten|keram|carrel|piastrell|rivestiment", "travel_agency": r"reise|voyag|viagg", "stationery": r"papeterie|papier|büro|cartoler",
    "beverages": r"getränk|boisson|bevand", "farm": r"landwirtschaft|hof|agricol|ferme|agritur", "winery": r"wein|reb|\bvin|vitic|vign",
    "photographer": r"foto|photo|bild", "driving_school": r"fahrschul|fahrlehr|auto[- ]?école|conduite|scuola guida|guida",
}
LEGAL = re.compile(r"\b(AG|GmbH|S\.?A\.?|S[àa]rl|S[àa]gl|KLG|KlG|SNC|Genossenschaft)\b")
ENDED = re.compile(r"\b(in liquidation|en liquidation|in liquidazione)\b", re.I)


WEAK = set("travel hairstyle hairstyling hairdesign tours swiss team service services center centre group company concept lounge "
           "corner point world house home style express first best gmbh immobilien holding zahnaerzte aerzte medical fashion "
           "kitchen garden gourmet burger sushi curry palace royal asia orient oriental italia".split())


def same_firm(w, c, rx, towns):
    """Is company c surely this business (not just a similar name)? Trade, town and filler words do not count."""
    core = lambda words_: {x for x in words_ if x not in FILLER and x not in towns and x not in WEAK and not rx.search(x) and
                           x not in ("en", "in", "liquidation", "liquidazione", "holding") and len(x) > 1}
    a, b = core(w), core(c["w"])
    return bool(a) and (a == b or "".join(sorted(a)) == "".join(sorted(b)) or b <= a)


def attach(rows, canton, common):
    """Find each business in the register: by name, or the operating company of the same trade at the same address."""
    comp, at, by_word = load(canton), {}, {}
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
        towns = common.at(r["lat"], r["lon"])
        w = [x for x in words(r["name"]) if x not in FILLER and x not in towns and len(x) > 2]
        rx = re.compile(CATEGORY.get(r["category"]) or GROUP.get(r["group"]) or "$^", re.I)
        fits = lambda c: bool(rx.search(c["purpose"] or "") or rx.search(c["name"]))
        k = street_key(r["street"])
        door = at.get((r["postcode"], k), []) if k and k[0] and k[1] else []
        joined = "".join(w)
        solid = [x for x in w if x not in WEAK and not rx.search(x)]
        ended = lambda c: bool(ENDED.search(c["name"]))
        sign = lambda c: bool(w) and set(w) <= set(words(c["purpose"] or ""))
        same = [c for c in door if w and (set(w) & c["w"] or len(joined) > 4 and joined in "".join(words(c["name"])) or sign(c))]
        same = [c for c in same if fits(c) or solid and set(solid) <= c["w"] and not ended(c)]
        same.sort(key=lambda c: (ended(c), not fits(c), len(c["w"])))
        hit = (same[0], "name_and_address") if same else None
        if not hit and solid:
            pool = min((by_word.get(x, []) for x in w), key=len)
            near = [c for c in pool if c["postcode"] in codes[r["municipality"]] and set(w) <= c["w"]]
            near.sort(key=lambda c: (ended(c), not fits(c), len(c["w"])))
            hit = next(((c, "name") for c in near if len(solid) > 1 or fits(c) and c["postcode"] == r["postcode"]), None)
        over = hit[0] if hit and ended(hit[0]) else None
        if (not hit or ended(hit[0])) and r["group"] not in ("sport_leisure", "culture_education"):
            here = sorted((c for c in door if fits(c) and not c["care_of"]), key=ended)
            if here and not (hit and ended(here[0])):  # the next operator at the same door beats one in liquidation
                hit = (here[0], "address_and_trade")
        r["register"] = {"name": hit[0]["name"], "id": hit[0]["id"], "match": hit[1], "liquidation": ended(hit[0]),
                         "same_firm": same_firm(words(r["name"]), hit[0], rx, towns)} if hit else None
        if over and hit[0] is not over and same_firm(words(r["name"]), over, rx, towns):
            r["register"]["ended"] = over["name"]  # new operator or a neighbour? somebody has to look
        # an AG or GmbH must be registered somewhere; if only another company is found here, it has moved or gone
        r["register_missing"] = bool(LEGAL.search(r["name"])) and not (hit and hit[1].startswith("name"))
    return rows


if __name__ == "__main__":
    rows = load(sys.argv[1])
    print(len(rows), "companies, with address:", sum(bool(x["street"]) for x in rows), rows[:2])
