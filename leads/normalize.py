"""Turn raw OpenStreetMap elements into standardized business records."""
import functools
import json
import math
import pathlib
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

import phonenumbers

GROUPS = {
    "gastronomy": "restaurant cafe bar pub biergarten fast_food ice_cream nightclub events_venue",
    "beauty_wellness": "hairdresser beauty cosmetics massage tattoo piercing tanning_salon sauna perfumery nails "
                       "hairdresser_supply",
    "food_shop": "bakery butcher cheese pastry confectionery chocolate deli farm greengrocer wine alcohol beverages "
                 "tea coffee dairy seafood convenience kiosk newsagent health_food spices pasta general honey "
                 "frozen_food nutrition_supplements tobacco e-cigarette",
    "health": "doctors doctor dentist veterinary pharmacy physiotherapist alternative psychotherapist podiatrist "
              "optometrist midwife occupational_therapist speech_therapist nutrition_counselling audiologist "
              "hearing_aids medical_supply clinic herbalist chemist",
    "vehicles": "car car_repair motorcycle motorcycle_repair bicycle car_parts tyres boat scooter bicycle_rental "
                "boat_rental trailer caravan",
    "sport_leisure": "fitness_centre dance sports_centre bowling_alley escape_game miniature_golf horse_riding "
                     "indoor_play amusement_arcade trampoline_park cinema theatre arts_centre studio dancing_school",
    "accommodation": "hotel guest_house hostel motel camp_site chalet",
    "culture_education": "library museum gallery driving_school music_school language_school childcare",
    "services": "laundry dry_cleaning travel_agency travel_agent funeral_directors copyshop photo photo_studio "
                "pet_grooming animal_boarding animal_training locksmith storage_rental rental party print printing "
                "key_cutter repair",
}
GROUP_OF = {c: g for g, cs in GROUPS.items() for c in cs.split()}

# not a small local shop, or nothing we could offer a website to
SKIP_SHOP = set("supermarket mall department_store vacant no yes ticket telecommunication wholesale fuel gas "
                "charity warehouse lottery bookmaker vending_machine disused empty outpost erotic".split())
SKIP_AMENITY = {"car_wash", "public_bath", "kindergarten"}
VEHICLE = {"car", "car_repair", "motorcycle", "motorcycle_repair", "bicycle", "boat", "tyres", "car_parts"}

