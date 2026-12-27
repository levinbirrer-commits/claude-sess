"""Judge a fetched website: does it work, how outdated is it, what does it offer, how can one contact the business."""
import datetime as dt
import json
import re
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

from lxml import html as LH

from normalize import SOCIAL, clean_email, clean_phone, host_of

YEAR = dt.date.today().year

PARKED = re.compile(
    r"(domain (is|ist|steht) (for sale|zu verkaufen|zum verkauf)|buy this domain|diese domain (ist|wurde|steht)|"
    r"domain parking|parked (domain|free)|this domain (is|has)|wurde (erfolgreich )?registriert|"
    r"connectyourdomain error|seite nicht verfügbar|^\s*www\.just-eat\.ch\s*$|"
    r"site temporarily unavailable|welcome to nginx|apache2? (ubuntu |debian )?default page|it works!|index of /|"
    r"site not (found|published)|web server.s default page|there is no web site at this address|domain reserviert|"
    r"site temporarily closed|website (is )?(expired|offline|deaktiviert)|keine website|no website|"
    r"domain-auktion|nicsell|hugedomains|afternic|domain (jetzt )?(kaufen|erwerben|verfügbar)|"
    r"(nom de )?domaine (est |a été |n.est )?(pas )?(encore )?(à vendre|réservé|enregistré|configuré|expiré|en vente)|"
    r"site (web )?n.est pas (encore )?(disponible|en ligne|configuré)|aucun site|"
    r"dominio (è )?(stato )?(in vendita|registrato|scaduto|parcheggiato)|sito non (disponibile|trovato|configurato)|"
    r"domain nicht eingerichtet|server nicht konfiguriert|domain zu verkaufen|dieser domainname|domain name is for sale|"
    r"ce nom de domaine|questo dominio|^\s*trimell space|this site can.t be reached|website not found|hosting (default|standard) page|plesk|cpanel)", re.I)
SUSPENDED = re.compile(r"(suspension page|domain has been suspended|account (has been )?suspended)", re.I)
BUILDING = re.compile(
    r"(hier entsteht (eine|die|unsere|demnächst|in kürze)|(website )?(is )?coming soon|under construction|im aufbau|"
    r"in bearbeitung|baustelle|^\s*maintenance\s*$|wartungsarbeiten|wartungsmodus|maintenance mode|under maintenance|"
    r"site (web |internet )?(est )?(actuellement |encore )?en (cours de )?(construction|maintenance|travaux|création|refonte|préparation)|"
    r"(site|page) (bientôt|prochainement) (disponible|en ligne)|bientôt en ligne|nouveau site (web |internet )?(bientôt|arrive|en préparation|en cours)|"
    r"sito (web |internet )?(è )?(attualmente |ancora )?in (fase di )?(costruzione|manutenzione|allestimento|aggiornamento|lavorazione)|"
    r"(presto|prossimamente) (online|disponibile)|torneremo (presto|online)|web(seite|site) (wird|ist) (gerade |aktuell |in )?(überarbeitet|erneuert|"
    r"überarbeitung|bald online)|homepage (befindet sich|ist) (noch )?im (um|auf)bau|neue (website|webseite|homepage) (folgt|in kürze|demnächst|ist bald))", re.I)

