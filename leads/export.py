"""Turn the collected facts into a ranked, standardized lead list (JSON).

Field names are English, texts for people are German. null always means "not known / not checked", never "no".
"""
import collections
import concurrent.futures as cf
import datetime as dt
import json
import re

import design as design_model
import fetch_sites
import namesakes
from build import DATA, WORKING, choose, listed, review, stage, verdicts
from find_site import GENERIC, digits, words
from hosts import FREEMAIL
from merge import HOSPITALITY
from normalize import ascii_fold, host_of
from resolver import mail_works

TODAY = dt.date.today()

LABEL = {
    "restaurant": "Restaurant", "cafe": "Café", "bar": "Bar", "pub": "Pub", "fast_food": "Imbiss / Take-away",
    "ice_cream": "Glacé", "nightclub": "Club", "hairdresser": "Coiffeur / Barber", "beauty": "Kosmetik / Nails",
    "cosmetics": "Kosmetik", "massage": "Massage", "tattoo": "Tattoo", "tanning_salon": "Solarium",
    "bakery": "Bäckerei", "butcher": "Metzgerei", "farm": "Hofladen", "convenience": "Quartierladen", "deli": "Feinkost",
    "grocery": "Lebensmittel", "cheese": "Käserei", "dairy": "Käserei / Milchladen", "wine": "Weinhandlung",
    "alcohol": "Getränke", "beverages": "Getränke", "coffee": "Kaffee", "tea": "Tee", "chocolate": "Chocolaterie",
    "confectionery": "Confiserie", "pastry": "Konditorei", "kiosk": "Kiosk", "florist": "Blumen", "optician": "Optiker",
    "jewelry": "Schmuck / Uhren", "watches": "Uhren", "clothes": "Mode", "shoes": "Schuhe", "fabric": "Stoffe",
    "tailor": "Schneiderei", "shoemaker": "Schuhmacher", "books": "Buchhandlung", "stationery": "Papeterie",
    "gift": "Geschenke", "toys": "Spielwaren", "furniture": "Möbel", "interior_decoration": "Einrichtung",
    "bicycle": "Velo", "car": "Autohandel", "car_repair": "Garage / Carrosserie", "motorcycle": "Motorrad",
    "motorcycle_repair": "Motorradwerkstatt", "tyres": "Pneu", "car_wash": "Autowäsche", "car_parts": "Autoteile",
    "electronics": "Elektronik", "hifi": "Hi-Fi", "computer": "Computer", "mobile_phone": "Handy", "copyshop": "Copyshop",
    "photo": "Foto", "photographer": "Fotograf", "sports": "Sport", "outdoor": "Outdoor", "pet": "Tierbedarf",
    "pet_grooming": "Hundesalon", "animal_training": "Tierschule", "veterinary": "Tierarzt", "pharmacy": "Apotheke",
    "chemist": "Drogerie", "doctors": "Arztpraxis", "doctor": "Arztpraxis", "clinic": "Gesundheitszentrum",
    "dentist": "Zahnarzt", "physiotherapist": "Physiotherapie", "alternative": "Naturheilpraxis / Alternativmedizin",
    "podiatrist": "Podologie / Fusspflege", "hearing_aids": "Hörgeräte", "medical_supply": "Orthopädie / Sanitätshaus",
    "hotel": "Hotel", "guest_house": "Pension / B&B", "hostel": "Hostel", "apartment": "Ferienwohnung",
    "camp_site": "Camping", "chalet": "Chalet", "museum": "Museum", "gallery": "Galerie", "art": "Kunst / Galerie",
    "theatre": "Theater", "cinema": "Kino", "library": "Bibliothek", "arts_centre": "Kulturzentrum",
    "childcare": "Kita", "kindergarten": "Kindergarten", "driving_school": "Fahrschule", "music_school": "Musikschule",
    "language_school": "Sprachschule", "dancing_school": "Tanzschule", "fitness_centre": "Fitness / Studio",
    "sports_centre": "Sportanlage", "miniature_golf": "Minigolf", "bowling_alley": "Bowling", "dance": "Tanz",
    "horse_riding": "Reitstall", "laundry": "Wäscherei", "dry_cleaning": "Textilreinigung", "travel_agency": "Reisebüro",
    "funeral_directors": "Bestatter", "second_hand": "Secondhand", "antiques": "Antiquitäten", "locksmith": "Schlüsseldienst",
    "electrician": "Elektriker", "plumber": "Sanitär", "painter": "Maler / Gipser", "carpenter": "Schreiner / Zimmerei",
    "roofer": "Dachdecker / Spengler", "gardener": "Gartenbau", "cleaning": "Reinigung", "floorer": "Bodenleger",
    "tiler": "Plattenleger", "hvac": "Heizung / Lüftung", "metal_construction": "Metallbau", "caterer": "Catering",
    "brewery": "Brauerei", "winery": "Weingut", "distillery": "Brennerei", "garden_centre": "Gartencenter",
    "hardware": "Eisenwaren", "paint": "Farben", "doityourself": "Baumarkt", "curtain": "Vorhänge",
    "musical_instrument": "Musikinstrumente", "bed": "Betten", "kitchen": "Küchen", "bag": "Lederwaren",
    "tobacco": "Tabak", "e-cigarette": "E-Zigaretten", "variety_store": "Gemischtwaren", "craft": "Basteln",
    "sewing": "Nähen", "nutrition_supplements": "Nahrungsergänzung", "herbalist": "Kräuter", "watchmaker": "Uhrmacher",
    "jeweller": "Goldschmied", "events_venue": "Eventlokal", "electrical": "Elektro", "dressmaker": "Schneiderei",
    "handicraft": "Kunsthandwerk", "sharpening": "Schleiferei", "general": "Laden", "leather": "Lederwaren", "motel": "Motel",
    "beekeeper": "Imkerei", "bathroom_furnishing": "Bad / Sanitär", "houseware": "Haushaltwaren", "agrarian": "Landi / Agrar",
    "boat_rental": "Bootsvermietung", "stonemason": "Steinmetz", "metal_works": "Metallbau", "joiner": "Schreinerei",
    "party": "Partybedarf", "electronics_repair": "Handy- / Elektronikreparatur", "trade": "Fachhandel", "upholsterer": "Polsterei", "psychotherapist": "Psychotherapie", "boutique": "Boutique",
    "occupational_therapist": "Ergotherapie", "health_food": "Reformhaus / Bioladen", "lighting": "Leuchten",
    "nutrition_counselling": "Ernährungsberatung", "builder": "Baugeschäft", "sawmill": "Sägerei",
    "bicycle_rental": "Velovermietung", "seafood": "Fischhandel", "agricultural_engines": "Landmaschinen",
    "fireplace": "Cheminée / Ofenbau", "stove_fitter": "Ofenbau", "escape_game": "Escape Room", "baby_goods": "Babyartikel",
    "studio": "Studio", "flooring": "Bodenbeläge", "amusement_arcade": "Spielsalon", "spices": "Gewürze",
    "biergarten": "Gartenwirtschaft", "organ_builder": "Orgelbau", "blacksmith": "Schmiede", "plasterer": "Gipser",
    "weapons": "Waffen", "tinsmith": "Spengler", "appliance": "Haushaltgeräte", "pottery": "Töpferei",
    "car_painter": "Autospritzwerk", "music": "Musikladen", "window_construction": "Fensterbau", "indoor_play": "Indoorspielplatz",
    "honey": "Honig", "rental": "Vermietung", "ski": "Ski", "glass": "Glas", "transport": "Transport", "printer": "Druckerei",
    "print_shop": "Druckerei", "printing": "Druckerei", "carpet": "Teppiche", "country_store": "Landwirtschaftsladen",
    "toolmaker": "Werkzeugbau", "truck": "Lastwagen", "vegetables": "Gemüse", "greengrocer": "Früchte / Gemüse",
    "parquet_layer": "Bodenleger", "tiles": "Platten", "interior_work": "Innenausbau", "water_sports": "Wassersport",
    "cabinet_maker": "Schreinerei", "terrarium": "Terraristik", "midwife": "Hebamme", "boat": "Boote", "key_cutter": "Schlüsseldienst",
    "glaziery": "Glaserei", "optometrist": "Optiker", "cannabis": "CBD / Hanf", "esoteric": "Esoterik", "animal_boarding": "Tierpension",
    "coffee_roasting": "Kaffeerösterei", "printmaker": "Druckerei", "hunting": "Jagd", "wool": "Wolle", "clockmaker": "Uhrmacher",
    "kitchen_manufacturer": "Küchenbau", "travel_agent": "Reisebüro", "perfumery": "Parfümerie", "religion": "Religiöse Artikel",
    "games": "Spiele", "doors": "Türen", "restoration": "Restaurierung", "scuba_diving": "Tauchen", "saddler": "Sattlerei",
    "radiotechnics": "Elektronik", "minerals": "Mineralien", "newsagent": "Kiosk", "sauna": "Sauna", "audiologist": "Hörgeräte",
    "speech_therapist": "Logopädie", "trampoline_park": "Trampolinpark", "massage_therapist": "Massage", "chocolatier": "Chocolaterie",
    "confectionery;pastry": "Confiserie", "frozen_food": "Tiefkühlprodukte", "pasta": "Pasta", "photo_studio": "Fotostudio",
    "video_games": "Videospiele", "model": "Modellbau", "collector": "Sammlerladen", "frame": "Einrahmungen", "tableware": "Geschirr",
    "wholesale": "Grosshandel", "swimming_pool": "Poolbau", "hot_tub": "Whirlpools", "security": "Sicherheit", "scooter": "Roller",
    "trailer": "Anhänger", "caravan": "Wohnmobile", "fishing": "Fischereiartikel", "surf": "Surfen", "golf": "Golf", "garden_furniture": "Gartenmöbel",
    "cosmetics;perfumery": "Kosmetik", "medical_laboratory": "Labor", "electrical_supplies": "Elektromaterial", "yes": "Laden / Gewerbe",
    "basket_maker": "Korbmacherei", "bookbinder": "Buchbinderei", "sculptor": "Bildhauerei", "goldsmith": "Goldschmied",
    "signmaker": "Beschriftungen", "sun_protection": "Storen", "insulation": "Isolation", "scaffolder": "Gerüstbau",
    "chimney_sweeper": "Kaminfeger", "pest_control": "Schädlingsbekämpfung", "oil_mill": "Ölmühle", "grinding_mill": "Mühle",
    "cider": "Mosterei", "distiller": "Brennerei", "boatbuilder": "Bootsbau", "ice-cream": "Glacé", "hairdresser_supply": "Coiffeurbedarf",
    "estate_agent": "Immobilien", "fashion_accessories": "Modeaccessoires", "luthier": "Geigenbau", "repair": "Reparaturen",
    "shoe_repair": "Schuhmacher", "storage_rental": "Lagerräume", "window_blind": "Storen", "gold_buyer": "Goldankauf", "atelier": "Atelier",
    "dental_technician": "Zahntechnik", "printer_ink": "Druckerzubehör", "food": "Lebensmittel", "groundskeeping": "Hauswartung / Garten",
    "anime": "Comics / Manga", "wigs": "Perücken", "pawnbroker": "Pfandleihe", "psychic": "Lebensberatung", "orthopedics": "Orthopädie",
    "camera": "Foto", "candles": "Kerzen", "photographic_laboratory": "Fotolabor", "household_linen": "Bett- / Tischwäsche",
    "piano_tuner": "Klavierstimmer", "building_materials": "Baumaterial", "video": "Video", "vacuum_cleaner": "Haushaltgeräte",
    "tractor": "Landmaschinen", "furnace": "Ofenbau", "pyrotechnics": "Feuerwerk", "free_flying": "Gleitschirm", "transportation": "Transport",
    "carpet_layer": "Bodenleger", "beer": "Bier", "engraver": "Gravuren", "water": "Getränke", "money_lender": "Pfandleihe",
}
LABEL_GROUP = {"gastronomy": "Gastronomie", "beauty_wellness": "Schönheit / Wellness", "accommodation": "Unterkunft",
               "food_shop": "Lebensmittelladen", "retail": "Fachgeschäft", "trades": "Handwerk", "vehicles": "Fahrzeuge",
               "sport_leisure": "Sport / Freizeit", "services": "Dienstleistung", "health": "Gesundheit", "culture_education": "Kultur / Bildung"}
