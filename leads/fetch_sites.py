"""Fetch business websites once and keep the result, so the analysis can be repeated offline.

One page per site (plus one contact page if the homepage shows no e-mail or phone). robots.txt is respected,
and a site that refuses automated visitors is recorded as "blocked", never worked around.
"""
import concurrent.futures as cf
import gzip
import hashlib
import html
import json
import pathlib
import re
import threading
import time
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
import urllib3
from lxml import html as LH

from resolver import site_exists

DATA = pathlib.Path(__file__).parent / "data"
STORE = DATA / "sites"
UA = "Mozilla/5.0 (compatible; LocalSiteCheck/1.0)"
HEADERS = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
           "Accept-Language": "de-CH,de;q=0.9,fr;q=0.7,it;q=0.6,en;q=0.5"}
MAX_BYTES = 3_000_000
CONTACT = re.compile(r"(kontakt|contact|contatt|impressum|mentions)", re.I)
REFRESH = re.compile(rb"""<meta[^>]+http-equiv=["']?refresh["']?[^>]*content\s*=\s*["']?\s*\d+\s*;\s*url=([^"'>]+)""", re.I)
JUMP = re.compile(rb"""location(?:(?:\.href)?\s*=|\.(?:replace|assign)\s*\()\s*["']([^"'\s]{2,300})["']""", re.I)
NO_TEXT = re.compile(rb"(?s)<(script|style)\b.*?</\1>|<!--.*?-->|<[^>]+>", re.I)
_local = threading.local()


def session():
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        # the proxy counts idle connections too, so keep only those of the current site
        _local.s.mount("https://", requests.adapters.HTTPAdapter(pool_connections=2, pool_maxsize=2))
        _local.s.headers.update(HEADERS)
    return _local.s


def key(url):
    """The same page listed as http, https, with or without www is one page."""
    p = urlsplit(url)
    host = (p.hostname or "").removeprefix("www.") + (f":{p.port}" if p.port else "")
    return hashlib.sha1(f"{host}{p.path.rstrip('/')}?{p.query}".encode()).hexdigest()[:20]


class Busy(Exception):
    """Our own way out is overloaded: says nothing about the website."""


def get(url, timeout=(8, 15)):
    for pause in (3, 8, 20, None):
        meta, body = _get(url, timeout)
        if meta["ok"] or not re.search(r"Tunnel connection failed: (429|503|408)", meta["error"]):
            return meta, body
        if pause is None:
            raise Busy
        time.sleep(pause)


def _get(url, timeout):
    t = time.time()
    try:
        with session().get(url, timeout=timeout, stream=True, allow_redirects=True) as r:
            body = b""
            for chunk in r.iter_content(65536):
                body += chunk
                if len(body) > MAX_BYTES or time.time() - t > 25:
                    break
            return {"ok": True, "status": r.status_code, "final": r.url, "seconds": round(r.elapsed.total_seconds(), 2),
                    "headers": {k.lower(): v for k, v in r.headers.items()}, "hops": [h.url for h in r.history]}, body
    except requests.exceptions.TooManyRedirects:
        return {"ok": False, "error": "redirect loop"}, b""
    except (requests.RequestException, urllib3.exceptions.HTTPError, UnicodeError, ValueError) as e:
        return {"ok": False, "error": repr(e)[:300]}, b""


def allowed(url):
    p = urlsplit(url)
    meta, body = get(urlunsplit((p.scheme, p.netloc, "/robots.txt", "", "")), timeout=(5, 6))
    if not meta["ok"] or meta["status"] != 200 or b"<html" in body[:2000].lower():
        return True
    rp = RobotFileParser()
    try:
        rp.parse(body.decode("utf-8", "replace").splitlines())
        return rp.can_fetch("LocalSiteCheck", url)
    except Exception:
        return True


def contact_link(body, base):
    try:
        doc = LH.fromstring(body)
    except Exception:
        return None
    host = urlsplit(base).hostname
    for a in doc.iter("a"):
        href = a.get("href") or ""
        if CONTACT.search(href) or CONTACT.search((a.text_content() or "")[:40]):
            u = urljoin(base, href)
            if urlsplit(u).hostname == host and u.split("#")[0] != base.split("#")[0] and u.startswith("http"):
                return u.split("#")[0]
    return None


def sends_on(body):
    """Where a page sends its visitors by itself: by a meta tag, or by a script if there is nothing else on it."""
    m = REFRESH.search(body[:20000])
    if not m and len(body) < 12000 and len(NO_TEXT.sub(b" ", body).split()) < 20:
        m = JUMP.search(body)
    to = html.unescape(m.group(1).decode("latin-1")).strip("'\" ") if m else None
    return None if to and to.startswith("/lander") else to  # /lander: domain for sale