# chains that are often mapped without a brand tag
CHAINS = re.compile(
    r"\b(migros|migrolino|coop|denner|aldi|lidl|volg|spar|avec|k kiosk|press ?& ?books|landi|manor|globus|"
    r"mcdonald|burger king|kfc|subway|starbucks|domino'?s|dieci|vapiano|nordsee|"
    r"h&m|zara|c&a|chicor[eé]e|tally weijl|vero moda|jack ?& ?jones|only|esprit|mango|calzedonia|intimissimi|"
    r"tezenis|snipes|foot locker|dosenbach|ochsner|vögele|deichmann|bata|companys|pkz|"
    r"fust|interdiscount|media ?markt|digitec|galaxus|melectronics|swisscom|sunrise|salt store|mobilezone|"
    r"fielmann|visilab|mcoptic|kochoptik|amplifon|neuroth|audika|"
    r"amavita|sunstore|sun store|coop vitality|benu|topwell|rotpunkt|import parfumerie|marionnaud|douglas|"
    r"müller drogerie|gidor|fressnapf|qualipet|ikea|jysk|micasa|conforama|xxxlutz|pfister|livique|lipo|otto'?s|"
    r"action|tedi|depot|flying tiger|søstrene|lush|rituals|the body shop|l'occitane|yves rocher|kiko|"
    r"activ fitness|update fitness|let'?s go fitness|basefit|puregym|clever fit|kieser|"
    r"amag|emil frey|autowelt|garage plus|tesla|ibis|novotel|mercure|holiday inn|marriott|hilton|radisson|"
    r"best western|b&b hotel|motel one|sv restaurant|zfv|tibits|holy ?cow|blackout|orell füssli|ex libris|"
    r"thalia|payot|weltbild|office world|kuoni|tui|hotelplan|sprüngli|läderach|merkur|backwerk|brezelkönig|"
    r"hallenstadion|apollo optik|bosch service|joe ?& ?the juice|nonstop gym|veloplus|baby[- ]walz|kybun|"
    r"mövenpick|moevenpick|globegarden|eldora|compass group|tcs camping|bike ?world|athleticum|sportxx|transa|"
    r"bächli bergsport|butlers|nespresso|swarovski|pandora|christ uhren|bucherer|rhomberg|street one|cecil|"
    r"yendi|modissa|we fashion|tommy hilfiger|marc o'?polo|benetton|gerry weber|triumph|beldona|"
    r"pro ?optik|optic 2000|bayard|blue tomato|aldo|geox|pop swatch|swatch|decathlon|hornbach|jumbo|obi|"
    r"bauhaus|do it \+ garden|coop bau|landi|agrola|top cc|aligro|prodega|quickline|wwz|"
    # found by looking for the same name and website in many towns
    r"wild bean|calida|caroll|new yorker|takko|the swiss collector|tschümperlin|boss (menswear|shop|store)|berchtold rein|"
    r"revolution (mini-?)?laundry|petfriends|spettacolo|thomas sabo|rohrmax|au rubis|wall street english|orsay|discountfit|"
    r"metrosun|sun world sonn|steiner-beck|christen beck|beck hitz|wälchli bäckerei|franz carl weber|fleur de pains|"
    r"sushi mania|negishi|nooch|jeans shop|burgermeister|mccaf[eé]|lacoste|falconeri|max poulet|tchibo|chickeria|yamamay|"
    r"zadig ?& ?voltaire|euromaster|pneu egger|adam touring|bestdrive|first stop|premio reifen|walder schuhe|carglass|"
    r"pharmacie ?plus|pharmacieplus|toppharm|dropa|medbase|achillea|coop pronto|naville|interdiscount|melectronics|"
    r"mrs\.? ?sporty|one training|fitnesspark|activfitness|jetts|crossklinik|adent|ardentis|swiss smile|"
    r"optic ?2000|afflelou|berdoz|beltone|auris h[öo]r|jean[- ]louis david|franck provost|dessange|saint algue|gidor|"
    r"okaïdi|orchestra|petit bateau|jacadi|promod|pimkie|celio|etam|camaïeu|bongénie|fnac|maisons? du monde|"
    r"pizza hut|five guys|luigia|manora|autogrill|marché mövenpick|ditsch|five spice|coop restaurant|migros restaurant|"
    r"schubiger|möbel märki|top ?tip|diga möbel|matratzen concord|hästens|roche bobois|electroplus|euronics|"
    r"hotelplan|helvetic tours|globetrotter|knecht reisen|ltur|sixt|europcar|hertz|avis (auto|rent)|enterprise rent|"
    r"swiss casinos|pathé|blue cinema|kitag|cinérive|globus|bongenie|loeb|coop city|jelmoli)\b|^(müller|guess|boss|morgan|bonita|"
    r"jott|aeschbach|avis|avec|only|fust|salt|post|die post|la poste|la posta)$", re.I)
# public facilities, not businesses
PUBLIC = re.compile(r"(turnhalle|sporthalle|sportplatz|sportanlage|hallenbad|freibad|strandbad|schwimmbad|seebad|badi\b|"
                    r"gymnastikhalle|schulhaus|mehrzweck|tennisplatz|\b\d+(/\d+)? ?m\b|schützen|schiess|jugendzentrum|"
                    r"psychiatri|spital\b|alzheimer|hochschule|\bPH Zug|studienbibliothek|staatsarchiv|"
                    r"salles? (de (gym|sport)|omnisport|polyvalent|communale|des fêtes)|halle (de|des) (sport|fête)|piscine|patinoire|"
                    r"\bstade\b|centre (sportif|omnisport)|terrain de|collège (de|du|des)|école (primaire|secondaire|enfantine)|"
                    r"palestra (com|scol|scuol)|piscina|centro sportivo|campo sportivo|stadio|scuola (elementare|media|dell.infanzia)|"
                    r"hôpital|ospedale|clinica psichiatrica|eisbahn|eishalle|kunsteisbahn|stadion|sportanlagen|gemeindesaal|"
                    r"pfarreiheim|kirchgemeinde|feuerwehr|zivilschutz)", re.I)