CANTON = dict(zip("ZH BE LU UR SZ OW NW GL ZG FR SO BS BL SH AR AI SG GR AG TG TI VD VS NE GE JU".split(), (
    "Zürich|Bern|Luzern|Uri|Schwyz|Obwalden|Nidwalden|Glarus|Zug|Freiburg|Solothurn|Basel-Stadt|Basel-Landschaft|Schaffhausen|"
    "Appenzell Ausserrhoden|Appenzell Innerrhoden|St. Gallen|Graubünden|Aargau|Thurgau|Tessin|Waadt|Wallis|Neuenburg|Genf|Jura").split("|")))

# how much a new website usually matters for winning walk-in customers (0-10)
WEIGHT_GROUP = {"gastronomy": 10, "beauty_wellness": 10, "accommodation": 9, "food_shop": 8, "retail": 8, "trades": 8,
                "vehicles": 8, "sport_leisure": 7, "services": 7, "health": 6, "culture_education": 5}
WEIGHT = {"library": 1, "museum": 3, "childcare": 5, "doctors": 5, "clinic": 4, "pharmacy": 4, "kindergarten": 2,
          "arts_centre": 3, "theatre": 3, "sports_centre": 3}

NEED = {
    "none": (70, "Keine eigene Website gefunden"),
    "hijacked": (72, "Auf der Website steht heute fremde Werbung (z. B. Online-Casino): Domain verloren oder Website gehackt"),
    "suspended": (71, "Website abgeschaltet oder gesperrt: Es erscheint nur ein Hinweis"),
    "parked": (70, "Domain ist nur geparkt, es gibt keine Website"),
    "dead_domain": (67, "Eingetragene Website existiert nicht mehr (Domain erloschen)"),
    "error_page": (66, "Eingetragene Website zeigt nur eine Fehlermeldung"),
    "empty": (64, "Website ist leer"),
    "social_only": (68, "Nur Social-Media-Seite, keine eigene Website"),
    "directory_only": (66, "Nur Eintrag auf fremdem Portal, keine eigene Website"),
    "placeholder": (66, "Nur automatisch erzeugte Kurzseite eines Verzeichnisses, keine eigene Website"),
    "under_construction": (52, "Website ist nur eine Baustellen-Seite («bald online»)"),
    "operator_site": (44, "Keine eigene Website: gehört laut E-Mail-Adresse zu einem grösseren Betrieb"),
    "unconfirmed": (32, "Passende Domain gefunden, liess sich aber nicht automatisch prüfen: kurz selbst öffnen"),
    "unreachable": (30, "Website war beim Prüfen nicht erreichbar (kann vorübergehend sein)"),
    "not_checkable": (15, "Website erlaubt keine automatische Prüfung, Zustand unbekannt"),
}
# placeholders, and landline numbers that cannot exist
FAKE_PHONE = re.compile(r"(0 ?00 ?00 ?00|8 ?88 ?88 ?88|1 ?23 ?45 ?67)$|^\+41 (2[1-7]|3[1-4]|4[1-4]|5[1-6]|6[12]|[789]1) [01]|^\+41 73 ")
BAD_MAIL = re.compile(r"(datenschutz|privacy|dsgvo|legal|no-?reply|webmaster|hosttech|localsearch|support@)", re.I)


