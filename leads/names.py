"""Words of a business name and the domain names that are usually built from them (German, French, Italian)."""
import re

from normalize import ascii_fold

LEGAL = set("gmbh ag sa sarl sagl kg klg gmbhcokg co cie snc inh ltd llc srl".split())
TITLE = set("dr med dent vet prof dipl fmh frau herr mag phil lic eidg dottor dott docteur".split())
ARTICLE = set("und and et e the der die das dem den le la les l il lo i gli los el de du des d di del della dei degli dello "
              "dell da dal al alla alle ai agli allo all au aux a en in im am zum zur zu bei beim an auf vom von by chez".split())

# one source drops the dots: "Restaurant Baren", "Backerei". Only words that mean nothing else without them.
DOTS = {w.translate(str.maketrans("äöü", "aou")): w for w in (
    "bäckerei sanitär bären stübli haarstübli jägerstübli möbel rössli löwen homöopathie spezialitäten getränke bodenbeläge söhne büro "
    "zahnärzte tierärzte wäscherei lädeli hoflädeli kinderkleiderbörse schlössli schlüssel kieferorthopädie körper hütte sennhütte höfli "
    "alpenrösli gärtnerei gemüse mühle mühlebach gästehaus chäsi käse käserei früchte kindertagesstätte prävention jägerhof hüsli "
    "schönheit ästhetik osteuropäische geschäft kräuter häuser schützen brücke grütli kägi bühler lüthi wüthrich hürlimann stöckli "
    "bütikofer flückiger schläpfer brändli rüegg rüegger fässler schärer käppeli").split()}


def umlauts(name):
    """Give a German name back its dots, keeping capitals as they are."""
    def dotted(m):
        w = DOTS.get(m[0].lower())
        return m[0] if not w else w.upper() if m[0].isupper() else w.capitalize() if m[0][0].isupper() else w
    return re.sub(r"[A-Za-zÀ-ÿ]+", dotted, name)