# the owner says goodbye on the homepage
GOODBYE = re.compile(
    r"(geschäftsaufgabe|betriebsaufgabe|geschäftsauflösung|(geschäft|laden|praxis|salon|betrieb|wir|restaurant)\b[^.]{0,60}(hat|haben) aufgehört|"
    r"(definitiv|endgültig|dauerhaft|für immer|permanently) (geschlossen|closed)|unsere türen [^.]{0,45}(zu schliessen|geschlossen)|"
    r"türen [^.]{0,30}(endgültig|für immer|definitiv)[^.]{0,20}(schliess|geschlossen)|(hat|haben) [^.]{0,30}(seine|ihre) türen geschlossen|"
    r"unser (shop|laden|geschäft|restaurant|lokal) ist geschlossen\s*[.!]|"
    r"praxis (bleibt|ist) (ab|seit)( dem)? \d+\. ?\w+( \d{4})? (definitiv )?geschlossen|"
    r"an (einen |eine |die |den )?neuen? (besitzer|inhaber|pächter|eigentümer)\w* übergeben|für sie da sein durften|"
    r"cess(ation|é) (d.|de |son |notre |nos |toute )?(activité|exploitation)|définitivement fermé|fermée? définitivement|"
    r"fermeture définitive|ferm(ons|erons|era|ent|eront|é) définitivement|"
    r"n.est plus en activité|cessat[ao] (l.|la |ogni |propria )*attività|chius[oa] definitivamente|definitivamente chius[oa]|"
    r"chiusura definitiva|(ha|hanno|abbiamo) chiuso (i battenti|definitivamente|l.attività)|cessazione (dell.)?attività|"
    r"verabschieden (wir )?uns von diesem standort|schliessen wir (nun )?unsere türen|danke für all die schönen jahre)", re.I)
FINAL = re.compile(r"definiti|définiti|endgültig|dauerhaft|für immer|permanent|aufgabe|auflösung|cess|chiusura|übergeben", re.I)
PAUSE = re.compile(r"\b(vom|du|dal) \d|ristruttur|rénovation|bis (und )?(mit|am|zum|\d)|ferien|feiertag|festtag|weihnacht|neujahr|pause|saison|vorübergehend|umbau|"
                   r"renovation|vacances|fêtes|travaux|temporaire|vacanze|ferie|festiv|stagion|temporane", re.I)
# expired domains are often bought by gambling sites that keep the good Google position of the old address
HIJACKED = re.compile(r"\b(online[- ]?casinos?|casinos? en ligne|casin[oò] online|live[- ]casino|casino[- ](bonus|spiele|login|schweiz)|"
                      r"freispiele|free spins|sportwetten|spielautomaten|slot gacor|situs (judi|slot)|togel|viagra|cialis|"
                      r"escort (girls|service)|bahis|kasyno|1xbet|crypto casino|paris sportifs|machines? à sous|casino en ligne|"
                      r"jeux de casino|siti? scommesse|casino non aams|scommesse online|giochi di slot|online slots?|betting sites?|"
                      r"wettanbieter|poker online|judi online|replica (watches|uhren)|payday loan|sex ?cam|porn(o|hub)?)\b", re.I)
# the server asks for a proof that a human is there: nothing can be said about the site behind it
ROBOT_CHECK = re.compile(r"(security check required|just a moment|checking your browser|bot verification|browser ?check|"
                         r"verifying (that )?you are|verify(ing)? you are (a )?human|we.re verifying your browser|sicherheitsprüfung|"
                         r"access to this page has been denied|one moment,? please|please wait while (we verify|your request)|"
                         r"security checkpoint|bitte aktiviere javascript und lade|v[ée]rification de s[ée]curit[ée]|bot protection)", re.I)

FREE_HOST = re.compile(r"\.(wixsite\.com|jimdofree\.com|jimdo\.com|jimdosite\.com|weebly\.com|webnode\.[a-z.]+|"
                       r"wordpress\.com|blogspot\.[a-z.]+|business\.site|square\.site|webador\.[a-z]+|site123\.me|"
                       r"mystrikingly\.com|yolasite\.com|repage\.[a-z]+|page4\.com|beepworld\.de|npage\.[a-z]+|"
                       r"godaddysites\.com|canva\.site|my\.canva\.site|netlify\.app|vercel\.app|github\.io|web\.app|"
                       r"e-monsite\.com|over-blog\.com|canalblog\.com|altervista\.org|free\.fr|wixstudio\.(io|com)|"
                       r"eatbu\.com|metro\.bar|metro\.biz|metro\.rest|bluewin\.ch|homepage\.t-online\.de)$|"
                       r"^sites\.google\.com$", re.I)

