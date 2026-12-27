"""Branches that no source marks as such: no website of its own, but a business nearby with the same name and trade has one."""
import collections
import json

from analyze import DIRECTORY
from build import DATA, WORKING, choose, listed
from hosts import PORTAL
from merge import FILLER, metres, words
from names import GENERIC
from normalize import SOCIAL, ascii_fold, host_of

FOOD = {"gastronomy", "accommodation", "food_shop"}

# Whole names (without town and legal form) that stand in many towns: chains, brands and flying shops, found by counting.
CHAINS = {
    "shop": """anouk|alja|bosshard farben|express yourself|carnaby|clochard|metro boutique|perosa|spielkiste|nile|felix buehler|modeva|
        switcher|zueri oberlaender straeusse|bally|blue lemon|christ montres bijoux|desigual|revendo|belcolor flooring|bershka|
        buecher brocky|canon schweiz|canon suisse|chopard|dq solutions|dq solutions filiale|fontis|guebelin|hublot|kilchenmann|loro piana|
        rent a box|spilag|sport fabrik|heytens|italian suits|lehner versand|maison lorenz bach|max moi|maxi bazar|maxi zoo|mode keller|
        mode weber|oska|rolex|rrrevolve|schwaninger|tara style|tigota|tissot|ufa|wingo|world of jeans|zweiblatt concept store|
        twentyfour sport|cartier|devred 1902|fizzen|glutform|bookbinders design|intersport|stoeckli|
        prima|kkiosk|topshop|top shop|lolipop|lollipop|crai|nicolas|edelweiss market|martel|rio|aess bar|aperto|laveba|laveba shop|
        fleisch discount|kiss ground|pam|smokee|hanftheke|lindt|powerfood|proxi|chez mamie|
        renault|bmw|honda|mercedes benz|hyundai|mazda|citroen|peugeot|seat|volkswagen|vw|volvo|opel|toyota|ford|fiat|skoda|audi|kia|
        nissan|suzuki|subaru|jeep|porsche|smart|dacia|alfa romeo|lexus|jaguar|land rover|mitsubishi|cupra|ferrari|maserati|
        lamborghini|bentley|rent a bike|pneuhaus frank|thoemus factory store|ciclissimo|nextbike|desa autoglass|
        newcopystore|new copy store|texpress|texpress textilpflege|texsana|terlinden|copytrend|cwt|pompes funebres generales|
        parfum christian dior|parfums christian dior|maximilien coiffure|fuchs hairteam|moving hair|chanel|clinik|drycut|
        rossmann|bestsmile|rueckenschmerz zentrum|cliniodent zahnarzt|hoerzentrum schweiz|lungenliga zentralschweiz|
        rodiag diagnostic centers roentgeninstitut|mister minit|ekz eltop|heizungsmacher|sanitaernotfalldienst|
        schaefer stammbach partner|subag tech|swisspro""",
    "food": """big burger|happy bowl|black tap|stars stripes|golden india|manu gelato|inglewood|yushu|oakberry|royal donuts|giga tacos|
        go4tacos|supreme tacos|pret a manger|us mex|anstatthotel|b smart motel|b smart hotel|burek king|pizzaway"""}
CHAINS = {kind: {" ".join(x.split()) for x in names.split("|")} for kind, names in CHAINS.items()}
TRADE_CHAINS = {("dry_cleaning", "baechler"), ("shoes", "bingo"), ("hairdresser", "kevin")}  # first word of a chain, only in this trade


def bare(r):
    """Words of the name without town and legal form."""
    town = {ascii_fold(x) for x in (r["locality"], r["municipality"]) if x}
    return [x for x in words(r["name"]) if x not in town]


def is_chain(r):
    name = bare(r)
    if (r["category"], name[0] if name else "") in TRADE_CHAINS and name[1:2] != ["s"]:
        return name[0] != "kevin" or name[1:2] == ["kayne"]
    return " ".join(name) in CHAINS["food" if r["group"] in ("gastronomy", "accommodation") else "shop"]


def key(r):
    """What tells this firm from others: name without trade words, plus the kind of business."""
    core = sorted({x for x in bare(r) if x not in GENERIC and x not in FILLER and len(x) > 2})
    return " ".join(core) + "|" + ("food" if r["group"] in FOOD else r["group"]) if core else None


def common():
    """Names that unrelated businesses share (inns above all): five towns or more, or two different websites."""
    f, stages = DATA / "common_names.json", sorted(DATA.glob("stage_*.json"))
    if fresh(f):
        return set(json.loads(f.read_text()))
    towns, hosts = collections.defaultdict(set), collections.defaultdict(set)
    for s in stages:
        for r in json.loads(s.read_text()):
            if k := key(r):
                towns[k].add(r["bfs"])
                hosts[k] |= {h for h in map(host_of, listed(r)[:1]) if not SOCIAL.search(h) and not DIRECTORY.search(h)}
    out = sorted(k for k in towns if len(towns[k]) > 4 or len(hosts[k]) > 1)
    f.write_text(json.dumps(out))
    return set(out)


