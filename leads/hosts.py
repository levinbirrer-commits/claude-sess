"""Websites that lead somewhere else (domain traders, hosting companies, social networks, portals) or say nothing.

Kept apart from analyze.py, so that a new entry here works at once, without judging all stored pages again.
"""
import re

from analyze import DIRECTORY
from normalize import FREEMAIL as KNOWN_MAIL
from normalize import SOCIAL, host_of

# Providers of e-mail addresses (also for doctors, vets and the customers of regional networks): no hint at a website
FREEMAIL = KNOWN_MAIL | set(
    "hin.ch ifak-hin.ch hin.physio physio-hin.ch evs-hin.ch osteo-hin.ch chiro-hin.ch sso-hin.ch optom-hin.ch tcm-hin.ch "
    "svmed-hin.ch fsp-hin.ch svmed.ch ovan.ch gmail.ch hotmail.de hotmail.it windowslive.com outlook.fr outlook.it outlook.ch "
    "live.it live.ch live.com.pt ymail.com aol.com gmx.com gmx.at ik.me ikmail.com mail.com mail.ru yandex.ru yandex.com qq.com "
    "163.com duck.com t-online.de freenet.de solnet.ch prima.ch getimel.com sensemail.ch eblcom.ch kns.ch intergga.ch yetnet.ch "
    "spin.ch rsnweb.ch greenmail.ch nfh.ch hiob.ch quicknet.ch mails.ch websud.ch dplanet.ch ewanet.ch pop.agri.ch multisite.ch "
    "teleport.ch tele-flamatt.ch".split())

# The address of the business leads to a company that sells domains or hosting: the old website is gone.
SELLER = re.compile(r"(^|\.)(nicsell\.com|webmax\.ch|hugedomains\.com|dan\.com|sedo\.(com|de)|sedoparking\.com|afternic\.com|"
                    r"domainseller\.site|dp\.hoststar\.ch|expiredwixdomain\.com|buydomains\.com|domainmarket\.com|undeveloped\.com|"
                    r"parkingcrew\.net|bodis\.com|atom\.com|squadhelp\.com|efty\.com|above\.com|namebright\.com|dropcatch\.com|"
                    r"domaindiscount24\.com|nameshift\.com|parklogic\.com|domainnameshop\.com|catched\.com|suche\.ch|adomino\.com|"
                    r"top-domains\.ch|forsale\.godaddy\.com|dynadot\.com|fruits\.co|domaineasy\.com|expireddomains\.com|"
                    r"domainmarktplatz\.ch|perfectdomain\.com|domainist\.mypixieset\.com|namestar\.com|telepathy\.com|wn\.com|"
                    r"consumertestconnect\.com|beartson\.com|brandbucket\.com|namebrokers\.com|goldname\.com|okdomains\.com|venture\.com|"
                    r"domainscorporation\.com|registriert\.ch|paytotake\.com|roguefishmedia\.com|mediaoptions\.com|adscheaper\.com|"
                    # companies that collect the domain names of others
                    r"danielagrob\.de|geo-analyse\.ch|websiteagentur\.ch|capost\.com|lifealert\.com|dynamo\.com)$|"
                    r"^(hostpoint|hoststar|green|hosttech|cyon|metanet|novatrend|hostfactory|swizzonic|infomaniak|wix|jimdo|webnode|"
                    r"squarespace|godaddy|ionos|strato|one|register|ovh|ovhcloud|gandi|namecheap|localsearch)\.(ch|com|de|it|fr|net)$", re.I)