PLACEHOLDER = re.compile(r"\.(digitalone\.site|placeweb\.site|business\.site)$", re.I)

# pages about the business on somebody else's site: the business has no website of its own
DIRECTORY = re.compile(r"(^|\.)(local\.ch|search\.ch|tripadvisor\.[a-z.]+|yelp\.[a-z.]+|google\.[a-z.]+|goo\.gl|"
                       r"booking\.com|airbnb\.[a-z.]+|just-eat\.ch|eat\.ch|ubereats\.com|smood\.ch|treatwell\.ch|"
                       r"salonkee\.ch|lunchgate\.ch|gastrofuehrer\.ch|gaultmillau\.ch|falstaff\.com|myswitzerland\.com|"
                       r"zug-tourismus\.ch|zug4you\.ch|badi-info\.ch|doktor\.ch|onedoc\.ch|medicosearch\.ch|"
                       r"deindeal\.ch|h-rez\.com|hotelmix\.[a-z]+|moneyhouse\.ch|hotels\.com|expedia\.[a-z.]+|foursquare\.com|"
                       r"autoscout24\.ch|car4you\.ch|motoscout24\.ch|apotheke\.ch|popepoppa\.ch|booking\.localsearch\.ch|fresha\.com|"
                       r"calendly\.com|sumupbookings\.com|order\.store|sanasearch\.ch|emindex\.ch|emr\.ch|restaurants-geneve\.ch|"
                       r"thefork\.[a-z]+|camping\.info|belvilla\.[a-z]+|e-domizil\.ch|juragourmand\.ch|juratourisme\.ch|"
                       r"neuchateltourisme\.ch|ticino\.ch|zuerich\.(ch|com)|luzern\.com|bern\.com|basel\.com|geneve\.com|davos\.ch|"
                       r"gstaad\.ch|meiringen-hasliberg\.ch|lokalhelden\.ch|eventfrog\.ch|achatdor\.ch|ricardo\.ch|etsy\.com|"
                       r"sportsnow\.ch|studiobookr\.com|connect\.shore\.com|mylightspeed\.app|abnb\.me|trea\.tw|"
                       r"app\.matchspace-music\.ch|winmedio\.net|bibliotheken-zh\.ch|jimdo-ticket\.com|restaurantguru\.com|"
                       r"swissrestaurants\.ch|gastrosuisse\.ch|bienmanger\.ch|gaultmillau\.[a-z]+|michelin\.com|hotellerie-gastronomie\.ch|"
                       r"fribourgtourisme\.ch|fribourg\.ch|lausanne-tourisme\.ch|montreuxriviera\.com|valais\.ch|graubuenden\.ch|"
                       r"engadin\.(ch|com)|arosalenzerheide\.swiss|laax\.com|flims\.com|zermatt\.(ch|swiss)|saas-fee\.ch|verbier\.ch|"
                       r"grindelwald\.swiss|interlaken\.ch|jungfrauregion\.swiss|adelboden\.ch|lenk-simmental\.ch|engelberg\.ch|"
                       r"appenzell\.ch|toggenburg\.(ch|swiss)|heidiland\.com|schaffhauserland\.ch|thurgau-bodensee\.ch|"
                       r"mendrisiottoturismo\.ch|ascona-locarno\.com|luganoregion\.com|bellinzonaevalli\.ch|bellinzonese-altoticino\.ch|"
                       r"yverdonlesbainsregion\.ch|la-gruyere\.ch|jura-tourism\.com|jurabernois\.ch|biel-seeland\.ch|emmental\.ch|"
                       r"schwyz-tourismus\.ch|einsiedeln-tourismus\.ch|glarnerland\.ch|solothurn-city\.ch|baselland-tourismus\.ch|"
                       r"aargautourismus\.ch|seetaltourismus\.ch|uri\.info|uri\.swiss|obwalden-tourismus\.ch|nidwalden\.com|"
                       r"one\.localsearch\.ch|gemeinde-[a-z-]+\.ch|vomhof\.ch|hofsuche\.ch|bauernhof\.ch|osm\.org|openstreetmap\.org)$", re.I)

