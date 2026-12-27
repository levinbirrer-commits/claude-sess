"""Does a domain exist, and can it receive mail? Asked over HTTPS, because a busy local name server gives wrong answers."""
import concurrent.futures as cf
import json
import pathlib
import threading
import time

import requests

DATA = pathlib.Path(__file__).parent / "data"
URL = "https://cloudflare-dns.com/dns-query"
LOCAL = threading.local()


def ask(name, kind="A", wait=8):
    """Answer as dict, {} when there was none."""
    if not hasattr(LOCAL, "http"):
        LOCAL.http = requests.Session()
    try:
        r = LOCAL.http.get(URL, params={"name": name, "type": kind}, headers={"Accept": "application/dns-json"}, timeout=wait)
        if r.status_code == 429:
            time.sleep(3)
        return r.json() if r.ok else {}
    except (requests.RequestException, ValueError, UnicodeError):
        return {}


def resolves(domain, wait=8):
    """True / False, or None when there was no clear answer (an overloaded name server is not a "no")."""
    d = ask(domain, wait=wait)
    if d.get("Status") == 0:
        return any(x["type"] == 1 for x in d.get("Answer", []))
    return False if d.get("Status") == 3 else None


def site_exists(host):
    """Same for a website that may be set up with or without www. Asks twice before it says no."""
    twin = host[4:] if host.startswith("www.") else "www." + host
    answers = [resolves(host)]
    if not answers[0]:
        answers += [resolves(twin), resolves(host, 15)]
    return True if True in answers else None if None in answers else False


def mail_works(domain):
    """Can this domain receive mail at all? None = no clear answer."""
    for kind, code in (("MX", 15), ("A", 1)):
        d = ask(domain, kind, 10)
        if d.get("Status") == 3:
            return False
        if d.get("Status") != 0:
            return None
        if any(x["type"] == code and x["data"].strip() != "0 ." for x in d.get("Answer", [])):
            return True
    return False


def existing(domains, canton, workers=40, budget=60):
    """Which domains exist; answers are remembered, so an interrupted run continues where it stopped."""
    f = DATA / f"dns_{canton}.json"
    cache = json.loads(f.read_text()) if f.exists() else {}
    todo, end = [d for d in sorted(domains) if d not in cache], time.time() + budget
    with cf.ThreadPoolExecutor(workers) as ex:
        for d, ok in zip(todo, ex.map(lambda d: resolves(d) if time.time() < end else None, todo)):
            if ok is not None:
                cache[d] = ok
        slow = [d for d in todo if d not in cache][:400]  # slow name servers get a second, patient try
        for d, ok in zip(slow, ex.map(lambda d: resolves(d, 15) if time.time() < end + 20 else None, slow)):
            if ok is not None:
                cache[d] = ok
    f.write_text(json.dumps(cache))
    return {d for d in domains if cache.get(d)}, [d for d in domains if d not in cache]
