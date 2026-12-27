"""Websites that lead somewhere else: domain traders, hosting companies, social networks, portals.

Kept apart from analyze.py, so that a new entry here works at once, without judging all stored pages again.
"""
import re

from analyze import DIRECTORY
from normalize import SOCIAL, host_of

# The address of the business leads to a company that sells domains or hosting: the old website is gone.
SELLER = re.compile(r"(^|\.)(nicsell\.com|webmax\.ch|hugedomains\.com|dan\.com|sedo\.(com|de)|sedoparking\.com|afternic\.com|"
                    r"domainseller\.site|dp\.hoststar\.ch|expiredwixdomain\.com|buydomains\.com|domainmarket\.com|undeveloped\.com|"
                    r"parkingcrew\.net|bodis\.com|atom\.com|squadhelp\.com|efty\.com|above\.com|namebright\.com|dropcatch\.com|"
                    r"domaindiscount24\.com|nameshift\.com|parklogic\.com|domainnameshop\.com|catched\.com|suche\.ch|adomino\.com|"
                    r"top-domains\.ch|forsale\.godaddy\.com|dynadot\.com|fruits\.co|domaineasy\.com|expireddomains\.com|"
                    r"domainmarktplatz\.ch|perfectdomain\.com|domainist\.mypixieset\.com|namestar\.com|telepathy\.com|wn\.com|"
                    r"consumertestconnect\.com|beartson\.com)$|"
                    r"^(hostpoint|hoststar|green|hosttech|cyon|metanet|novatrend|hostfactory|swizzonic|infomaniak|wix|jimdo|webnode|"
                    r"squarespace|godaddy|ionos|strato|one|register|ovh|ovhcloud|gandi|namecheap|localsearch)\.(ch|com|de|it|fr|net)$", re.I)
# Portals found later than the list in analyze.py
PORTAL = re.compile(r"(^|\.)(bizsite\.link|lomyu\.com|"
                    # groups, holidays, tourist offices
                    r"groups\.(swiss|ch)|gruppenhaus\.ch|rooms\.ch|agriturismo\.ch|magnificasa\.ch|naturfreunde\.ch|"
                    r"naturfreundehaeuser\.ch|simplebooking\.it|surselva\.info|graechen\.ch|nendaz\.ch|aletscharena\.ch|"
                    r"adelboden-lenk-kandersteg\.ch|mythenregion\.ch|museums\.ch|eventlokale\.ch|"
                    # booking systems
                    r"bookings\.zenchef\.com|app\.flexybeauty\.com|beprobooking\.com|phorest\.com|ivof\.com|vip-agenda\.ch|agenda\.ch|"
                    r"schnellaberguet\.ch|"
                    # importers, brands and associations that list their members
                    r"(citroen|opel|peugeot|renault|toyota|hyundai|mazda|suzuki|ford|fiat|kia|nissan|honda|subaru|seat|skoda|volkswagen)\.ch|"
                    r"dealer\.porsche\.com|mehrmarken\.net|mobile\.de|garage\.ch|bauen\.ch|partner\.stopgo\.ch|carxpert\.ch|legarage\.ch|"
                    r"carrossierromand\.ch|rotpunkt-apotheken\.ch|"
                    r"botteghedelmondo\.ch|claro\.ch|agence\.clubmed\.fr|crossfit\.com|physioswiss\.ch|urdinkel\.ch|epicerieslocales\.ch|"
                    r"discogs\.com|wemakeit\.com|zip\.ch|"
                    # directories that have given up in the meantime
                    r"firmen24\.mobi|thefork\.rest|resthotel\.co|mykom\.ch|multimarque\.com|klara-visitenkarte\.ch)$", re.I)
GONE = ("dead_domain", "unreachable", "error_page", "parked", "suspended", "empty", "not_checkable")


def by_host(url, a):
    """Correct the verdict on a page when the address leads to a domain trader, a social network or a portal."""
    if not a:
        return a
    start, end = host_of(url), host_of(a.get("final_url") or url)
    if end != start and SELLER.search(end):
        return {**a, "status": "parked", "emails": [], "phones": [], "issues": []}
    if end != start and SOCIAL.search(end) and a["status"] != "dead_domain":
        return {**a, "status": "social_only", "emails": [], "phones": [], "issues": []}
    if a["status"] in GONE and (PORTAL.search(start) or DIRECTORY.search(start)):
        return {**a, "status": "directory_only"}
    known = ("ok", "dated", "outdated") if end == start else ("ok", "dated", "outdated", "not_checkable", "error_page")
    if a["status"] in known and (PORTAL.search(end) or DIRECTORY.search(end)):
        return {**a, "status": "directory_only"}
    return a