# facilities that count only if they present themselves as a business (have a website) or clearly are one
SOFT = {"sports_centre", "events_venue", "arts_centre", "studio", "theatre", "camp_site"}
SPORT_BIZ = re.compile(r"(fit|yoga|tennis|boulder|kletter|squash|padel|pilates|gym\b|dance|tanz|kampf|karate|judo|"
                       r"wingtsun|boxing|boxen|crossfit|training|sportcenter|sportzentrum|bowling|golf|reit|trampolin)", re.I)

KITA = re.compile(r"\b(kita|krippe|kinderkrippe|kindertagesstätte|tagesstätte|spielgruppe|crèche|garderie|"
                  r"nido|micronido|preasilo|pre-asilo|chinderhuus|chinderhus|kinderhaus|hort|day ?care|nurser(y|ie)|"
                  r"garderie|structure d.accueil|uape|jardin d.enfants|halte-garderie|petite enfance|waldspielgruppe)", re.I)
CLOSED = re.compile(r"\b(geschlossen|closed|fermée?|chiuso|ehemals|ehem\.|zu vermieten|leer|anciennement|à louer|ex-)\b", re.I)
FREEMAIL = set("gmail.com googlemail.com bluewin.ch hotmail.com hotmail.ch gmx.ch gmx.net gmx.de outlook.com "
               "outlook.de icloud.com me.com mac.com yahoo.com yahoo.de yahoo.fr hispeed.ch sunrise.ch swissonline.ch "
               "live.com live.de msn.com web.de protonmail.com proton.me pm.me tiscali.ch vtxmail.ch netplus.ch "
               "ticino.com freesurf.ch datazug.ch quickline.ch bluemail.ch swissmail.org romandie.com "
               "vtxnet.ch mail.ch gawnet.ch besonet.ch netplus.ch citycable.ch urbanet.ch worldcom.ch econophone.ch "
               "yahoo.it hotmail.it libero.it hotmail.fr orange.fr wanadoo.fr free.fr laposte.net sfr.fr live.fr "
               "tcnet.ch shinternet.ch rega-sense.ch kabelnet.ch ggs.ch thurweb.ch leunet.ch rhone.ch omedia.ch "
               "sefanet.ch valaiscom.ch fastnet.ch infomaniak.ch active.ch span.ch evard.ch net2000.ch".split())
SOCIAL = re.compile(r"(^|\.)(facebook\.com|fb\.com|fb\.me|instagram\.com|tiktok\.com|linkedin\.com|youtube\.com|"
                    r"twitter\.com|x\.com|linktr\.ee|wa\.me|whatsapp\.com|beacons\.ai|bio\.site|linkin\.bio|lnk\.bio|taplink\.cc|"
                    r"t\.me|youtu\.be|myspace\.com|pinterest\.[a-z]+|threads\.net|soundcloud\.com|spotify\.com|snapchat\.com|"
                    r"g\.page|g\.co|goo\.gl|share\.google|google\.[a-z.]+|bit\.ly|tinyurl\.com|forms\.gle)$", re.I)


def first(t, *keys):
    for k in keys:
        v = (t.get(k) or "").strip()
        if v:
            return v
    return None


def clean_url(v):
    if not v:
        return None
    v = re.split(r"[;\s]+", v.strip())[0].strip("<>\"',")
    if not re.match(r"^https?://", v, re.I):
        v = "https://" + v.lstrip("/")
    try:
        p = urlsplit(v)
        host = p.hostname
    except ValueError:
        return None
    if not host or "." not in host or "@" in v:
        return None
    query = "&".join(q for q in p.query.split("&") if q and not re.match(r"(utm_|fbclid|gclid|mc_)", q))
    port = f":{p.port}" if p.port and p.port not in (80, 443) else ""
    return urlunsplit((p.scheme.lower(), host.lower() + port, p.path or "/", query, ""))