# Portals found later than the list in analyze.py
PORTAL = re.compile(r"(^|\.)(bizsite\.link|lomyu\.com|"
                    # groups, holidays, tourist offices
                    r"groups\.(swiss|ch)|gruppenhaus\.ch|rooms\.ch|agriturismo\.ch|magnificasa\.ch|naturfreunde\.ch|"
                    r"naturfreundehaeuser\.ch|simplebooking\.it|surselva\.info|graechen\.ch|nendaz\.ch|aletscharena\.ch|"
                    r"adelboden-lenk-kandersteg\.ch|mythenregion\.ch|museums\.ch|eventlokale\.ch|rogotravel\.com|swisshotel\.site|"
                    r"traveleto\.com|urlaub\.ch|boat\.ch|casa\.ch|law\.ch|"
                    # booking systems
                    r"my-booking-app\.com|bookings\.zenchef\.com|app\.flexybeauty\.com|beprobooking\.com|phorest\.com|ivof\.com|vip-agenda\.ch|agenda\.ch|"
                    r"schnellaberguet\.ch|"
                    # importers, brands and associations that list their members
                    r"(citroen|opel|peugeot|renault|toyota|hyundai|mazda|suzuki|ford|fiat|kia|nissan|honda|subaru|seat|skoda|volkswagen)\.ch|"
                    r"dealer\.porsche\.com|mehrmarken\.net|mobile\.de|garage\.ch|bauen\.ch|partner\.stopgo\.ch|carxpert\.ch|legarage\.ch|"
                    r"carrossierromand\.ch|rotpunkt-apotheken\.ch|"
                    r"botteghedelmondo\.ch|claro\.ch|agence\.clubmed\.fr|crossfit\.com|physioswiss\.ch|urdinkel\.ch|epicerieslocales\.ch|"
                    r"discogs\.com|wemakeit\.com|zip\.ch|"
                    # directories that have given up in the meantime
                    r"firmen24\.mobi|thefork\.rest|resthotel\.co|mykom\.ch|multimarque\.com|klara-visitenkarte\.ch)$", re.I)
# Pages of a few words that the server delivers as if everything were fine (the first match counts)
SHORT = [(status, re.compile(p, re.I)) for status, p in (
    ("not_checkable", r"incapsula|request has been denied|(enable|activate) (javascript and |the )?cookies|restricted access|"
                      r"verify (that )?you are (a )?human|are you a (human|robot)|security check|checking your browser"),
    ("error_page", r"fatal error|parse error|uncaught (exception|\w*error)|error thrown|too few arguments|database connection error|"
                   r"link to database|sqlstate|could not connect to mysql|establishing a database|webspace nicht erreichbar|server error|"
                   r"page not found|error has occurred|(deprecated|warning) ?: .{0,120} in /|\bon line \d+"),
    ("parked", r"default page|all you have to do now is upload|no content for this domain|placeholder for|iis windows server|"
               r"(auf|to) (ihrem|deinem|your) webspace|it works ?!|apache2? .{0,20}(default|server at)|^index of /|"
               r"domain .{0,60}(zu verkaufen|kaufen|for sale)|(kaufen|erwerben) sie .{0,20}domain|diese domain k[öo]nnen sie|"
               r"\bfor sales?\b|zu verkaufen|demn[äa]chst die internet-pr[äa]senz|account is available|dieser server|geparkt|parked|"
               r"just a mailserver|domain .{0,40}(reserviert|registriert|r[ée]serv[ée]|registered)|plesk|cpanel|simple sitebuil|"
               r"website verwalten: bei ihrer server|hostinger horizons|webmail ::|this domain|powered by .{0,20}hosting"),
    ("under_construction",
     r"(website|webseite|homepage|seite|webauftritt|internetauftritt|webpr[äa]senz|site|shop|sito|pagina|page).{0,60}"
     r"(im (um|auf)bau|in (auf|um)bau|in arbeit|(in|unter) bearbeitung|in [üu]berarbeitung|erscheint bald|bald verf[üu]gbar|"
     r"wird (\S+ ){0,5}([üu]berarbeitet|bearbeitet|aktualisiert|gewartet|erstellt|[üu]berholt|gestaltet|umgebaut)|"
     r"in der werkstatt|en construction|en cours de|en maintenance|in (maintenance|manutenzione|costruzione|allestimento|"
     r"preparazione)|se pr[ée]pare|se refait|(sera )?bient[ôo]t (disponible|en ligne)|undergoing maintenance|"
     r"offline for maintenance|under (construction|maintenance)|coming soon|will be available soon)|"
     r"hier entsteht|entsteht (hier|die|eine?)|[üu]berarbeiten .{0,30}(website|webseite|homepage|seite|webpr[äa]senz)|"
     r"neue (webseite|website|homepage) (erscheint|kommt|folgt|entsteht|wird)|coming soon|under construction|en construction|"
     r"in costruzione|unterhaltsarbeiten|wartungsarbeiten|wartungsmodus|maintenance (mode|page)|mode maintenance|"
     r"(scheduled|site) maintenance|in k[üu]rze (verf[üu]gbar|online)|demn[äa]chst (verf[üu]gbar|online|mehr)|"
     r"be back (soon|online)|pr[óo]ximamente|prossimamente (online|disponibile)|nouveau site|nuovo sito|im umbau|"
     r"en cours de (construction|relookage|r[ée]alisation|cr[ée]ation)|site (est )?en travaux|wenn.s mal fertig ist"),
    ("suspended", r"(website|webseite|homepage|seite|site|service|projekte?s?).{0,50}(abgelaufen|nicht mehr verf[üu]gbar|"
                  r"nicht verf[üu]gbar|nicht zur verf[üu]gung|abgeschalt|deaktiviert|nicht erreichbar|unavailable|not available|"
                  r"inaccessible|n.est plus (disponible|accessible)|indisponible|non disponibile|gesperrt|ist offline)|"
                  r"(site|website) (expired|suspended|disabled|offline|temporary closed)|account (has been )?suspended|"
                  r"nicht mehr online"))]