# trade words per language, most usual first; also what may stand in front of a name in the domain
TRADE = {
    "de": {
        "restaurant": "restaurant gasthaus gasthof hotel", "cafe": "cafe restaurant", "bar": "bar", "pub": "pub",
        "fast_food": "restaurant", "hairdresser": "coiffure coiffeur salon", "beauty": "kosmetik beauty",
        "bakery": "baeckerei beck", "butcher": "metzgerei", "florist": "blumen", "doctors": "praxis dr arztpraxis",
        "dentist": "zahnarzt zahnarztpraxis praxis dr", "veterinary": "tierarzt tierarztpraxis", "pharmacy": "apotheke",
        "chemist": "drogerie", "physiotherapist": "physio physiotherapie", "car_repair": "garage", "car": "garage auto",
        "bicycle": "velo bike", "hotel": "hotel restaurant", "guest_house": "gasthaus hotel", "massage": "massage",
        "tailor": "schneiderei", "carpenter": "schreinerei", "painter": "maler", "plumber": "sanitaer",
        "electrician": "elektro", "optician": "optik", "farm": "hofladen hof", "clothes": "mode boutique", "shoes": "schuhe",
        "jewelry": "goldschmied", "gardener": "gartenbau", "winery": "weingut", "photographer": "foto",
        "driving_school": "fahrschule", "fitness_centre": "yoga fitness", "alternative": "praxis", "cheese": "kaeserei",
        "childcare": "kita", "podiatrist": "podologie", "travel_agency": "reisen", "roofer": "dach"},
    "fr": {
        "restaurant": "restaurant auberge cafe", "cafe": "cafe restaurant", "bar": "bar", "pub": "pub",
        "fast_food": "restaurant", "hairdresser": "coiffure salon", "beauty": "institut", "bakery": "boulangerie",
        "butcher": "boucherie", "florist": "fleurs", "doctors": "cabinet dr", "dentist": "dentiste cabinetdentaire dr",
        "veterinary": "veterinaire", "pharmacy": "pharmacie", "chemist": "droguerie", "physiotherapist": "physio",
        "car_repair": "garage carrosserie", "car": "garage", "bicycle": "cycles", "hotel": "hotel", "guest_house": "bnb",
        "massage": "massage", "tailor": "couture", "carpenter": "menuiserie", "painter": "peinture",
        "plumber": "sanitaire", "electrician": "electricite", "optician": "optique", "farm": "ferme domaine",
        "clothes": "boutique", "shoes": "chaussures", "jewelry": "bijouterie", "winery": "cave domaine caves",
        "gardener": "paysagiste", "photographer": "photo", "driving_school": "autoecole", "cheese": "fromagerie laiterie",
        "dairy": "laiterie", "books": "librairie", "fitness_centre": "yoga", "childcare": "creche", "podiatrist": "podologie"},
    "it": {
        "restaurant": "ristorante osteria grotto", "cafe": "bar caffe ristorante", "bar": "bar", "pub": "pub",
        "fast_food": "ristorante pizzeria", "hairdresser": "parrucchiere salone", "beauty": "estetica",
        "bakery": "panetteria pasticceria", "butcher": "macelleria", "florist": "fiori", "doctors": "studiomedico dr",
        "dentist": "studiodentistico dentista dr", "veterinary": "veterinario", "pharmacy": "farmacia",
        "physiotherapist": "fisioterapia fisio", "car_repair": "garage carrozzeria", "car": "garage auto",
        "bicycle": "cicli bike", "hotel": "hotel albergo", "guest_house": "bnb hotel", "massage": "massaggi",
        "tailor": "sartoria", "carpenter": "falegnameria", "painter": "pittura", "plumber": "sanitari",
        "electrician": "elettro", "optician": "ottica", "farm": "agriturismo", "clothes": "boutique",
        "jewelry": "gioielleria", "winery": "cantina vini", "gardener": "giardini", "childcare": "nido"},
}
GENERIC = set((
    "restaurant gasthaus gasthof cafe bar pub coiffure coiffeur salon hair kosmetik beauty baeckerei konditorei metzgerei "
    "blumen praxis zahnarzt zahnarztpraxis zahnaerzte arztpraxis tierarzt tierarztpraxis apotheke drogerie physio "
    "physiotherapie garage auto autos velo bike hotel massage schneiderei schreinerei maler malergeschaeft sanitaer elektro "
    "optik hofladen hof boutique mode schuhe pizzeria pizza kebab kebap doener imbiss take away takeaway bistro shop store laden "
    "studio center zentrum nails nail thai asia food haus kita kinderkrippe bibliothek galerie sport fitness yoga atelier "
    "design art wine wein weine weingut kiosk markt dorf stadt zug swiss schweiz suisse svizzera switzerland gartenbau "
    "carrosserie fahrschule goldschmied barbershop barber lounge grill house service services team wellness spa "
    # French
    "auberge hostellerie brasserie pinte buvette tea room tearoom boulangerie patisserie confiserie boucherie charcuterie "
    "fromagerie laiterie fleurs fleuriste cabinet medical dentaire dentiste veterinaire pharmacie droguerie "
    "physiotherapie carrosserie cycles velos motos institut esthetique beaute onglerie barbier couture "
    "menuiserie charpente peinture sanitaire chauffage electricite optique ferme domaine cave caves chaussures bijouterie "
    "horlogerie librairie papeterie jouets meubles epicerie alimentation garderie creche bibliotheque musee ecole "
    "danse centre gare place village ville traiteur "
    # Italian
    "ristorante osteria grotto trattoria albergo caffe snack parrucchiere parrucchieri salone barbiere estetica panetteria "
    "pasticceria macelleria gelateria fiori fiorista medico dentistico dentista veterinario farmacia fisioterapia "
    "carrozzeria cicli moto sartoria falegnameria pittura elettricita ottica agriturismo azienda agricola cantina vini "
    "calzature gioielleria orologeria libreria cartoleria giocattoli mobili alimentari asilo nido biblioteca museo galleria "
    "scuola danza centro stazione piazza paese "
    # trades that stand next to the name of the owner
    "holzbau zimmerei innenausbau bedachungen spenglerei haustechnik heizung heizungen reinigung reinigungen gipser gipsergeschaeft malerei "
    "bodenbelaege plattenbelaege parkett gaertnerei gartenpflege gartengestaltung paysagiste carrelage kaminfeger schlosserei metallbau "
    "automobile automobiles cars car autocenter pneu pneuhaus autospritzwerk spritzwerk werkstatt bikes naehatelier moebel uhren schmuck "
    "goldschmiede computer foto fotos fotografie fotograf photo photos photography photographie photographe fotografia fotografo "
    "therapie naturheilpraxis naturheilkunde gesundheitspraxis massagepraxis massagen massages podologie fusspflege kinesiologie "
    "osteopathie osteopathe osteopatia akupunktur acupuncture homoeopathie shiatsu ergotherapie hypnose craniosacral tcm coaching "
    "psychotherapie logopaedie hausarztpraxis kleintierpraxis dental dentale sante cosmetics cosmetic kosmetikstudio nagelstudio "
    "coiffeursalon hairstyle hairstyling hairstylist tattoo piercing hundesalon hundeschule pilates gym crossfit "
    "camping garni pension landgasthof berggasthaus berghaus bergrestaurant beizli kafi coffee sushi bistrot creperie catering metzg beck "
    "kaeserei brauerei getraenke vins weinbau biohof hoflaedeli dorfladen laedeli kiosque brocki reisen travel "
    "museum ortsmuseum gemeindebibliothek musikschule spielgruppe kindertagesstaette kino music musik").split())