# public works, associations and Swiss branches of international companies: no customers for a small website
NOT_A_CUSTOMER = re.compile(r"wasserversorgung|elektrizitätswerk|wasserwerk|werkhof|kantonsschule|verband\b|kraftwerke?\b.*\bag\b|"
                            r"semiconductor|logistics|\((schweiz|suisse|svizzera|switzerland)\)|\b(schweiz|swiss|switzerland) (ag|gmbh|sa)\b|"
                            r"\b(suisse|svizzera) (sa|sagl|sàrl)\b|\bpty\b|\b(australia|brisbane)$|\betavis\b|"
                            r"^mensa\b|\bmensa$|personal(restaurant|kantine|cafeteria)|\buape\b|\btagesschule\b|^hort (?!.*(gmbh|ag)$)|^hort$", re.I)


# Australian postcodes have four digits, too, so its shops turn up in Swiss towns
ABROAD = re.compile(r"\b(Rd|Hwy|Highway|NSW|QLD|Australia|New Zealand)\b|(?<!Unnamed )\bRoad\b|\w Street\b|[a-z] Ave\b|, France\b|"
                    r"[a-z] (St|Dr|Pl|Ct|Tce|Cres|Pde|Way|Court|Lane|Approach) \d+[A-Z]?$|[a-z] (Grove|Parade|Crescent|Terrace|Drive|Espl)\b|"
                    r"\b(Ethiopia|Cyprus|skopje|palistain)\b|^(Rruga|Lugar|Paraje) |\bSão\b")