CLOSED = re.compile(r"\bden betrieb .{0,40}eingestellt|\bbetrieb (wurde|ist) eingestellt", re.I)
MAIL_ONLY = re.compile(r"[?&;]tr_uuid=|^https?://[^/]+/(webmail|roundcube)/?([?#]|$)", re.I)  # a domain trader's page, or nothing but a mailbox
GONE = ("dead_domain", "unreachable", "error_page", "parked", "suspended", "empty", "not_checkable")


# "Baustelle", "Wartungsarbeiten" or "coming soon" can simply be what a builder or a garage does, or next week's menu
WORD = r"(coming soon|im aufbau|in bearbeitung|baustelle\b|wartungsarbeiten|under construction|maintenance|in arbeit)"
SITE = r"(web ?site|webseite|homepage|\bseite\b|\bsite\b|internetseite|auftritt|pr[äa]senz|\bsito\b)"
NOTICE = re.compile(rf"{SITE}.{{0,70}}{WORD}|{WORD}.{{0,30}}{SITE}|^\W*{WORD}|(wegen|aufgrund|f[üu]hren .{{0,20}}) ?wartungsarbeiten|"
                    r"hier entsteht (eine|die|unsere|demn[äa]chst|in k[üu]rze)|get notified when|arbeiten .{0,60}(auftritt|website|webseite|homepage)|"
                    r"wartungsmodus|maintenance mode|under maintenance|\bsite (web |internet )?(est )?(actuellement |encore )?en |"
                    r"bient[ôo]t|prochainement|nouveau site|\bsito .{0,40}(costruzione|manutenzione|allestimento|aggiornamento|lavorazione)|"
                    r"presto|prossimamente|web(seite|site) (wird|ist) |neue (website|webseite|homepage) ", re.I)


def ordinary_words(a):
    """A page of some length that was only taken for a building site because of such a word."""
    return bool(a) and a["status"] == "under_construction" and (a.get("http_status") or 0) < 400 and len(a["text"].split()) > 34 \
        and not NOTICE.search(a["text"][:1500]) and not NOTICE.search(a.get("title") or "")


def says_nothing(a):
    """Verdict on a page that consists of an error message, a note of the hosting company, "coming soon" and the like."""
    text = f"{a.get('title') or ''} {a.get('text') or ''}".strip()
    if len(text.split()) > 55:
        return a
    if not a.get("goodbye") and CLOSED.search(text):
        return {**a, "goodbye": text[:200]}
    status = next((s for s, p in SHORT if p.search(text)), None)
    if status == "not_checkable":
        a = {**a, "why": "Seite blockiert automatische Abrufe"}
    return {**a, "status": status, "issues": []} if status else a


def by_host(url, a):
    """Correct the verdict on a page: the address leads to a domain trader, a social network or a portal, or it says nothing."""
    if not a:
        return a
    start, end = host_of(url), host_of(a.get("final_url") or url)
    if a["status"] in ("ok", "dated", "outdated", "empty") and MAIL_ONLY.search(a.get("final_url") or ""):
        return {**a, "status": "parked", "emails": [], "phones": [], "issues": []}
    if end != start and SELLER.search(end):
        return {**a, "status": "parked", "emails": [], "phones": [], "issues": []}
    if end != start and SOCIAL.search(end) and a["status"] != "dead_domain":
        return {**a, "status": "social_only", "emails": [], "phones": [], "issues": []}
    if a["status"] in GONE and (PORTAL.search(start) or DIRECTORY.search(start)):
        return {**a, "status": "directory_only"}
    known = ("ok", "dated", "outdated") if end == start else ("ok", "dated", "outdated", "not_checkable", "error_page", "empty")
    if a["status"] in known and (PORTAL.search(end) or DIRECTORY.search(end)):
        return {**a, "status": "directory_only"}
    return says_nothing(a) if a["status"] in ("ok", "dated", "outdated") else a