def split(name):
    return [x for x in re.split(r"[^a-z0-9]+", ascii_fold(re.sub(r"['’`´]", " ", name))) if x]


def parts(b):
    """Building blocks of the domain names a business could have."""
    lang = b.get("lang") or "de"
    raw = re.split(r"[|/(]| [-–] ", b["name"])[0]
    raw = re.sub(r"&|\+", {"de": " und ", "fr": " et ", "it": " e "}[lang], raw)
    if lang != "de":  # Fürst -> furst
        raw = raw.replace("ü", "u").replace("ö", "o").replace("ä", "a")
    a = [x for x in split(raw) if x not in LEGAL]
    a = [x for x in a if x not in TITLE] or a
    towns = list(dict.fromkeys("".join(split(re.split(r"[(/,]", x)[0])) for x in (b["locality"], b["municipality"]) if x))
    short = list(dict.fromkeys(split(re.split(r"[(/,]", x)[0].replace("St. ", "St"))[0] for x in (b["locality"], b["municipality"]) if x and split(x)))
    w = [x for x in a if x not in ARTICLE] or a
    town_words = set(towns) | set(short)
    c = [x for x in w if x not in GENERIC and x not in town_words] or w
    g = [x for x in w if x in GENERIC]
    pre = [p for p in TRADE[lang].get(b["category"], "").split() if p not in a]
    dom = re.search(r"\b([a-z0-9][a-z0-9\-]+\.(?:ch|com|net|swiss))\b", ascii_fold(b["name"]))
    return {"a": a, "w": w, "c": c, "g": g, "t": [t for t in dict.fromkeys(short + towns) if t not in a][:2], "p": pre,
            "dom": dom.group(1) if dom else None, "lang": lang}


def j(*words):
    """Joined and with hyphens."""
    w = [x for x in words if x]
    return ("".join(w) + ".ch", "-".join(w) + ".ch") if w else ()


def one_hyphen(w, at):
    """grandhotel-sonne.ch, grand-hotelsonne.ch"""
    return ("".join(w[:at]) + "-" + "".join(w[at:]) + ".ch",) if len(w) > 2 else ()