BOOKING = {
    "salonkee": "salonkee", "treatwell": "treatwell", "calendly": "calendly", "fresha": "fresha.com",
    "planity": "planity", "phorest": "phorest", "shore": "shore.com", "timify": "timify", "simplybook": "simplybook",
    "bookeo": "bookeo", "agenda.ch": "agenda.ch", "onedoc": "onedoc.ch", "medicosearch": "medicosearch",
    "deindoc": "deindoc", "calenso": "calenso", "easymonitoring": "easymonitoring", "lunchgate": "lunchgate",
    "foratable": "foratable", "opentable": "opentable", "thefork": "thefork", "lafourchette": "lafourchette",
    "resmio": "resmio", "quandoo": "quandoo", "aleno": "aleno", "formitable": "formitable", "zenchef": "zenchef",
    "gastronovi": "gastronovi", "tableonline": "tableonline", "localina": "localina", "simplebooking": "simplebooking",
    "booking engine": "secure-hotel-booking", "simplehotel": "simple-booking", "hotelspider": "hotel-spider",
    "bsport": "bsport", "eversports": "eversports", "mindbody": "mindbodyonline", "sportsnow": "sportsnow",
    "acuity": "acuityscheduling", "square": "squareup.com/appointments", "belbo": "belbo", "studiobookr": "studiobookr",
    "termin online": "termin-online", "samedi": "samedi.de", "doctolib": "doctolib", "etermin": "etermin.net",
    "reservations": "mytools.aleno", "wix bookings": "bookings.wixapps", "gettimely": "gettimely",
}
SHOP = {"shopify": "cdn.shopify", "woocommerce": "woocommerce", "wix stores": "wixstores", "shopware": "shopware",
        "prestashop": "prestashop", "magento": "mage/", "ecwid": "ecwid", "mystores": "mystore",
        "pepperbar": "pepperbar", "gloriafood": "gloriafood", "orderswift": "orderswift", "foodamigos": "foodamigos",
        "order online": "app.menu/order", "jimdo shop": "j-product"}
NEWSLETTER = ("mailchimp", "list-manage.com", "newsletter2go", "cleverreach", "sendinblue", "brevo", "klaviyo",
              "campaignmonitor", "mailpoet")
CHAT = ("tawk.to", "intercom", "crisp.chat", "tidio", "userlike", "livechatinc", "wa.me/", "api.whatsapp.com")

PLATFORM = (("Wix", rb"wixstatic\.com|x-wix"), ("Squarespace", rb"squarespace\.com"), ("Shopify", rb"cdn\.shopify"),
            ("Webflow", rb"webflow\.(com|io)"), ("Jimdo", rb"jimdo"), ("Weebly", rb"weebly"), ("Webnode", rb"webnode"),
            ("Framer", rb"framerusercontent"), ("WordPress", rb"/wp-(content|includes)/"), ("TYPO3", rb"typo3"),
            ("Joomla", rb"joomla|/media/jui/|com_content"), ("Drupal", rb"/sites/default/files|drupal"),
            ("Contao", rb"contao"), ("Localsearch", rb"localsearch|mywebsite-editor|websitebuilder\.local"),
            ("BaseKit", rb"basekit"))
OLD_TOOLS = re.compile(r"(frontpage|dreamweaver|golive|netobjects|iweb|adobe muse|web to date [1-9]\b|microsoft word|"
                       r"publisher|namo webeditor|homepage-baukasten|incomedia website x5 evolution (8|9|1[0-3])|"
                       r"joomla! 1\.|joomla! 2|typo3 [3-7]\.|drupal [4-7]|contao 2|data becker|zeta producer (8|9|1[0-2])|"
                       r"concrete5 - [5-7])", re.I)
