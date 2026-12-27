"""Which domain names are usual in a trade, learned from all businesses whose website is known.

names.py holds the general rules; this adds what is typical per trade and language, such as "physio-NAME.ch",
"NAMEag.ch" for a painter or "laNAME.ch" for a pizzeria.

  python3 usual.py    learns from all merged cantons (data/usual.json) and shows the gain on businesses it has not seen
"""
import collections
import functools
import json
import random

from names import ARTICLE, GENERIC, TITLE, domains, parts, split
from normalize import FREEMAIL, SOCIAL, host_of

LEGAL = ("ag", "gmbh", "sa", "sarl", "sagl")
WEIGHT = 60  # a rare trade counts as much as its group once this many examples are known


def pieces(b):
    """What can be the core of the domain name, the words around it, and what the business looks like."""
    p = parts(b)
    a, w, c, towns = p["a"], p["w"], p["c"], p["t"]
    spoken = [x for x in a if x not in GENERIC and x not in towns] or a  # with article: "La Perla"
    while len(spoken) > 1 and spoken[-1] in ARTICLE:
        spoken = spoken[:-1]
    core = {"a": a, "w": w, "c": c, "spoken": spoken}
    if len(c) > 1:
        core.update({"c1": c[:1], "c-1": c[-1:], "initials": ["".join(x[0] for x in c[:-1]), c[-1]]})
    if len(c) == 2:
        core["turn"] = c[::-1]
    if len(c) > 2:
        core.update({"c12": c[:2], "c-2": c[-2:]})
    if len(w) > 2:
        core.update({"w2": w[:2], "w-2": w[-2:]})
    if len(a) > 2:
        core["a2"] = a[:2]
    if len(a) > 3:
        core.update({"a3": a[:3], "abc": ["".join(x[0] for x in a)]})
    firm = (b.get("register") or {}).get("name", "") if (b.get("register") or {}).get("match", "").startswith("name") else ""
    legal = next((x for x in split(b["name"]) + split(firm) if x in LEGAL), None)
    kind = f"{int(bool(p['g']))}{min(len(c), 3)}"
    levels = [p["lang"]] + [f"{p['lang']} {x} {kind}" for x in ("", b["group"], b["category"])]
    return core, towns, legal, levels


def build(pattern, core, towns, legal):
    """The domain name a pattern gives for this business, or None. {t} is the town, {l} the legal form."""
    key, before, after, style, tld = pattern
    words = core.get(key)
    if not words or "{t}" in (before, after) and not towns or "{l}" in (before, after) and not legal:
        return None
    fill = {"{t}": towns[0] if towns else "", "{l}": legal}
    before, after = fill.get(before, before), fill.get(after, after)
    if style == 0:  # joined
        name = before + "".join(words) + after
    elif style == 1:  # hyphens everywhere
        name = "-".join(x for x in [before, *words, after] if x)
    elif style == 2 and len(words) > 1 and (before or after):  # hyphens only around the core
        name = "-".join(x for x in (before, "".join(words), after) if x)
    elif style > 2 and len(words) > 2:  # one hyphen, after the first or before the last word
        at = 1 if style == 3 else -1
        name = f"{before}{''.join(words[:at])}-{''.join(words[at:])}{after}"
    else:
        return None
    return f"{name}.{tld}"


def patterns(b, host):
    """All patterns that lead from this business to its known domain."""
    core, towns, legal, levels = pieces(b)
    stem, tld = host.rsplit(".", 1)
    flat, out = stem.replace("-", ""), set()
    for key, words in core.items():
        name = "".join(words)
        at = flat.find(name)
        if len(name) < 2 or at < 0:
            continue
        around = [x if len(x) < 15 else None for x in (flat[:at], flat[at + len(name):])]
        if None in around:
            continue
        around = ["{t}" if x and x in towns else "{l}" if x and x == legal else x for x in around]
        for style in range(5):
            if build((key, *around, style, tld), core, towns, legal) == host:
                out.add((key, *around, style, tld))
    return out, levels