BRANCHES = set("baeckerei-kuebler.ch baeckerei-steiner.ch boulangerie-michellod.ch cafe-milo.ch mueller-schuh.ch my-sun.ch "
               "clarofairtrade.ch kita-chinderwelt.ch newpoint.ch".split())  # one firm or group, several towns


def unproven(r, k):
    """The domain noted under k (possible, exact or broken), if any."""
    return host_of(r[k] if isinstance(r[k], str) else r[k][0]) if r.get(k) else None


def ambiguous():
    """Domains without proof that fit businesses in three towns or more: "restaurant-hirschen.ch" is right for one inn at most."""
    f, towns = DATA / "ambiguous_domains.json", collections.defaultdict(set)
    if fresh(f):
        return set(json.loads(f.read_text()))
    for s in sorted(DATA.glob("stage_*.json")):
        for r in json.loads(s.read_text()):
            for k in ("possible", "exact", "broken"):
                if unproven(r, k) and not r.get("guessed"):
                    towns[unproven(r, k)].add(r["bfs"])
    out = sorted(h for h, t in towns.items() if len(t) > 2 and h not in BRANCHES)
    f.write_text(json.dumps(out))
    return set(out)


def fresh(f):
    return f.exists() and f.stat().st_mtime > max(s.stat().st_mtime for s in DATA.glob("stage_*.json"))


def core(r):
    """What is left of the name without trade words, filler and town, in the order of the name."""
    return [x for x in bare(r) if x not in GENERIC and x not in FILLER]


def brands():
    """Firms with one website for three towns or more: {"kind of business|name": [website, categories, positions]}.

    Most businesses of this name must share that website, otherwise it is just a common name.
    """
    f = DATA / "brands.json"
    if fresh(f):
        return json.loads(f.read_text())
    towns, trade, at = (collections.defaultdict(set) for _ in range(3))
    entries = collections.defaultdict(collections.Counter)
    for s in sorted(DATA.glob("stage_*.json")):
        for r in json.loads(s.read_text()):
            h = next((h for h in map(host_of, listed(r)) if not SOCIAL.search(h) and not DIRECTORY.search(h) and not PORTAL.search(h)), None)
            if h and len(name := "".join(core(r))) > 3:
                k = ("food" if r["group"] in FOOD else r["group"]) + "|" + name
                towns[k, h].add(r["bfs"])
                entries[k][h] += 1
                trade[k, h].add(r["category"])
                at[k, h].add((r["lat"], r["lon"]))
    out = {}
    for k, hosts in entries.items():
        h, n = hosts.most_common(1)[0]
        if len(towns[k, h]) > 2 and n >= 0.6 * sum(hosts.values()):
            out[k] = [h, sorted(trade[k, h]), sorted(at[k, h])]
    f.write_text(json.dumps(out, ensure_ascii=False))
    return out


def brand_of(r, known, near=25000):
    """The firm with several shops that this business is named like: (website, sure).

    Same name and trade, or a long name with something behind it. Sure only if the name is long or one of the shops is near.
    """
    w, kind = core(r), "food" if r["group"] in FOOD else r["group"]
    for n in range(len(w), 0, -1):
        name = "".join(w[:n])
        host, trade, at = known.get(f"{kind}|{name}", (None, (), ()))
        if host and (r["category"] in trade if n == len(w) else len(name) > 7):
            return host, len(name) > 7 or any(metres((r["lat"], r["lon"]), p) < near for p in at)
    return None, False


def find(rows, v, far=20000, near=10000):
    """Note at every business without a website which one nearby it may belong to; sure = most likely a branch."""
    shared, by = common(), collections.defaultdict(list)
    for r in rows:
        if (k := key(r)) and k not in shared:
            by[k].append(r)
    for group in by.values():
        has = [(r, u) for r in group if (u := choose(r, v)) and v[u]["status"] in WORKING]
        for r in group if len({host_of(u) for _, u in has}) == 1 else ():
            if any(r is o for o, _ in has):
                continue
            d, i = min((metres((r["lat"], r["lon"]), (o["lat"], o["lon"])), i) for i, (o, _) in enumerate(has))
            other, u = has[i]
            if d < far:
                a, b = set(bare(r)), set(bare(other))
                alike = "".join(bare(r)) == "".join(bare(other)) or r["category"] == other["category"] and (a <= b or b <= a)
                r["namesake"] = {"name": other["name"], "city": other["locality"], "url": u, "sure": alike and d < near}
    known = brands()
    for r in rows:
        if not listed(r) and not (r.get("namesake") or {}).get("sure"):
            h, sure = brand_of(r, known)
            if h and (sure or not r.get("namesake")):
                r["namesake"] = {"name": h, "city": None, "url": f"https://{h}/", "sure": sure}
