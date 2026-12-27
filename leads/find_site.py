"""Look for a website the map does not know: e-mail domain first, then obvious domain names.

A guess counts only if the page itself proves that it belongs to this business (phone, street or postcode + name).
"""
import re

import usual
from analyze import analyze
from fetch_sites import load
from hosts import by_host
from names import GENERIC, LEGAL, TITLE, domains
from normalize import FREEMAIL, ascii_fold, host_of

DROP = LEGAL | TITLE | set("und and et e the der die das la le les il lo gli i l d s z du de des della del di da by in dell all nell dall sull un une una uno".split())


ELISION = re.compile(r"\b(l|d|s|qu|un|dell|all|nell|dall|sull|z)['’´`](?=\w)", re.I)


def words(name):
    name = ELISION.sub(r"\1 ", name)  # L'Étoile -> etoile, but Rosi's -> rosis
    w = [x for x in re.split(r"[^a-z0-9]+", ascii_fold(re.sub(r"['’´`]", "", name))) if x]
    return [x for x in w if x not in DROP]


STREET = ((r"str\.?(?=[\s\d,]|$)", "strasse"), (r"\b(rte|r\.te)\.?\s", "route "), (r"\bav\.?\s", "avenue "), (r"\bch\.?\s", "chemin "),
          (r"\bpl\.\s", "place "), (r"\b(bd|blvd|boul)\.?\s", "boulevard "), (r"\br\.\s", "rue "), (r"\bimp\.\s", "impasse "),
          (r"\bst[.-]", "st "), (r"[,;|·•]", " "), (r"\s+", " "))


def plain_street(s):
    s = ascii_fold(s or "")
    for a, b in STREET:
        s = re.sub(a, b, s)
    return s.strip()


def has_street(street, page):
    """Is this address on the page? Also as "12, rue de la Gare". page has to be prepared with plain_street."""
    s = plain_street(street)
    m = re.match(r"^(.*?\D)\s?(\d+)\s?([a-z]?)$", s)
    if not m or len(m.group(1)) < 4:
        return False
    name, num = re.escape(m.group(1).strip()), m.group(2) + (rf"\s?{m.group(3)}" if m.group(3) else "")
    return bool(re.search(rf"\b{name}\s?{num}(?!\d)|(?<!\d){num}\s{name}\b", page))


def candidates(b, limit=48):
    """Domains worth a look: the one of the e-mail address, then the usual ways to turn the name into one."""
    out = [b["email"].split("@")[1]] if b["email"] and b["email"].split("@")[1] not in FREEMAIL else []
    out += domains(b)
    if b["phone"] or b["email"]:  # can be contacted, so it matters most to be right about the website
        out += usual.more(b, out)
    reg = b.get("register") or {}
    if reg.get("match", "").startswith("name"):
        legal = re.sub(r",.*|\b(in|en) liquidation\b|\bin liquidazione\b", "", reg["name"], flags=re.I)
        out += domains({**b, "name": legal}, 8)
    return list(dict.fromkeys(out))[:limit]


def digits(p):
    return re.sub(r"\D", "", p or "")[-9:]


def phone_index(*judged):
    """Phone number -> websites that show it (from pages visited anyway). Directories with many numbers do not count."""
    out = {}
    for v in judged:
        for u, a in v.items():
            if a and a["status"] in ("ok", "dated", "outdated") and 0 < len(a["phones"]) <= 5:
                for p in a["phones"]:
                    out.setdefault(digits(p), {}).setdefault(host_of(a["final_url"] or u), u)
    return out


def names_it(name, a, host, other=""):
    """Does a page (verdict a) carry this business name, or is it listed under practically the same one?"""
    page = ascii_fold(" ".join((a.get("title") or "", a.get("text") or "", a.get("contact_text") or "")))
    core = [x for x in words(name) if x not in GENERIC and len(x) > 2] or words(name)
    return all(x in page or x in host.replace("-", "") or x in words(other) for x in core)


def proof(b, domain, a=None):
    """Why this page belongs to business b, or None. a = verdict on the page; read again only if its text was shortened."""
    if a and not (a["status"] in ("ok", "dated", "outdated") or a.get("official")):
        return None
    if not a or len(a["text"]) > 8500:
        d = load(f"https://{domain}/")
        a = by_host(f"https://{domain}/", analyze(d)) if d else None
        if not a or a["status"] not in ("ok", "dated", "outdated"):
            return None
    page = ascii_fold(" ".join((a["title"] or "", a["text"], a.get("contact_text", ""))))
    phones = {digits(p) for p in a["phones"]}
    if b["phone"] and digits(b["phone"]) in phones | {digits(x) for x in re.findall(r"[\d+][\d\s/().\-]{8,18}\d", page)}:
        return "phone"
    if b["email"] and b["email"].split("@")[1] == host_of(f"https://{domain}/") and b["email"] in page + " ".join(a["emails"]):
        return "email"
    core = [x for x in words(b["name"]) if x not in GENERIC] or words(b["name"])
    named = all(x in page or x in domain.replace("-", "") for x in core)
    if named and has_street(b["street"], plain_street(page)):
        return "address"
    towns = {ascii_fold(x) for x in (b["locality"], b["municipality"]) if x}
    if not [x for x in core if x not in towns and x not in GENERIC]:
        return None  # the inn is named after its village: the page may be about the village
    here = any(re.search(rf"\b{re.escape(t)}\b", page) for t in towns)
    if named and here and b["postcode"] and re.search(rf"\b{b['postcode']}\b", page):
        return "postcode+name"
    # weaker: right name and right place, but no address on the page
    stem, full = domain.rsplit(".", 1)[0].replace("-", ""), "".join(words(b["name"]))
    if named and here and len("".join(core)) >= 6 and (full in stem or any(t in stem for t in towns)):
        return "likely"
    return None


BRANCHES = re.compile(r"\b(filialen|standorte|unsere (l(ä|ae)den|gesch(ä|ae)fte|salons|restaurants|studios)|succursales|"
                      r"nos (magasins|salons|boutiques|adresses|restaurants)|filiali|i nostri negozi|le nostre sedi)\b", re.I)
PLACE = re.compile(r"\b(?!20[12]\d)[1-9]\d{3}\s+[A-ZÄÖÜÉ]")  # 6300 Zug, but not "2026 Muster AG"


def exact_name(b, a, domain):
    """A page at exactly the name of business b that proves nothing: is it worth a look by a person?

    "branches" = several shops, this one is not named; "no_address" = says nowhere where it is; "other_phone" = the same,
    but with a phone number that is not known for b; None = somebody else.
    """
    text = " ".join((a.get("title") or "", a.get("text") or "", a.get("contact_text") or ""))
    page, title = ascii_fold(text).replace(domain, " "), ascii_fold(a.get("title") or "")
    core = [x for x in words(b["name"]) if x not in GENERIC] or words(b["name"])
    if len(page.split()) < 30 or not all(x in page for x in core):
        return None
    if BRANCHES.search(text):
        return "branches"
    if PLACE.search(text):
        return None
    if not a.get("phones"):
        return "no_address"
    return "other_phone" if len(core) > 1 and len("".join(core)) > 8 and all(x in title for x in core) else None