# front pages of site builders: the customer's page behind the link is gone
BUILDER = {"shopify.com": "Shopify", "accounts.shopify.com": "Shopify", "wordpress.com": "WordPress.com"}
# marketplaces, forms and encyclopedias that a source calls the website of a business
NOT_A_SITE = re.compile(r"(^|\.)wikipedia\.org$|^(booksy|canva|issuu|messenger|threads)\.com$|^(tutti|anibis)\.ch$|^amazon\.\w+$|\.forms\.app$|"
                        r"^(forms\.(office\.com|zohopublic\.eu)|guest\.foratable\.com|app\.resmio\.com|booking\.myrezapp\.com)$")


def misplaced(r):
    """Shops from overseas that the source has put on the Swiss map by mistake."""
    p, sites = r["phone"] or "", [host_of(u) for u in listed(r)]
    if not r["osm"] and (ABROAD.search(r["street"] or "") or sites and all(h.endswith((".au", ".nz", ".uk")) for h in sites)):
        return True
    return not r["osm"] and p.startswith("+") and not re.match(r"\+(4|3|90)", p) and not any(h.endswith((".ch", ".swiss")) for h in sites)


def street(s, canton):
    """Usual spelling where the source has capitals: Rue Henri-DUNANT (the register of Geneva), BAHNHOFSTRASSE 5."""
    s = re.sub(r"\s+", " ", (s or "").replace("\\n", " ")).strip()
    shout = not re.search(r"[a-zà-ÿ]", s)
    least = 3 if shout or canton == "GE" else 4  # KMU-Park, KSA stay as they are

    def calm(m):
        w = m[0]
        if w in ("BIS", "TER"):
            return w.lower()
        if shout and m.start() and w in ("DE", "DU", "DES", "LA", "LE", "LES", "ET", "DI", "DA", "AM", "IM"):
            return w.lower()
        return w if len(w) < least or re.fullmatch(r"[IVXLC]+|CERN|EPFL|UNIL|GVA|CFF", w) else w.capitalize()
    return re.sub(r"(?<![A-Za-zÀ-ÿ])[A-ZÀ-ÖØ-Þ]{2,}(?![A-Za-zÀ-ÿ])", calm, s) or None


def site_mail(a, host):
    c = [m for m in a.get("emails", []) if not BAD_MAIL.search(m)]
    dom = lambda m: m.split("@")[1]
    own = [m for m in c if dom(m) in host or host.endswith(dom(m))]
    pick = own or [m for m in c if dom(m) in FREEMAIL] or (c if len(c) == 1 else [])
    return pick[0] if pick else None


def site_phone(a, region):
    """The local number on the website; region: tuple of the usual area codes of the canton."""
    p = a.get("phones", [])
    pick = [x for x in p if x.startswith(region)] or [x for x in p if re.match(r"\+41 7\d", x)] or (p if len(p) == 1 else [])
    return pick[0] if pick else None


def browser_check(key):
    f = DATA / "render" / f"{key}.json"
    return json.loads(f.read_text()) if f.exists() else {}


def belongs(r, a, u):
    """Does the page mention this business at all?"""
    page = ascii_fold(" ".join((a.get("title") or "", a.get("text") or "", a.get("contact_text") or "",
                                host_of(u).replace("-", ""))))
    core = [x for x in words(r["name"]) if x not in GENERIC and len(x) > 2] or words(r["name"])
    nums = {digits(p) for p in a.get("phones", [])} | {digits(x) for x in re.findall(r"[\d+][\d\s/().\-]{8,18}\d", page)}
    return any(x in page for x in core) or bool(r["phone"] and digits(r["phone"]) in nums) or \
        bool(r["street"] and ascii_fold(r["street"]) in page)


# what stands at the domain of the e-mail address when it is not a website
OWN_DOMAIN = {"mail_only": "sie wird aber nur für E-Mails gebraucht", "parked": "dort gibt es aber noch keine Website", "empty": "die Seite dort ist aber leer",
              "error_page": "dort erscheint aber nur eine Fehlermeldung", "suspended": "sie ist aber gesperrt",
              "unreachable": "dort antwortet aber keine Website"}


# a page at exactly the name of the business that does not prove whose it is
EXACT = {"branches": "aber ohne diesen Standort: vermutlich eine Filiale",
         "no_address": "aber ohne Adresse und Telefon: kurz selbst öffnen, ob sie zu diesem Betrieb gehört",
         "other_phone": "aber ohne Adresse und mit anderer Telefonnummer: kurz selbst öffnen, ob sie zu diesem Betrieb gehört"}