def learn(known):
    """Share of businesses whose domain follows a pattern, per language, group and trade (rare trades lean on their group)."""
    seen, hits, paths = collections.Counter(), collections.defaultdict(collections.Counter), {}
    for b, host in known:
        found, levels = patterns(b, host)
        paths[tuple(levels)] = True
        for k in levels:
            seen[k] += 1
            hits[k].update(found)
    out = {k[0]: {x: n / seen[k[0]] for x, n in hits[k[0]].items() if n >= 4} for k in paths}
    for depth in (1, 2, 3):
        for path in paths:
            k, up = path[depth], path[depth - 1]
            if k in out or depth == 3 and seen[k] < 20:
                continue
            names = set(out[up]) | {x for x, n in hits[k].items() if n > 1}
            out[k] = {x: (hits[k].get(x, 0) + WEIGHT * out[up].get(x, 0)) / (seen[k] + WEIGHT) for x in names}
    return {k: sorted(((round(q, 5), *x) for x, q in v.items() if q > 0.001), reverse=True)[:80] for k, v in out.items()}


@functools.lru_cache(1)
def table():
    from fetch_sites import DATA
    f = DATA / "usual.json"
    return json.loads(f.read_text()) if f.exists() else {}


def more(b, have, limit=10, model=None):
    """The most promising names among the usual ones of this trade; have: names that are looked up anyway."""
    model = table() if model is None else model
    core, towns, legal, levels = pieces(b)
    rows = next((model[k] for k in reversed(levels) if k in model), [])
    out, first = [], core["a"][0] if core["a"] else ""
    if first.startswith(("alpwirt", "alpbeiz", "alprest", "alpstub", "alpkaes")) and len(core["a"]) > 1:
        out = ["-".join(["alp"] + core["a"][1:]) + ".ch", "".join(["alp"] + core["a"][1:]) + ".ch"]
    for _, *pattern in rows:
        if len(out) == limit:
            break
        d = build(tuple(pattern), core, towns, legal)
        stem = d.rsplit(".", 1)[0] if d else ""
        if 3 < len(stem) < 45 and d not in out and not {stem} & (GENERIC | TITLE | ARTICLE | set(towns)):
            out.append(d)
    return [d for d in out if d not in have]


def known_sites():
    from analyze import DIRECTORY, FREE_HOST
    from fetch_sites import DATA
    rows, count = [], collections.Counter()
    for f in sorted(DATA.glob("stage_*.json")):
        for r in json.loads(f.read_text()):
            h = host_of(r["website"]) if r["website"] else ""
            count[h] += 1
            if h.count(".") == 1 and not (SOCIAL.search(h) or DIRECTORY.search(h) or FREE_HOST.search(h)):
                rows.append(({k: r.get(k) for k in ("name", "category", "group", "locality", "municipality", "lang", "email", "register")}, h))
    return [x for x in rows if count[x[1]] <= 2]


def main():
    from fetch_sites import DATA
    known = known_sites()
    random.Random(5).shuffle(known)
    cut = len(known) * 9 // 10
    model, test = learn(known[:cut]), known[cut:]
    test = [(b, h) for b, h in test if not b["email"] or b["email"].split("@")[1] in FREEMAIL]
    old = new = tries = 0
    for b, h in test:
        first = domains(b)
        extra = more(b, first, model=model)
        old, new, tries = old + (h in first), new + (h in first or h in extra), tries + len(extra)
    print(f"{len(known)} known websites; of {len(test)} unseen ones without own e-mail domain the general rules find "
          f"{old / len(test):.1%}, with the usual names {new / len(test):.1%} ({tries / len(test):.1f} more lookups each)")
    (DATA / "usual.json").write_text(json.dumps(learn(known), ensure_ascii=False))


if __name__ == "__main__":
    main()