COPY = re.compile(r"(?:©|\(c\)|copyright)[^0-9]{0,60}?((?:19|20)\d{2})(?:\s*(?:-|–|—|/|bis|to)\s*((?:19|20)\d{2}))?|"
                  r"((?:19|20)\d{2})\s*(?:-|–|—)?\s*((?:19|20)\d{2})?\s*(?:©|copyright)", re.I)
MAIL_TXT = re.compile(r"\b[a-z0-9][a-z0-9._%+\-]*@[a-z0-9.\-]+\.[a-z]{2,10}\b", re.I)


def decode(body, content_type):
    for pat, src in ((r"charset=([\w\-]+)", content_type or ""),
                     (r"charset=[\"']?([\w\-]+)", body[:3000].decode("latin-1"))):
        m = re.search(pat, src, re.I)
        if m:
            try:
                return body.decode(m.group(1), "replace"), m.group(1).lower()
            except LookupError:
                pass
    try:
        return body.decode("utf-8"), None
    except UnicodeDecodeError:
        return body.decode("cp1252", "replace"), None


def parse(text):
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)
    try:
        return LH.document_fromstring(text)
    except Exception:
        return None


def visible(doc):
    parts = []
    for el in doc.iter():
        if not isinstance(el.tag, str) or el.tag in ("script", "style", "noscript", "template", "svg", "head", "title"):
            if isinstance(el.tag, str) and el.tail:
                parts.append(el.tail)
            continue
        if el.text:
            parts.append(el.text)
        if el.tail:
            parts.append(el.tail)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def contacts(doc, text, own_host):
    mails, phones = [], []
    for a in doc.iter("a"):
        h = (a.get("href") or "").strip()
        if h.lower().startswith("mailto:"):
            m = clean_email(h[7:].split("?")[0].replace("%20", ""))
            if m:
                mails.append(m)
        elif h.lower().startswith("tel:"):
            p = clean_phone(h[4:].replace("%20", " "))
            if p:
                phones.append(p)
    mails += [m for m in (clean_email(x) for x in MAIL_TXT.findall(text)) if m]
    if not phones:
        phones = [p for p in (clean_phone(x) for x in
                              re.findall(r"(?:\+41|0041|\b0)[\s()/.\-0]*\d{2}[\s./\-]*\d{3}[\s./\-]*\d{2}[\s./\-]*\d{2}\b",
                                         text)) if p]
    bad = re.compile(r"(example|muster|sentry|wixpress|domain\.|@2x|\.png|\.jpg|yourname|test@)", re.I)
    mails = [m for m in dict.fromkeys(mails) if not bad.search(m)]
    own = [m for m in mails if m.split("@")[1].removeprefix("www.") in own_host or own_host.endswith(m.split("@")[1])]
    return (own or mails), list(dict.fromkeys(phones))


