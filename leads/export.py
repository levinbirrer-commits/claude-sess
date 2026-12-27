"""Turn the collected facts into a ranked, standardized lead list (JSON).

Field names are English, texts for people are German. null always means "not known / not checked", never "no".
"""
import collections
import concurrent.futures as cf
import datetime as dt
import json
import re

import fetch_sites
from build import DATA, WORKING, choose, listed, review, stage, verdicts
from find_site import GENERIC, digits, mail_works, words
from merge import HOSPITALITY
from normalize import FREEMAIL, ascii_fold, host_of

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
}

# how much a new website usually matters for winning walk-in customers (0-10)
WEIGHT_GROUP = {"gastronomy": 10, "beauty_wellness": 10, "accommodation": 9, "food_shop": 8, "retail": 8, "trades": 8,
                "vehicles": 8, "sport_leisure": 7, "services": 7, "health": 6, "culture_education": 5}
WEIGHT = {"library": 1, "museum": 3, "childcare": 5, "doctors": 5, "clinic": 4, "pharmacy": 4, "kindergarten": 2,
          "arts_centre": 3, "theatre": 3, "sports_centre": 3}

NEED = {
    "none": (70, "Keine eigene Website gefunden"),
    "hijacked": (72, "Domain verloren: Unter der alten Adresse läuft heute eine fremde Seite (z. B. Online-Casino)"),
    "suspended": (71, "Domain gesperrt: Statt der Website erscheint ein Warnhinweis"),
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
BAD_MAIL = re.compile(r"(datenschutz|privacy|dsgvo|legal|no-?reply|webmaster|hosttech|localsearch|support@)", re.I)


def site_mail(a, host):
    c = [m for m in a.get("emails", []) if not BAD_MAIL.search(m)]
    dom = lambda m: m.split("@")[1]
    own = [m for m in c if dom(m) in host or host.endswith(dom(m))]
    pick = own or [m for m in c if dom(m) in FREEMAIL] or (c if len(c) == 1 else [])
    return pick[0] if pick else None


def site_phone(a, region):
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


def lead(r, v, rev, design_by_host, region, dead_mail):
    u = choose(r, v)
    a = v.get(u) or {} if u else {}
    status = a.get("status", "none")
    if a.get("goodbye"):
        return None, "Betrieb verabschiedet sich auf seiner Website"
    if u and fetch_sites.key(u) in rev["closed"]:
        return None, rev["closed"][fetch_sites.key(u)]
    if u and fetch_sites.key(u) in rev["hijacked"]:
        status = "hijacked"
    host = host_of(a.get("final_url") or u) if u else ""
    business_site = host.endswith("business.site")
    if host.endswith("digitalone.site") and status == "error_page" or business_site:
        status = "dead_domain"
    if status not in WORKING + ("not_checkable", "under_construction", "unreachable"):
        if r.get("possible"):
            status, u, a = "unconfirmed", r["possible"], {}
        elif r.get("operator_site") and status == "none":
            status, u, a = "operator_site", r["operator_site"], {}
    working = status in WORKING
    verify, issues, mobile, design = [], [], None, None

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
        if business_site:
            reasons = ["Frühere Gratis-Website von Google (business.site): von Google abgeschaltet"]
        if status == "not_checkable" and a.get("why"):
            reasons = [a["why"]]

    if status in ("none", "dead_domain") and r.get("maybe_site"):
        verify.append(f"Domain {r['maybe_site']} gibt es, sie liess sich nicht prüfen: evtl. die Website dieses Betriebs")

    # contact: map data first, then what the business itself publishes on its website
    src = r.get("src", {})
    origin = lambda k: {"overture": "overture"}.get(src.get(k), "openstreetmap") if r[k] else None
    email, phone = r["email"], r["phone"]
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
    if ov.get("status") == "permanently_closed":
        verify.append("Eine Quelle meldet «dauerhaft geschlossen», die andere führt den Betrieb weiter")
    reg = r.get("register") or {}
    by_name = reg.get("match", "").startswith("name")
    if reg.get("liquidation"):
        verify.append("Eine Firma gleicher Branche an dieser Adresse ist in Liquidation: Betrieb geschlossen oder neuer Betreiber?")
    if r.get("register_missing"):
        verify.append("Firma steht unter diesem Namen nicht im Handelsregister des Kantons: umbenannt, weggezogen oder gelöscht" +
                      (f". An dieser Adresse eingetragen: {reg['name']}" if reg else ""))
    # points for signs that the business is alive today
    alive = (3 if working and belongs(r, a, u) else 2 if working else 0) + (3 if by_name else 0) + \
        (1 if reg.get("match") == "address_and_trade" and not reg["liquidation"] and not r.get("register_missing") else 0) + \
        (2 if edited >= f"{TODAY.year - 1}" else 1 if edited >= f"{TODAY.year - 4}" else 0) + \
        (1 if ov else 0) + (1 if ov and r["osm"] else 0) - (1 if gone else 0) - \
        (2 if reg.get("liquidation") or r.get("register_missing") else 0)
    confidence = "high" if alive >= 3 else "medium" if alive == 2 else "low"
    if confidence == "low":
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
    score = max(0, min(100, round(score)))
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 50 else "D" if score >= 30 else "E"

    if r.get("lost_domain") and not working:
        reasons.append(f"Auf {r['lost_domain']} (vermutlich die frühere Adresse) läuft heute ein Online-Casino")

    f = a.get("features") or {}
    yes = lambda k: (bool(f[k]) if k in f else None) if working else None
    rating = a.get("own_rating") if working else None
    return {
        "id": None, "name": r["name"], "category": r["category"], "category_de": LABEL.get(r["category"], r["category"].replace("_", " ").capitalize()),
        "category_group": r["group"],
        "address": {"street": r["street"], "postcode": r["postcode"], "city": r["locality"], "municipality": r["municipality"],
                    "canton": r["canton"], "lat": r["lat"], "lon": r["lon"],
                    "street_source": "nearest_official_address" if r.get("street_guessed") else "listed"},
        "city_population": r["population"],
        "contact": {"has_phone": bool(phone), "phone": phone, "phone_source": phone_src,
                    "has_email": bool(email), "email": email, "email_source": email_src},
        "website": {
            "has_website": True if working or status == "not_checkable" else None if status in ("unreachable", "unconfirmed") else False,
            "url": (a.get("final_url") if working else None) or u, "status": status,
            "found_via": None if not u else "own_search" if u in r.get("guessed", []) + [r.get("possible"), r.get("operator_site")] else
                         "openstreetmap" if u == r["website"] and r["osm"] else "overture",
            "mobile_friendly": mobile, "https": a.get("https") if working else None, "design": design if working else None,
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
    }, None


GUIDE = {
    "city_population": "Einwohner der politischen Gemeinde (amtlich, swisstopo)",
    "website.status": {
        "none": "keine Website gefunden", "ok": "funktioniert, zeitgemäss", "dated": "in die Jahre gekommen",
        "outdated": "klar veraltet", "dead_domain": "eingetragene Adresse existiert nicht mehr",
        "hijacked": "Domain von Fremden übernommen", "suspended": "Domain gesperrt", "parked": "Domain nur geparkt",
        "error_page": "nur Fehlermeldung", "empty": "leere Seite", "under_construction": "Baustellen-Seite",
        "placeholder": "automatische Kurzseite eines Verzeichnisses", "social_only": "nur Social Media",
        "directory_only": "nur Eintrag auf fremdem Portal", "unreachable": "nicht erreichbar, evtl. vorübergehend",
        "unconfirmed": "Domain passt genau zum Namen, liess sich aber nicht prüfen",
        "operator_site": "keine eigene Website, url zeigt auf den dahinterstehenden Betrieb",
        "not_checkable": "Seite erlaubt keine automatische Prüfung"},
    "website.design": "Sichtprüfung eines Screenshots: ok / dated (nicht mehr zeitgemäss) / poor (stark veraltet)",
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


def export(canton, limit=None):
    rows, rev = json.loads(stage(canton).read_text()), review(canton)
    v = verdicts(sorted({u for r in rows for u in listed(r)}))
    by_host = {}
    for f in (DATA / "render").glob("*.json"):  # the same site under another address (http, www, subpage)
        if not f.name.startswith("list") and rev["design"].get(f.stem):
            by_host.setdefault(host_of(json.loads(f.read_text())["url"]), rev["design"][f.stem])
    region = collections.Counter(r["phone"][:6] for r in rows if r["phone"]).most_common(1)[0][0]
    domains = sorted({r["email"].split("@")[1] for r in rows if r["email"]})
    with cf.ThreadPoolExecutor(16) as ex:
        dead_mail = {d for d, ok in zip(domains, ex.map(mail_works, domains)) if ok is False}
    print(len(domains), "mail domains,", len(dead_mail), "dead:", sorted(dead_mail))
    leads, dropped = [], collections.Counter()
    for r in rows:
        x, why = lead(r, v, rev, by_host, region, dead_mail)
        if x:
            leads.append(x)
        else:
            dropped["closed or moved according to own website"] += 1
    leads.sort(key=lambda x: (-x["improvement"]["score"], {"high": 0, "medium": 1, "low": 2}[x["confidence"]], x["name"]))
    n = len(leads)
    leads = one_per_customer(leads)
    dropped["second entry of the same customer"] = n - len(leads)
    total = len(leads)
    leads = leads[:limit]
    for i, x in enumerate(leads, 1):
        x["id"] = f"{canton}-{i:04d}"
    count = lambda f: dict(collections.Counter(f(x) for x in leads).most_common())
    out = {
        "meta": {
            "title": f"Kleine lokale Betriebe im Kanton {canton}, sortiert nach Website-Bedarf",
            "created": TODAY.isoformat(), "businesses_in_file": len(leads), "businesses_found_in_canton": total,
            "summary": {
                "by_grade": dict(sorted(count(lambda x: x["improvement"]["grade"]).items())),
                "by_website_status": count(lambda x: x["website"]["status"]),
                "by_category_group": count(lambda x: x["category_group"]),
                "with_phone": sum(x["contact"]["has_phone"] for x in leads),
                "with_email": sum(x["contact"]["has_email"] for x in leads),
                "with_working_website": sum(x["website"]["has_website"] is True for x in leads)},
            "field_guide": GUIDE,
            "limitations": [
                "Google-Daten fehlen: reviews ist fast überall null und google_maps.listed überall null. Google verbietet "
                "das automatische Auslesen von Google Maps; es braucht dafür die offizielle Places-API mit eigenem Schlüssel.",
                "«Keine Website gefunden» heisst: weder in den Quellen eingetragen noch über naheliegende Domainnamen gefunden.",
                "Betriebe können inzwischen geschlossen oder umgezogen sein, siehe verify_first und confidence."],
            "sources": [
                {"name": "OpenStreetMap", "licence": "ODbL 1.0", "attribution": "© OpenStreetMap-Mitwirkende"},
                {"name": "Overture Maps Places 2026-12-16", "licence": "CDLA-Permissive-2.0 (Foursquare-Anteil: Apache-2.0)"},
                {"name": "swisstopo: Gemeindegrenzen, Einwohner, amtliches Gebäudeadressverzeichnis", "licence": "OGD, Quellenangabe"},
                {"name": "Handelsregister (Zefix, Bundesamt für Justiz) über LINDAS", "licence": "offene Bundesdaten, Quellenangabe"},
                {"name": "Websites der Betriebe", "note": "eigene Prüfung, robots.txt beachtet"}]},
        "businesses": leads}
    f = DATA / f"leads_{canton}_{len(leads)}.json"
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f, f"{f.stat().st_size / 1e6:.1f} MB", "| gefunden:", total, dict(dropped))
    print(json.dumps(out["meta"]["summary"], ensure_ascii=False))
    return out