PATTERNS = {
    "dom": lambda p: (p["dom"],) if p["dom"] else (),
    "a": lambda p: j(*p["a"])[:1], "a-": lambda p: j(*p["a"])[1:],
    "w": lambda p: j(*p["w"])[:1], "w-": lambda p: j(*p["w"])[1:],
    "c": lambda p: j(*p["c"])[:1], "c-": lambda p: j(*p["c"])[1:],
    "p+a": lambda p: j(*p["p"][:1], *p["a"])[:1], "p+a-": lambda p: j(*p["p"][:1], *p["a"])[1:],
    "p2+a": lambda p: j(p["p"][1], *p["a"]) if len(p["p"]) > 1 else (),
    "p3+a": lambda p: j(p["p"][2], *p["a"]) if len(p["p"]) > 2 else (),
    "p+c": lambda p: j(*p["p"][:1], *p["c"])[:1] if p["c"] != p["a"] else (),
    "p+c-": lambda p: j(*p["p"][:1], *p["c"])[1:] if p["c"] != p["a"] else (),
    "c+p": lambda p: j(*p["c"], *p["p"][:1])[:1] if p["p"] else (), "c+p-": lambda p: j(*p["c"], *p["p"][:1])[1:] if p["p"] else (),
    "g+c": lambda p: j(*p["g"][:1], *p["c"])[:1] if p["g"] else (), "g+c-": lambda p: j(*p["g"][:1], *p["c"])[1:] if p["g"] else (),
    "g2+c": lambda p: j(p["g"][1], *p["c"]) if len(p["g"]) > 1 else (),
    "c+g": lambda p: j(*p["c"], *p["g"][:1])[:1] if p["g"] else (), "c+g-": lambda p: j(*p["c"], *p["g"][:1])[1:] if p["g"] else (),
    "a+t": lambda p: j(*p["a"], *p["t"][:1])[:1] if p["t"] else (), "a+t-": lambda p: j(*p["a"], *p["t"][:1])[1:] if p["t"] else (),
    "w+t": lambda p: j(*p["w"], *p["t"][:1])[:1] if p["t"] else (), "w+t-": lambda p: j(*p["w"], *p["t"][:1])[1:] if p["t"] else (),
    "aj-t": lambda p: ("".join(p["a"]) + "-" + p["t"][0] + ".ch",) if p["t"] else (),
    "c+t": lambda p: j(*p["c"], *p["t"][:1])[:1] if p["t"] else (), "c+t-": lambda p: j(*p["c"], *p["t"][:1])[1:] if p["t"] else (),
    "a+t2": lambda p: j(*p["a"], p["t"][1]) if len(p["t"]) > 1 else (),
    "p+t": lambda p: j(p["p"][0], p["t"][0]) if p["p"] and p["t"] else (),
    "g+t": lambda p: j(p["g"][0], p["t"][0]) if p["g"] and p["t"] else (),
    "a2": lambda p: j(*p["a"][:2])[:1] if len(p["a"]) > 2 else (), "a2-": lambda p: j(*p["a"][:2])[1:] if len(p["a"]) > 2 else (),
    "w2": lambda p: j(*p["w"][:2])[:1] if len(p["w"]) > 2 else (), "w2-": lambda p: j(*p["w"][:2])[1:] if len(p["w"]) > 2 else (),
    "w3": lambda p: j(*p["w"][:3]) if len(p["w"]) > 3 else (), "a3": lambda p: j(*p["a"][:3]) if len(p["a"]) > 3 else (),
    "c1": lambda p: j(p["c"][0])[:1] if len(p["c"]) > 1 else (), "c-1": lambda p: j(p["c"][-1])[:1] if len(p["c"]) > 1 else (),
    "p+c-1": lambda p: j(p["p"][0], p["c"][-1]) if len(p["c"]) > 1 and p["p"] else (),
    "c1+g": lambda p: j(p["c"][0], p["g"][0]) if len(p["c"]) > 1 and p["g"] else (),
    "g+c1": lambda p: j(p["g"][0], p["c"][0]) if len(p["c"]) > 1 and p["g"] else (),
    "g+c-1": lambda p: j(p["g"][0], p["c"][-1]) if len(p["c"]) > 1 and p["g"] else (),
    "c-1+g": lambda p: j(p["c"][-1], p["g"][0]) if len(p["c"]) > 1 and p["g"] else (),
    "c1+t": lambda p: j(p["c"][0], p["t"][0]) if len(p["c"]) > 1 and p["t"] else (),
    "turn": lambda p: j(*p["c"][::-1]) if len(p["c"]) == 2 else (),
    "last2": lambda p: j(*p["w"][-2:]) if len(p["w"]) > 2 else (),
    "w1-w": lambda p: one_hyphen(p["w"], 1), "w-w1": lambda p: one_hyphen(p["w"], -1),
    "c1-c": lambda p: one_hyphen(p["c"], 1) + one_hyphen(p["c"], -1),
    "a1-a": lambda p: one_hyphen(p["a"], 1), "a-a1": lambda p: one_hyphen(p["a"], -1),
    "abc": lambda p: ("".join(x[0] for x in p["a"]) + ".ch",) if len(p["a"]) > 3 else (),
    "ab+last": lambda p: j("".join(x[0] for x in p["w"][:-1]), p["w"][-1]) if len(p["w"]) > 2 else (),
    "w-.com": lambda p: ("-".join(p["w"]) + ".com",) if len(p["w"]) > 1 else (),
    "c-.com": lambda p: ("-".join(p["c"]) + ".com",) if len(p["c"]) > 1 else (),
    "a.com": lambda p: ("".join(p["a"]) + ".com",), "a-.com": lambda p: ("-".join(p["a"]) + ".com",) if len(p["a"]) > 1 else (),
    "c.com": lambda p: ("".join(p["c"]) + ".com",), "w.com": lambda p: ("".join(p["w"]) + ".com",),
    "a+t.com": lambda p: ("".join(p["a"] + p["t"][:1]) + ".com",) if p["t"] else (),
    "a.swiss": lambda p: ("".join(p["a"]) + ".swiss",), "a.net": lambda p: ("".join(p["a"]) + ".net",),
    "p+a.com": lambda p: ("".join(p["p"][:1] + p["a"]) + ".com",) if p["p"] else (),
    "a-sa": lambda p: ("".join(p["a"]) + ("ag" if p["lang"] == "de" else "sa") + ".ch",),
    "a-gmbh": lambda p: ("".join(p["a"]) + ("gmbh" if p["lang"] == "de" else "sarl" if p["lang"] == "fr" else "sagl") + ".ch",),
}