def host_of(url):
    h = (urlsplit(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


PUBLIC_BODY = re.compile(r"^(gemeinde|stadt|commune|ville|comune|citta|gde|mairie|einwohnergemeinde)-?((de|di|du|da|la|von)-)?")
CANTON_CODES = "zh be lu ur sz ow nw gl zg fr so bs bl sh ar ai sg gr ag tg ti vd vs ne ge ju".split()
# words of town, canton and tourist office websites
TOWN_WORDS = re.compile(r"gemeinderat|gemeindeverwaltung|gemeindeversammlung|gemeindekanzlei|gemeindepräsident|einwohnerdienste|"
                        r"einwohnerkontrolle|einwohnergemeinde|ortsbürger|bürgergemeinde|stadtrat|stadtverwaltung|stadtkanzlei|online-?schalter|"
                        r"steueramt|bauamt|kanton|abfall|volksabstimmung|regierungsrat|politik|behörden|verwaltung|tourismus|gästekarte|skigebiet|"
                        r"ferienwohnungen|administration communale|conseil (?:communal|municipal|général)|municipalité|contrôle des habitants|"
                        r"déchet|guichet|autorités|votations|office du tourisme|tourisme|hébergement|"
                        r"municipio|cancelleria|consiglio comunale|ufficio tecnico|sportello|rifiuti|votazioni|turismo|vschinauncha|vischnanca|chanzlia", re.I)


@functools.lru_cache(None)
def towns():
    """Domain names of municipalities (biel, bienne, biel-bienne, wil, wil-sg ...)."""
    f = pathlib.Path(__file__).parent / "data" / "municipalities.json"
    out = set(CANTON_CODES)
    for m in json.loads(f.read_text()):
        for n in {m["name"], *m["name"].split("/")}:
            n = ascii_fold(re.sub(r"\s*\(.*?\)", "", n))
            for x in (n, re.sub(r"\s\w{2}$", "", n)):
                for y in (re.sub(r"[^a-z]", "", x), re.sub(r"[^a-z]+", "-", x).strip("-")):
                    out |= {y, f"{y}-{m['canton'].lower()}", y + m["canton"].lower()}
    return frozenset(x for x in out if len(x) > 1)


def official_host(host):
    """Could this be the website of a municipality or canton? E.g. gemeinde-buochs.ch, bibliothek.zug.ch, wil-sg.ch"""
    return host.endswith(".ch") and PUBLIC_BODY.sub("", host[:-3].split(".")[-1]) in towns()


def town_page(url, text):
    """Is this page part of the website of a town, canton or tourist office? Families and firms carry names of towns too, so the
    text has to fit; a separate address below it (bibliothek.zug.ch) counts as the website of the library."""
    host, path = host_of(url), urlsplit(url).path.strip("/")
    if not official_host(host) or host.count(".") > 1 and host.split(".")[0] not in ("stadt", "gemeinde", "ville", "commune"):
        return False
    return bool(PUBLIC_BODY.match(host)) or len(path) > 5 or len(text) < 200 or len({w.lower() for w in TOWN_WORDS.findall(text)}) >= 2


def clean_phone(v):
    for part in re.split(r"[;/,]| oder | or ", v or ""):
        try:
            n = phonenumbers.parse(part, "CH")
        except phonenumbers.NumberParseException:
            continue
        if phonenumbers.is_valid_number(n):
            return phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    return None


EMAIL = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")


def clean_email(v):
    v = re.split(r"[;,\s]+", (v or "").strip().removeprefix("mailto:"))[0].lower().strip(".")
    return v if EMAIL.match(v) else None


def ascii_fold(s):
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b).replace(a.upper(), b)
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def category(t):
    """Return (category, why it is skipped)."""
    shop, am = t.get("shop"), t.get("amenity")
    if am and am not in SKIP_AMENITY and am in GROUP_OF:
        return am, None
    if am == "kindergarten":
        return ("childcare", None) if KITA.search(t["name"]) else (None, "public kindergarten")
    if shop:
        s = shop.split(";")[0].strip()
        return (None, f"shop={s}") if s in SKIP_SHOP else (s, None)
    for k in ("craft", "healthcare", "leisure", "tourism", "office"):
        if t.get(k):
            return t[k].split(";")[0].strip(), None
    return None, f"amenity={am}"


def group(cat, t):
    if t.get("craft") and not t.get("shop") and not t.get("amenity"):
        return "trades"
    return GROUP_OF.get(cat, "retail")


def is_chain(t, cat):
    if cat not in VEHICLE and any(k in t for k in ("brand", "brand:wikidata")):
        return True
    return bool(CHAINS.search(t["name"]) or CHAINS.search(t.get("operator", "")))


def metres(a, b):
    k = math.cos(math.radians(a[0]))
    return 111_320 * math.hypot(a[0] - b[0], (a[1] - b[1]) * k)


def records(elements, canton, lookup, stats):
    out = []
    for e in elements:
        t = e["tags"]
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        cat, why = category(t)
        if lat is None:
            why = "no position"
        elif not why and is_chain(t, cat):
            why = "chain"
        elif not why and (CLOSED.search(t["name"]) or t.get("opening_hours", "").lower() in ("off", "closed")
                          or t.get("access") in ("private", "no")):
            why = "closed or private"
        elif not why and (PUBLIC.search(t["name"]) or cat in SOFT and not first(t, "website", "contact:website", "url")
                          and not SPORT_BIZ.search(t["name"])):
            why = "public facility"
        if why:
            stats[why if why in ("chain", "closed or private", "no position", "public facility") else "category out of scope"] += 1
            continue
        m = lookup.find(lat, lon)
        if not m or m["canton"] != canton:
            stats["outside canton"] += 1
            continue
        web = clean_url(first(t, "website", "contact:website", "url"))
        fb, ig = first(t, "contact:facebook", "facebook"), first(t, "contact:instagram", "instagram")
        if web and SOCIAL.search(host_of(web)):
            if "instagram" in web:
                ig = ig or web
            else:
                fb = fb or web
            web = None
        street = " ".join(x for x in (t.get("addr:street") or t.get("addr:place"), t.get("addr:housenumber")) if x)
        pc = t.get("addr:postcode", "")
        out.append({
            "osm": f"{e['type']}/{e['id']}", "name": re.sub(r"\s+", " ", t["name"]).strip(),
            "category": cat, "group": group(cat, t), "cuisine": t.get("cuisine"),
            "street": street or None, "postcode": pc if re.fullmatch(r"[1-9]\d{3}", pc) else None,
            "locality": t.get("addr:city"), "municipality": m["name"], "bfs": m["bfs"], "canton": canton,
            "population": m["population"], "lat": round(lat, 6), "lon": round(lon, 6),
            "phone": clean_phone(first(t, "phone", "contact:phone", "contact:mobile", "mobile", "phone:mobile")),
            "email": clean_email(first(t, "email", "contact:email")),
            "website": web, "facebook": fb, "instagram": ig, "opening_hours": t.get("opening_hours"),
            "osm_updated": e.get("timestamp", "")[:10] or None,
        })
    return dedupe(out, stats)


def tokens(name):
    return {w for w in re.split(r"[^a-z0-9]+", ascii_fold(name)) if len(w) > 1}


def same_business(a, b):
    d = metres((a["lat"], a["lon"]), (b["lat"], b["lon"]))
    if d > 60 or not (tokens(a["name"]) <= tokens(b["name"]) or tokens(b["name"]) <= tokens(a["name"])):
        return False
    return bool(a["phone"] and a["phone"] == b["phone"] or a["website"] and a["website"] == b["website"])


def dedupe(rows, stats):
    """The same business is sometimes mapped twice (point and building)."""
    keep, seen, cells = [], {}, {}
    for r in sorted(rows, key=lambda r: -sum(v is not None for v in r.values())):
        key = re.sub(r"[^a-z0-9]", "", ascii_fold(r["name"]))
        twin = next((k for k in seen.get(key, []) if metres((r["lat"], r["lon"]), (k["lat"], k["lon"])) < 120), None)
        if twin:
            for f, v in r.items():
                if twin.get(f) is None:
                    twin[f] = v
            stats["duplicate"] += 1
            continue
        y, x = int(r["lat"] / 0.001), int(r["lon"] / 0.0014)
        if any(same_business(r, k) for dy in (-1, 0, 1) for dx in (-1, 0, 1) for k in cells.get((y + dy, x + dx), ())):
            stats["duplicate"] += 1
            continue
        seen.setdefault(key, []).append(r)
        cells.setdefault((y, x), []).append(r)
        keep.append(r)
    return keep