def lead(r, v, rev, design_by_host, region, dead_mail, estimates, mails):
    if NOT_A_CUSTOMER.search(r["name"]) or namesakes.is_chain(r):
        return None, "not a small local business"
    if misplaced(r):
        return None, "not in Switzerland"
    u = choose(r, v)
    a = v.get(u) or {} if u else {}
    status, kin = a.get("status", "none"), r.get("namesake") or {}
    fits = lambda k: r.get(k) and namesakes.unproven(r, k) not in rev["ambiguous"]
    if u and fetch_sites.key(u) in rev["closed"]:
        return None, rev["closed"][fetch_sites.key(u)]
    if u and fetch_sites.key(u) in rev["hijacked"]:
        status = "hijacked"
    if a.get("foreign_script") and not belongs(r, a, u):
        status = "hijacked"
    host = host_of(a.get("final_url") or u) if u else ""
    # pages that Google or a directory once made for everybody and has switched off: says nothing about the business
    switched_off = BUILDER.get(host) or "Google (business.site)" if host in BUILDER or host.endswith("business.site") else \
        "localsearch (digitalone.site)" if host.endswith("digitalone.site") and status == "error_page" else None
    if switched_off:
        status, u, a = "none", None, {}
    if NOT_A_SITE.search(host):
        status, a = "directory_only", {}
    if status == "empty" and browser_check(fetch_sites.key(u)).get("words", 0) >= 12:
        status, a = "not_checkable", {**a, "why": "Inhalt erscheint erst im Browser, Zustand nicht automatisch beurteilt"}
    at = r["email"].split("@")[1] if r["email"] else None
    mail, exact = (mails.get(at) or {}).get("status") if status == "none" else None, None
    if status not in WORKING + ("not_checkable", "under_construction", "unreachable"):
        if mail == "not_checkable":
            status, u, a = "unconfirmed", f"https://{at}/", {}
        elif mail == "under_construction":
            status, u, a = mail, f"https://{at}/", mails[at]
        elif fits("possible"):
            status, u, a = "unconfirmed", r["possible"], {}
        elif fits("exact"):
            (u, exact), status, a = r["exact"], "unconfirmed", {}
        elif r.get("operator_site") and status == "none" and host_of(r["operator_site"]) not in FREEMAIL:
            status, u, a = "operator_site", r["operator_site"], {}
        elif kin.get("sure") and status == "none":
            status, u, a = "operator_site", kin["url"], {}
    working = status in WORKING
    verify, issues, mobile, design, guess = [], [], None, None, None

    if working:
        issues = list(a["issues"])
        b = browser_check(fetch_sites.key(u))
        if b.get("layoutWidth"):
            mobile = b["layoutWidth"] <= 430
            issues = [i for i in issues if i["code"] != "not_mobile"]
            if not mobile:
                issues.insert(0, {"code": "not_mobile", "text": "Nicht für Handys optimiert", "pts": 35})
            elif b["innerWidth"] >= 490:
                issues.append({"code": "mobile_overflow", "text": "Auf dem Handy ragen Teile über den Bildschirmrand", "pts": 8})
        elif any(i["code"] == "not_mobile" for i in issues):
            mobile = False
        design = rev["design"].get(fetch_sites.key(u)) or design_by_host.get(host)
        if design == "poor":
            issues.insert(0, {"code": "design", "text": "Gestaltung wirkt stark veraltet oder unfertig", "pts": 40})
        elif design == "dated":
            issues.insert(0, {"code": "design", "text": "Gestaltung wirkt nicht mehr zeitgemäss", "pts": 20})
        guess = None if design else estimates.get(u)
        if guess and guess >= 0.6:
            issues.insert(0, {"code": "design_estimate", "pts": 20 if guess >= 0.75 else 12,
                              "text": "Gestaltung wirkt vermutlich nicht mehr zeitgemäss (automatische Schätzung)"})
        pts = min(100, sum(i["pts"] for i in issues))
        status = "outdated" if pts >= 40 else "dated" if pts >= 18 else "ok"
        need = 54 + pts * 0.14 if status == "outdated" else 34 + pts * 0.35 if status == "dated" else pts * 0.8
        reasons = [i["text"] for i in sorted(issues, key=lambda i: -i["pts"])]
        if status == "ok":
            reasons = ["Website funktioniert und wirkt zeitgemäss"] + [f"Kleinigkeit: {x}" for x in reasons]
        if not belongs(r, a, u):
            verify.append("Website nennt den Betrieb nicht eindeutig: prüfen, ob sie zu ihm gehört")
    else:
        need, text = NEED[status]
        reasons = [text]
        if switched_off and status == "none":
            reasons = [f"Keine eigene Website: nur eine automatische Seite von {switched_off}, und die ist abgeschaltet"]
        if status == "operator_site" and r.get("operator_name"):
            other = host_of(u) if r["operator_name"] == host_of(u) else f"«{r['operator_name']}» ({host_of(u)})"
            need, reasons = 50, [f"Keine eigene Website gefunden; dieselbe Telefonnummer steht auf der Website von {other}"]
            verify.append(f"Telefonnummer gehört auch zu {other}: gleicher Inhaber, Nachfolger oder dessen Website?")
        elif status == "operator_site" and u == kin.get("url"):
            reasons = [f"Keine eigene Website gefunden: vermutlich Filiale von «{kin['name']}», {kin['city']} ({host_of(u)})" if kin["city"]
                       else f"Vermutlich Filiale einer Firma mit mehreren Standorten ({host_of(u)})"]
        elif fits("broken") and status == "none":
            verify.append(f"Die Domain {host_of(r['broken'][0])} passt zum Namen, zeigt aber nur " +
                          {"error_page": "eine Fehlermeldung: gehört sie diesem Betrieb?",
                           "suspended": "einen Sperrhinweis: gehört sie diesem Betrieb?",
                           "under_construction": "eine Baustellen-Seite: ist dort seine Website in Arbeit?"}[r["broken"][1]])
        elif kin and status == "none":
            verify.append(f"Gleicher Name wie «{kin['name']}», {kin['city']} ({host_of(kin['url'])}): gehört er dazu?" if kin["city"]
                          else f"Gleicher Name wie eine Firma mit mehreren Standorten ({host_of(kin['url'])}): gehört er dazu?")
        if a.get("official"):
            need, reasons = 60, ["Nur eine Seite auf der Website der Gemeinde, keine eigene Website"]
        if status == "not_checkable" and a.get("why"):
            reasons = [a["why"]]
        if exact:
            reasons = [f"Unter {host_of(u)} steht eine Website mit genau diesem Namen, " +
                       EXACT[exact]]
        elif status == "unconfirmed" and mail:
            reasons = [f"Zur E-Mail-Adresse gehört die Domain {at}. Ob dort eine Website läuft, liess sich nicht automatisch prüfen: "
                       "kurz selbst öffnen"]
        elif status == "none" and mail in OWN_DOMAIN:
            reasons.append(f"Eigene Domain {at} ist vorhanden (E-Mail-Adresse), {OWN_DOMAIN[mail]}")

    if status in ("none", "dead_domain") and r.get("maybe_site"):
        verify.append(f"Domain {r['maybe_site']} gibt es, sie liess sich nicht prüfen: evtl. die Website dieses Betriebs")

    # contact: map data first, then what the business itself publishes on its website
    src = r.get("src", {})
    origin = lambda k: {"overture": "overture"}.get(src.get(k), "openstreetmap") if r[k] else None
    email, phone = r["email"], None if FAKE_PHONE.search(r["phone"] or "") else r["phone"]
    email_src, phone_src = origin("email"), origin("phone")
    lost_mail = None
    if email and (email.split("@")[1] in dead_mail or status == "hijacked" and email.split("@")[1] == host_of(u)):
        lost_mail, email, email_src = email, None, None
    if working:
        if not email and site_mail(a, host):
            email, email_src = site_mail(a, host), "website"
        if not phone and site_phone(a, region):
            phone, phone_src = site_phone(a, region), "website"

    ov = r.get("overture") or {}
    edited = r["osm_updated"] or ""
    sources = (["openstreetmap"] if r["osm"] else []) + [f"overture:{d.lower()}" for d in ov.get("datasets", [])]
    gone = status in ("dead_domain", "hijacked", "parked", "error_page", "empty", "suspended")
    if gone:
        verify.append("Website ist weg: vor dem Kontakt prüfen, ob der Betrieb noch offen ist")
    abroad = bool(phone and not phone.startswith("+41"))
    if abroad:
        verify.append("Ausländische Telefonnummer: prüfen, ob es den Betrieb hier gibt")
    if ov.get("status") == "permanently_closed":
        verify.append("Eine Quelle meldet «dauerhaft geschlossen», die andere führt den Betrieb weiter")
    reg = r.get("register") or {}
    by_name = reg.get("match", "").startswith("name")
    if reg.get("liquidation"):
        verify.append("Eine Firma gleicher Branche an dieser Adresse ist in Liquidation: Betrieb geschlossen oder neuer Betreiber?")
    if reg.get("ended"):
        verify.append(f"{reg['ended']} (gleicher Name) wird aufgelöst. An dieser Adresse eingetragen: {reg['name']}. Gibt es den Betrieb noch?")
    if r.get("register_missing"):
        verify.append("Firma steht unter diesem Namen nicht im Handelsregister des Kantons: umbenannt, weggezogen oder gelöscht" +
                      (f". An dieser Adresse eingetragen: {reg['name']}" if reg else ""))
    # points for signs that the business is alive today
    alive = (3 if working and belongs(r, a, u) else 2 if working else 0) + (3 if by_name else 0) + \
        (1 if reg.get("match") == "address_and_trade" and not reg["liquidation"] and not r.get("register_missing") else 0) + \
        (2 if edited >= f"{TODAY.year - 1}" else 1 if edited >= f"{TODAY.year - 4}" else 0) + \
        (1 if ov else 0) + (1 if ov and r["osm"] else 0) - (1 if gone else 0) - (1 if abroad else 0) - \
        (2 if reg.get("liquidation") or reg.get("ended") or r.get("register_missing") else 0)
    confidence = "low" if reg.get("ended") and not working else "high" if alive >= 3 else "medium" if alive == 2 else "low"
    if confidence == "low" and not reg.get("ended"):
        verify.append(f"Kaum Belege, dass es den Betrieb noch gibt (Karteneintrag von {edited[:4]})" if edited else
                      "Kaum Belege, dass es den Betrieb noch gibt (nur ein Firmenverzeichnis)")

    weight = WEIGHT.get(r["category"], WEIGHT_GROUP.get(r["group"], 5))
    score = need + (8 if phone else 0) + (7 if email else 0) + weight * (0.4 if status == "ok" else 1) + \
        {"high": 5, "medium": 2, "low": 0}[confidence]
    if lost_mail:
        reasons.append(f"E-Mail-Adresse {lost_mail} funktioniert nicht mehr: die Domain ist weg")
    if not phone and not email:
        reasons.append("Weder Telefon noch E-Mail gefunden: vorbeigehen oder nachschlagen")
        score = min(score - 10, 69)
    if confidence == "low":
        score = min(score - 10, 69)
    if status in ("ok", "not_checkable"):
        score = min(score, 35)
    if status in ("unreachable", "unconfirmed"):
        score = min(score, 49)
    if a.get("goodbye"):
        score, confidence = min(score, 20), "low"
        reasons = [f"Website meldet eine Schliessung: «… {a['goodbye'][:220]} …»"]
        verify.insert(0, "Der Betrieb schliesst laut seiner Website oder hat schon geschlossen")
    score = max(0, min(100, round(score)))
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 50 else "D" if score >= 30 else "E"

    if r.get("lost_domain") and not working:
        reasons.append(f"Auf {r['lost_domain']} (vermutlich die frühere Adresse) läuft heute ein Online-Casino")

    f = a.get("features") or {}
    yes = lambda k: (bool(f[k]) if k in f else None) if working else None
    rating = a.get("own_rating") if working else None
    return {
        "id": None, "name": r["name"], "category": r["category"], "category_de": LABEL.get(r["category"]) or LABEL_GROUP[r["group"]],
        "category_group": r["group"],
        "address": {"street": street(r["street"], r["canton"]), "postcode": r["postcode"], "city": r["locality"], "municipality": r["municipality"],
                    "canton": r["canton"], "lat": r["lat"], "lon": r["lon"],
                    "street_source": "nearest_official_address" if r.get("street_guessed") else "listed"},
        "city_population": r["population"], "language": r.get("lang", "de"),
        "contact": {"has_phone": bool(phone), "phone": phone, "phone_source": phone_src,
                    "has_email": bool(email), "email": email, "email_source": email_src},
        "website": {
            "has_website": True if working or status == "not_checkable" else None if status in ("unreachable", "unconfirmed") else False,
            "url": (a.get("final_url") if working else None) or u, "status": status,
            "found_via": None if not u else "openstreetmap" if u == r["website"] and r["osm"] else "overture" if u in listed(
                         {**r, "guessed": []}) else "own_search",
            "mobile_friendly": mobile, "https": a.get("https") if working else None, "design": design or ("dated" if guess and guess >= 0.6 else None) if working else None,
            "design_source": ("screenshot" if design else "estimate" if guess is not None else None) if working else None,
            "platform": a.get("platform") if working else None, "title": a.get("title") if working else None,
            "problems": [i["code"] for i in issues]},
        "online_presence": {
            "facebook": r["facebook"] or a.get("site_facebook"), "instagram": r["instagram"] or a.get("site_instagram"),
            "online_booking": yes("online_booking"), "online_shop": yes("online_shop"), "contact_form": yes("contact_form"),
            "newsletter": yes("newsletter"), "chat_or_whatsapp": yes("chat_or_whatsapp"),
            "google_map_on_site": yes("google_map_embedded"), "languages": f.get("languages") or None},
        "commercial_register": {"found": bool(reg), "company": reg.get("name"), "match": reg.get("match")},
        "opening_hours": r["opening_hours"],
        "reviews": {"count": rating["count"] if rating else None, "average": rating["value"] if rating else None,
                    "source": "own_website" if rating else None},
        "google_maps": {"listed": None},
        "improvement": {"grade": grade, "score": score, "reasons": reasons},
        "verify_first": verify, "confidence": confidence,
        "sources": sources, "map_entry_updated": edited or None, "website_checked": a.get("checked"),
        "related_businesses": r.get("related", []),
        "source_ids": {"osm": r["osm"], "overture": ov.get("id")},
        "_rank": alive + (1 if phone and email else 0) + weight / 10 - (3 if verify else 0),
    }, None