def visit(url):
    res = {"url": url, "checked": time.strftime("%Y-%m-%d")}
    url = re.sub(r"//(?:www\.)?([\w-]+)\.jimdo\.com", r"//\1.jimdofree.com", url)  # free pages have moved there
    p = urlsplit(url)
    host = p.hostname
    if site_exists(host) is False:
        return {**res, "outcome": "no_dns"}, b"", b""
    path = (p.path or "/", p.query)
    secure = urlunsplit(("https", p.netloc.replace(":80", ""), *path, ""))
    plain = urlunsplit(("http", p.netloc, *path, ""))
    if not allowed(secure):
        return {**res, "outcome": "robots"}, b"", b""
    meta, body = get(secure)
    res["https"] = meta["ok"]
    if not meta["ok"]:
        res["https_error"] = meta["error"]
        # often only one of www.example.ch / example.ch is set up properly
        other = host[4:] if host.startswith("www.") else "www." + host
        alt, alt_body = get(secure.replace("//" + host, "//" + other, 1))
        if alt["ok"] and alt["status"] < 400:
            meta, body, res["https"], res["only_works_as"] = alt, alt_body, True, other
        else:
            meta, body = get(plain)
        if not meta["ok"]:
            return {**res, "outcome": "unreachable", "error": meta["error"]}, b"", b""
        res["https"] = meta["final"].startswith("https://")
    is_file = meta["status"] == 200 and "html" not in meta["headers"].get("content-type", "html")
    if (meta["status"] in (404, 410) or is_file) and path[0] not in ("/", ""):
        if not is_file:
            res["deep_link_status"] = meta["status"]
        # the listed page is gone or is a PDF: look at the homepage instead
        root = urlunsplit((urlsplit(meta["final"]).scheme, urlsplit(meta["final"]).netloc, "/", "", ""))
        m2, b2 = get(root)
        if m2["ok"]:
            meta, body = m2, b2
    for _ in range(2):  # follow such redirects as a browser would
        to = sends_on(body)
        target = urljoin(meta["final"], to) if to else ""
        if target.split("#")[0] == meta["final"].split("#")[0] or not target.startswith("http"):
            break
        if urlsplit(target).hostname != urlsplit(meta["final"]).hostname and not allowed(target):
            return {**res, "outcome": "robots"}, b"", b""
        m2, b2 = get(target)
        if not m2["ok"] or m2["status"] != 200:
            break
        meta, body = m2, b2
    res.update(outcome="fetched", status=meta["status"], final=meta["final"], seconds=meta["seconds"],
               headers={k: v for k, v in meta["headers"].items()
                        if k in ("last-modified", "server", "content-type", "x-powered-by", "x-generator")})
    extra = b""
    if meta["status"] == 200 and (b"mailto:" not in body or b"tel:" not in body):
        link = contact_link(body, meta["final"])
        if link and allowed(link):
            m3, b3 = get(link)
            if m3["ok"] and m3["status"] == 200:
                res["contact_page"], extra = m3["final"], b3
    return res, body, extra


def save(url, retry=False):
    f = STORE / f"{key(url)}.json.gz"
    if f.exists() and not retry:
        return "cached"
    try:
        res, body, extra = visit(url)
    except Busy:
        return "busy"  # nothing is stored, the next run tries again
    except Exception as e:  # one odd site must not stop the run
        res, body, extra = {"url": url, "outcome": "unreachable", "error": repr(e)[:300]}, b"", b""
    res["html"] = body.decode("latin-1")
    res["contact_html"] = extra.decode("latin-1")
    f.write_bytes(gzip.compress(json.dumps(res).encode()))
    return res["outcome"]


def load(url):
    f = STORE / f"{key(url)}.json.gz"
    if not f.exists():
        return None
    d = json.loads(gzip.decompress(f.read_bytes()))
    d["html"], d["contact_html"] = d["html"].encode("latin-1"), d["contact_html"].encode("latin-1")
    return d


def run(urls, workers=32, budget=None, retry=False):
    """Fetch all urls; with a time budget, stop cleanly and report how many are left."""
    STORE.mkdir(parents=True, exist_ok=True)
    urls = list({key(u): u for u in sorted(urls, key=lambda u: (u.startswith("https"), "//www." in u))}.values())
    todo = [u for u in urls if retry or not (STORE / f"{key(u)}.json.gz").exists()]
    t, done = time.time(), {}
    with cf.ThreadPoolExecutor(workers) as ex:
        it = iter(todo)
        running = {ex.submit(save, u, retry): u for _, u in zip(range(workers), it)}
        while running:
            finished, _ = cf.wait(running, return_when=cf.FIRST_COMPLETED)
            for f in finished:
                running.pop(f)
                done[f.result()] = done.get(f.result(), 0) + 1
                if sum(done.values()) % 500 == 0:
                    print(f"{sum(done.values())}/{len(todo)} after {time.time()-t:.0f}s {done}", flush=True)
                if not budget or time.time() - t < budget:
                    u = next(it, None)
                    if u:
                        running[ex.submit(save, u, retry)] = u
    left = len(todo) - sum(done.values())
    print(f"{sum(done.values())} fetched in {time.time()-t:.0f}s, {left} left: {done}", flush=True)
    return left