def analyze(d):
    """d: result of fetch_sites.load(). Returns the verdict as a flat dict."""
    r = {"checked": d["checked"], "final_url": d.get("final"), "http_status": d.get("status"), "https": d.get("https"),
         "issues": [], "score": None, "features": {}, "emails": [], "phones": [], "text": "", "title": None,
         "platform": None}
    host = host_of(d["url"])
    if d["outcome"] == "no_dns":
        return {**r, "status": "dead_domain"}
    if d["outcome"] == "robots":
        return {**r, "status": "not_checkable", "why": "robots.txt verbietet automatische Abrufe"}
    if d["outcome"] == "unreachable":
        return {**r, "status": "unreachable"}
    code = d["status"]
    body, headers = d["html"], d.get("headers", {})
    if code in (202, 401, 403, 405, 406, 409, 418, 429, 451) or "bitninja" in str(headers.get("server")).lower():
        return {**r, "status": "not_checkable", "why": f"Seite blockiert automatische Abrufe (HTTP {code})"}
    if code == 503 and body.startswith((b"upstream connect error", b"upstream request timeout")):
        return {**r, "status": "unreachable"}  # the answer came from our own way out, not from the site
    text, charset = decode(body, headers.get("content-type"))
    doc = parse(text) if body.strip() else None
    if code >= 400:
        say = (doc.findtext(".//title") or "") + " " + visible(doc)[:900] if doc is not None else ""
        if ROBOT_CHECK.search(say) or "verbindungsprüfung" in say.lower():
            return {**r, "status": "not_checkable", "why": "Seite verlangt eine Roboter-Prüfung"}
        return {**r, "status": "under_construction" if BUILDING.search(say) or "maintenance" in say.lower() else "error_page"}
    if doc is None:
        return {**r, "status": "empty"}
    low = body.lower()
    final = d["final"]
    fhost = host_of(final)
    r["title"] = (doc.findtext(".//title") or "").strip()[:150] or None
    txt = visible(doc)
    r["text"] = txt[:20000]
    words = len(txt.split())
    scripts = low.count(b"<script")
    spa = words < 60 and scripts >= 2 and len(body) > 1500
    frames = doc.xpath("//frameset|//frame")

    if d.get("contact_html"):
        ct, _ = decode(d["contact_html"], None)
        cdoc = parse(ct)
        ctext = visible(cdoc) if cdoc is not None else ""
    else:
        cdoc, ctext = None, ""
    r["emails"], r["phones"] = contacts(doc, txt, fhost)
    if cdoc is not None and (not r["emails"] or not r["phones"]):
        m2, p2 = contacts(cdoc, ctext, fhost)
        r["emails"], r["phones"] = r["emails"] or m2, r["phones"] or p2
    r["contact_text"] = ctext[:8000]

    if (PARKED.search(txt[:1500]) or PARKED.search(r["title"] or "")) and words < 150 or \
            re.search(rb"location\.href\s*=\s*[\"']/lander", low):
        return {**r, "status": "parked"}
    if words < 130 and ROBOT_CHECK.search((r["title"] or "") + " " + txt[:600]):
        return {**r, "status": "not_checkable", "why": "Seite verlangt eine Roboter-Prüfung"}
    if words < 25 and re.search(r"\b(404 not found|403 forbidden|page not found|seite nicht gefunden|page (introuvable|non trouvée)|"
                                r"pagina non trovata|internal server error)\b|^\s*not found\.?\s*$", txt, re.I):
        return {**r, "status": "error_page"}
    if SUSPENDED.search(r["title"] or "") or SUSPENDED.search(txt[:400]):
        return {**r, "status": "suspended"}
    if BUILDING.search(txt[:1500]) and words < 150 or BUILDING.search(r["title"] or ""):
        return {**r, "status": "under_construction"}
    if len(HIJACKED.findall((r["title"] or "") + " " + txt[:3000])) >= 2 and not any(p.startswith("+41") for p in r["phones"]):
        return {**r, "status": "hijacked", "emails": [], "phones": []}
    letters = [c for c in txt[:4000] if c.isalpha()]
    foreign = sum(1 for c in letters if "\u0400" <= c <= "\u052f" or "\u0600" <= c <= "\u06ff" or "\u0e00" <= c <= "\u0e7f" or
                  "\u3040" <= c <= "\u9fff" or "\uac00" <= c <= "\ud7af")
    r["foreign_script"] = len(letters) > 80 and foreign / len(letters) > 0.4
    for m in GOODBYE.finditer(txt[:6000]):
        if re.search(r"\b(dr|dre|docteure?|doctoresse|dott\w*)\b[^.]{0,40}$", txt[max(0, m.start() - 50):m.start()], re.I):
            continue  # one doctor of a group practice
        if FINAL.search(m.group(0)) or not PAUSE.search(txt[max(0, m.start() - 90):m.end() + 90]):
            r["goodbye"] = txt[max(0, m.start() - 80):m.end() + 60].strip()
            break
    if d["html"][:5] == b"%PDF-":
        return {**r, "status": "not_checkable", "why": "Der gelistete Link führt nur auf ein PDF"}
    app = scripts >= 1 and bool(r["title"])  # content is built by JavaScript, nothing to judge in the source
    if words < 5 and not spa and not app and not frames and not doc.xpath("//img|//iframe|//video"):
        return {**r, "status": "empty"}
    spa = spa or (words < 5 and app)

    # what the site offers
    s = low.decode("latin-1")
    hrefs = [a.get("href") or "" for a in doc.iter("a")]
    r["features"] = {
        "online_booking": next((n for n, p in BOOKING.items() if p in s), None)
                          or (True if re.search(r"(online[- ]?(termin|reserv|buch)|termin (online )?buchen|jetzt buchen|"
                                                r"tisch reservieren|book (now|online|a table)|réserver|réservation en ligne|rendez-vous en ligne|"
                                                r"prendre rendez-vous|prenota)", txt, re.I)
                              else False),
        "online_shop": next((n for n, p in SHOP.items() if p in s), None)
                       or bool(re.search(r"(warenkorb|add to cart|panier|carrello)", txt, re.I)),
        "contact_form": bool(doc.xpath("//form[.//textarea]")) or "wpcf7" in s or "wpforms" in s,
        "newsletter": any(n in s for n in NEWSLETTER) or bool(re.search(r"newsletter", txt, re.I)),
        "chat_or_whatsapp": any(n in s for n in CHAT),
        "google_map_embedded": bool(re.search(r"google\.[a-z.]+/maps|maps\.google|maps\.googleapis|goo\.gl/maps", s)),
        "structured_data": "application/ld+json" in s or "schema.org" in s,
        "analytics": bool(re.search(r"googletagmanager|google-analytics|gtag\(|matomo|plausible", s)),
        "languages": sorted({(x or "")[:2].lower() for x in doc.xpath("//link[@hreflang]/@hreflang")} - {"x-", ""}),
    }
    for h in hrefs:
        m = re.match(r"https?://(?:[a-z\-]+\.)?(facebook|instagram)\.com/(?!sharer|share|dialog|tr\b|p/|explore|plugins)"
                     r"([^/?#]+)", h, re.I)
        if m and m.group(2).lower() not in ("", "wix", "profile.php") and f"site_{m.group(1).lower()}" not in r:
            r[f"site_{m.group(1).lower()}"] = h.split("?")[0]
    for j in doc.xpath("//script[@type='application/ld+json']/text()"):
        m = re.search(r'"aggregateRating"\s*:\s*\{[^}]*\}', j)
        if m:
            v = re.search(r'"ratingValue"\s*:\s*"?(\d+(?:[.,]\d+)?)', m.group(0))
            c = re.search(r'"(?:reviewCount|ratingCount)"\s*:\s*"?(\d+)', m.group(0))
            if v and c:
                r["own_rating"] = {"value": float(v.group(1).replace(",", ".")), "count": int(c.group(1))}
    r["platform"] = next((n for n, p in PLATFORM if re.search(p, low)), None)
    r["words"] = words

    # signs of age, each with points; wording is meant for the person who contacts the business
    pts, issues = 0, []

    def hit(p, code_, msg):
        nonlocal pts
        pts += p
        issues.append({"code": code_, "text": msg, "pts": p})

    viewport = doc.xpath("//meta[translate(@name,'VIEWPORT','viewport')='viewport']")
    if not viewport and not frames:
        hit(35, "not_mobile", "Nicht für Handys optimiert")
    if d.get("https") is False:
        hit(30, "no_https", "Keine sichere Verbindung (Browser warnt vor der Seite)")
    elif d.get("only_works_as"):
        hit(12, "certificate_partly_broken", f"Zertifikatsfehler: funktioniert nur als {d['only_works_as']}")
    if frames:
        hit(45, "frames", "Mit Frames gebaut (Technik der 1990er)")
    if re.search(rb"\.swf|shockwave-flash", low):
        hit(25, "flash", "Verwendet Flash, das kein Browser mehr abspielt")
    old_tags = len(doc.xpath("//font|//center|//marquee|//blink")) + len(doc.xpath("//*[@bgcolor]"))
    if old_tags >= 3 and not viewport:  # site builders write such tags too, on perfectly modern pages
        hit(20, "old_html", "Veralteter HTML-Code")
    tables = [t for t in doc.xpath("//table") if t.xpath(".//table") or t.xpath(".//img") or t.xpath(".//td[@width]")]
    if len(tables) >= 2 and not viewport and not doc.xpath("//table//th"):
        hit(12, "table_layout", "Layout mit Tabellen statt moderner Gestaltung")
    head = text[:400].lower()
    if "xhtml 1.0" in head or "html 4.0" in head or "xhtml+rdfa" in head:
        hit(10, "old_doctype", "Alter HTML-Standard (vor 2014)")
    gens = " | ".join(doc.xpath("//meta[translate(@name,'GENRATO','genrato')='generator']/@content"))
    if OLD_TOOLS.search(gens):
        hit(18, "old_tool", f"Mit veraltetem Programm erstellt ({gens[:60]})")
    m = re.search(r"wordpress (\d+)\.(\d+)", gens, re.I)
    if m and int(m.group(1)) < 6:
        hit(12, "old_wordpress", f"Alte WordPress-Version {m.group(1)}.{m.group(2)}")
    m = re.search(r"jquery[-.](1\.\d+)", s) or re.search(r"jquery(?:\.min)?\.js\?ver=(1\.\d+)", s)
    if m:
        hit(8, "old_jquery", f"Alte Technik (jQuery {m.group(1)})")
    years = [int(y) for g in COPY.findall(txt) for y in g if y and 1995 <= int(y) <= YEAR + 1]
    if years:
        r["copyright_year"] = max(years)
        age = YEAR - max(years)
        if age >= 10:
            hit(25, "stale", f"Copyright-Jahr {max(years)}: seit Jahren nicht gepflegt")
        elif age >= 6:
            hit(18, "stale", f"Copyright-Jahr {max(years)}")
        elif age >= 3:
            hit(9, "stale", f"Copyright-Jahr {max(years)}")
    try:
        lm = parsedate_to_datetime(headers["last-modified"])
        r["last_modified"] = lm.date().isoformat()
        if YEAR - lm.year >= 6:
            hit(15, "old_file", f"Seite zuletzt {lm.year} geändert")
    except (KeyError, TypeError, ValueError):
        pass
    if FREE_HOST.search(fhost):
        hit(18, "free_address", f"Gratis-Adresse statt eigener Domain ({fhost})")
    if not spa:
        if not doc.xpath("//meta[translate(@name,'DESCRIPTION','description')='description']/@content"):
            hit(4, "no_description", "Keine Beschreibung für Google hinterlegt")
        if not r["title"] or r["title"].lower() in ("home", "startseite", "index", "welcome", "willkommen", "untitled", "accueil",
                                                       "bienvenue", "benvenuti", "homepage", "home page", "site", "website"):
            hit(6, "no_title", "Kein aussagekräftiger Seitentitel")
        if words < 60 and not frames:
            hit(8, "thin", "Kaum Inhalt auf der Startseite")
    if d.get("seconds", 0) > 5:
        hit(5, "slow", f"Lädt langsam ({d['seconds']:.0f} s)")
    if d.get("deep_link_status"):
        issues.append({"code": "listed_link_broken", "text": "Verlinkte Unterseite existiert nicht mehr", "pts": 0})
    r["issues"], r["score"] = issues, min(pts, 100)
    r["status"] = "outdated" if pts >= 40 else "dated" if pts >= 18 else "ok"
    if PLACEHOLDER.search(fhost):
        r["status"] = "placeholder"
    elif DIRECTORY.search(fhost) or DIRECTORY.search(host):
        r["status"] = "directory_only"
    elif SOCIAL.search(fhost):
        r["status"] = "social_only"
    return r