GUIDE = {
    "city_population": "Einwohner der politischen Gemeinde (amtlich, swisstopo)",
    "website.status": {
        "none": "keine Website gefunden", "ok": "funktioniert, zeitgemäss", "dated": "in die Jahre gekommen",
        "outdated": "klar veraltet", "dead_domain": "eingetragene Adresse existiert nicht mehr",
        "hijacked": "Fremde Inhalte (Domain verloren oder gehackt)", "suspended": "Website abgeschaltet oder gesperrt", "parked": "Domain nur geparkt",
        "error_page": "nur Fehlermeldung", "empty": "leere Seite", "under_construction": "Baustellen-Seite",
        "placeholder": "automatische Kurzseite eines Verzeichnisses", "social_only": "nur Social Media",
        "directory_only": "nur Eintrag auf fremdem Portal", "unreachable": "nicht erreichbar, evtl. vorübergehend",
        "unconfirmed": "Domain passt genau zum Namen, liess sich aber nicht prüfen, oder die Seite dort nennt diesen Standort nicht",
        "operator_site": "keine eigene Website, url zeigt auf den dahinterstehenden Betrieb",
        "not_checkable": "Seite erlaubt keine automatische Prüfung"},
    "website.design": "ok / dated (nicht mehr zeitgemäss) / poor (stark veraltet)",
    "website.design_source": "screenshot = von Auge beurteilt; estimate = automatische Schätzung aus dem Quelltext, trifft bei "
                             "«dated» in rund 3 von 4 Fällen zu",
    "language": "Hauptsprache der Gemeinde (de / fr / it), für die Kontaktaufnahme",
    "website.found_via": "openstreetmap / overture = eingetragen; own_search = selbst gefunden und anhand von Telefon, "
                         "Adresse oder Name bestätigt",
    "improvement.grade": {
        "A": "ab 85: keine brauchbare Website und gut erreichbar, zuerst kontaktieren", "B": "70-84: grosses Potenzial",
        "C": "50-69: veraltete Website oder Kontaktdaten fehlen", "D": "30-49: einzelne Verbesserungen",
        "E": "unter 30: Website ist gut, höchstens Zusatzleistungen"},
    "improvement.score": "0-100: Bedarf (bis 72) + Telefon 8 + E-Mail 7 + Branche bis 10 + Verlässlichkeit bis 5",
    "verify_first": "vor dem Kontakt klären",
    "confidence": "Wie sicher der Betrieb noch existiert: high = Website läuft, im Handelsregister oder mehrere aktuelle Quellen; "
                  "low = kaum Belege",
    "commercial_register": "Abgleich mit dem Handelsregister (nur Firmen mit Sitz im Kanton). match: name / name_and_address = "
                           "gleiche Firma; address_and_trade = Firma gleicher Branche an derselben Adresse, vermutlich der "
                           "Betreiber. found=false beweist nichts: kleine Einzelfirmen müssen sich nicht eintragen",
    "same_customer": "ids weiterer Einträge mit derselben Website, Telefonnummer, E-Mail-Adresse oder Firma (Filialen, zweiter Betrieb): "
                     "nur einmal kontaktieren",
    "null": "null heisst immer: nicht bekannt oder nicht geprüft, nie «nein»",
}