# Most productive patterns first, learned from 15'700 Swiss businesses whose website is known. They find about 65 % of those
# websites in German and 60 % in French and Italian speaking Switzerland; every further pattern adds next to nothing.
ORDER = {
    "de": "dom w- a c- w2 c1 w2- c c-1 a- c+t- a2 a2- a.com w-w1 last2 g2+c g+c- w g+c-1 w1-w c+g- w+t- g+c1 c1+g p+c- g+c a3 "
          "abc w-.com c+t c1+t p+t p+c-1 turn c+g c+p- c.com c-1+g c1-c",
    "fr": "dom a a- c w2 w2- a.com c- c1 w- c-1 w a3 a2 a2- g+c-1 last2 a1-a a-a1 g2+c g+c g+c- a+t a-.com c.com ab+last p+c- "
          "c+p- c+t- p+t c1+g aj-t c1+t turn c1-c abc",
    "it": "dom a w2 c c1 a.com a- g+c c-1 a2 g2+c last2 w2- a3 c- a2- w.com g+c-1 w+t c-.com p+a c.com c+t p+c turn abc w-w1 "
          "a+t.com a1-a c+g p+c-1 p+t a-sa c+t- c1-c",
}


def domains(b, limit=30):
    p, out = parts(b), []
    for k in ORDER[p["lang"]].split():
        for d in PATTERNS[k](p):
            stem = d.rsplit(".", 1)[0]
            alone = stem in GENERIC or stem in p["t"] or stem in TITLE or stem in ARTICLE
            if 3 < len(stem) < 45 and not alone and d not in out:
                out.append(d)
    return out[:limit]