def one_per_customer(leads):
    """Same phone and same name or website = one customer; the same phone at a different business is a warning sign."""
    kept, by_phone = [], {}
    host = lambda x: host_of(x["website"]["url"]) if x["website"]["url"] else None
    for x in leads:
        p = x["contact"]["phone"]
        for y in by_phone.get(p, []) if p else []:
            a, b = (set(words(z["name"])) - GENERIC for z in (x, y))
            kin = x["category_group"] == y["category_group"] or {x["category_group"], y["category_group"]} <= HOSPITALITY
            if kin and a & b and a & b in (a, b) or host(x) and host(x) == host(y):
                branch = "" if x["address"]["city"] == y["address"]["city"] else f", {x['address']['city']}"
                y["related_businesses"].append(x["name"] + branch)
                break
            for z, other in ((x, y), (y, x)):
                z["verify_first"].append(f"Telefonnummer ist auch bei «{other['name']}» eingetragen")
        else:
            kept.append(x)
            by_phone.setdefault(p, []).append(x)
    return kept


def number(leads, canton):
    """Every business keeps its id in all later versions of the list, whatever its rank is then."""
    f = DATA / f"ids_{canton}.json"
    ids = json.loads(f.read_text()) if f.exists() else {}
    keys = lambda x: [k for k in (x["source_ids"]["osm"], x["source_ids"]["overture"]) if k]
    n, used = max([int(i.split("-")[1]) for i in ids.values()] or [0]), set()
    for x in leads:
        x["id"] = next((ids[k] for k in keys(x) if k in ids and ids[k] not in used), None)
        if not x["id"]:
            n += 1
            x["id"] = f"{canton}-{n:05d}"
        used.add(x["id"])
        ids.update({k: x["id"] for k in keys(x)})
    f.write_text(json.dumps(ids))


def export(canton, limit=None):
    rows, rev = json.loads(stage(canton).read_text()), {**review(canton), "ambiguous": namesakes.ambiguous()}
    v = verdicts(sorted({u for r in rows for u in listed(r)}), canton)
    by_host = {}
    for f in (DATA / "render").glob("*.json"):  # the same site under another address (http, www, subpage)
        if not f.name.startswith("list") and rev["design"].get(f.stem):
            by_host.setdefault(host_of(json.loads(f.read_text())["url"]), rev["design"][f.stem])
    codes = collections.Counter(r["phone"][:6] for r in rows if r["phone"] and re.match(r"\+41 [2-6]\d", r["phone"]))
    region = tuple(c for c, n in codes.items() if n >= 0.03 * sum(codes.values()))
    f = DATA / f"mail_{canton}.json"
    mail = json.loads(f.read_text()) if f.exists() else {}
    ask = sorted({r["email"].split("@")[1] for r in rows if r["email"]} - set(mail) - FREEMAIL)
    with cf.ThreadPoolExecutor(32) as ex:
        mail.update({d: ok for d, ok in zip(ask, ex.map(mail_works, ask)) if ok is not None})
    f.write_text(json.dumps(mail))
    dead_mail = {d for d, ok in mail.items() if ok is False}
    at = {f"https://{r['email'].split('@')[1]}/" for r in rows if r["email"]} - {f"https://{d}/" for d in FREEMAIL}
    at = sorted(u for u in at if (fetch_sites.STORE / f"{fetch_sites.key(u)}.json.gz").exists())
    f = DATA / f"dns_{canton}.json"
    dns = json.loads(f.read_text()) if f.exists() else {}
    mails = {d: {"status": "mail_only"} for d, ok in mail.items() if ok and dns.get(d) is False and dns.get(f"www.{d}") is False}
    mails.update({host_of(u): a for u, a in verdicts(at, canton + "_guess").items() if a})
    estimates = design_model.estimate(v)
    namesakes.find(rows, v)
    leads, dropped = [], collections.Counter()
    for r in rows:
        x, why = lead(r, v, rev, by_host, region, dead_mail, estimates, mails)
        if x:
            leads.append(x)
        else:
            dropped[why if why.startswith("not a") else "closed or moved according to own website"] += 1
    leads.sort(key=lambda x: (-x["improvement"]["score"], -x["_rank"], x["name"]))
    n = len(leads)
    leads = one_per_customer(leads)
    dropped["second entry of the same customer"] = n - len(leads)
    number(leads, canton)
    f = DATA / "out" / f"{canton}.json"
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({"dropped": dropped, "businesses": leads[:limit]}, ensure_ascii=False))
    print(canton, len(leads), dict(dropped), summary(leads)["by_grade"], f"{len(dead_mail)} dead mail domains")


def summary(leads):
    count = lambda f: dict(collections.Counter(f(x) for x in leads).most_common())
    return {"by_grade": dict(sorted(count(lambda x: x["improvement"]["grade"]).items())),
            "by_website_status": count(lambda x: x["website"]["status"]),
            "by_category_group": count(lambda x: x["category_group"]),
            "with_phone": sum(x["contact"]["has_phone"] for x in leads),
            "with_email": sum(x["contact"]["has_email"] for x in leads),
            "with_working_website": sum(x["website"]["has_website"] is True for x in leads)}


def document(leads, title, **more):
    """The finished file: explanation first, then the businesses."""
    leads = [{k: v for k, v in x.items() if k != "_rank"} for x in leads]
    return {
        "meta": {
            "title": title, "created": TODAY.isoformat(), "businesses_in_file": len(leads), **more,
            "summary": summary(leads), "field_guide": GUIDE,
            "limitations": [
                "Google-Daten fehlen: reviews ist fast überall null und google_maps.listed überall null. Google verbietet "
                "das automatische Auslesen von Google Maps; es braucht dafür die offizielle Places-API mit eigenem Schlüssel.",
                "«Keine Website gefunden» heisst: weder in den Quellen eingetragen noch über naheliegende Domainnamen gefunden. "
                "In Stichproben mit einer Web-Suche hatte etwa jeder zehnte dieser Betriebe doch eine: vor dem Kontakt kurz nach "
                "dem Namen suchen.",
                "Betriebe können inzwischen geschlossen oder umgezogen sein, siehe verify_first und confidence."],
            "sources": [
                {"name": "OpenStreetMap", "licence": "ODbL 1.0", "attribution": "© OpenStreetMap-Mitwirkende"},
                {"name": "Overture Maps Places 2026-12-16", "licence": "CDLA-Permissive-2.0 (Foursquare-Anteil: Apache-2.0)"},
                {"name": "swisstopo: Gemeindegrenzen, Einwohner, amtliches Gebäudeadressverzeichnis", "licence": "OGD, Quellenangabe"},
                {"name": "Handelsregister (Zefix, Bundesamt für Justiz) über LINDAS", "licence": "offene Bundesdaten, Quellenangabe"},
                {"name": "Websites der Betriebe", "note": "eigene Prüfung, robots.txt beachtet"}]},
        "businesses": leads}
