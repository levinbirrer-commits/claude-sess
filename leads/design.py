"""Estimate from the page source whether a website looks dated, learned from sites that were judged by eye.

The estimate only decides which sites are worth a look and how they are ranked; it is marked as an estimate in the list.

  python3 design.py    learn from data/review_*.json, print how good the estimate is on sites it has not seen
"""
import gzip
import json
import pathlib
import pickle
import re

import numpy as np

YEAR = 2026
# plain text searches in the lower-cased source: fast enough for tens of thousands of pages
SIGNS = {
    "wix": "wixstatic.com", "squarespace": "squarespace", "webflow": "webflow", "jimdo_old": "jimdo-|jimstatic|jimcdn",
    "jimdo_new": "dolphin|jimdosite", "elementor": "elementor", "divi": "et_pb_", "gutenberg": "wp-block-", "wordpress": "/wp-content/",
    "wpbakery": "vc_row|js_composer", "avada": "fusion-", "enfold": "avia-", "revslider": "revslider|rev_slider", "joomla": "/media/jui/|com_content|joomla",
    "typo3": "typo3", "localsearch": "mywebsite-editor|localsearch|cdn-website.com|multiscreensite", "duda": "dudaone|dmbody", "shopify": "cdn.shopify",
    "webnode": "webnode", "weebly": "weebly", "ionos": "mywebsite", "bootstrap": "bootstrap", "bootstrap3": "col-xs-|bootstrap/3", "tailwind": "tailwind",
    "jquery1": "jquery-1.|jquery/1.|jquery.js?ver=1", "jquery_ui": "jquery-ui|jquery.ui", "old_slider": "flexslider|nivo-slider|nivoslider|bxslider|superfish|fancybox|prettyphoto|lightbox",
    "swiper": "swiper", "googlefonts": "fonts.googleapis|fonts.gstatic", "fontawesome": "font-awesome|fontawesome", "fontface": "@font-face",
    "old_fonts": "verdana|comic sans|times new roman|trebuchet|tahoma", "arial": "arial", "srcset": "srcset=", "webp": ".webp|.avif", "lazy": "loading=\"lazy",
    "svg": "<svg", "video": "<video|youtube.com/embed|vimeo", "og": "property=\"og:", "ldjson": "ld+json", "cookie": "cookie|consent", "gtag": "gtag|gtm.js",
    "ga_old": "/ga.js|_gaq|urchin.js", "cssvar": "var(--", "grid": "display:grid|display: grid|grid-template", "flex": "display:flex|display: flex",
    "float": "float:left|float: left|float:right|float: right", "module": "type=\"module", "react": "react|__next|nuxt|vue", "whatsapp": "wa.me|whatsapp",
    "insta": "instagram.com", "center": "<center|align=\"center", "font_tag": "<font", "spacer": "spacer.gif|&nbsp;&nbsp;&nbsp;", "table": "<table", "iframe": "<iframe",
    "mouseover": "onmouseover=", "xhtml": "xhtml", "section": "<section", "nav": "<nav", "header": "<header", "main": "<main", "h1": "<h1", "gif": ".gif",
    "apple_icon": "apple-touch-icon", "theme_color": "theme-color", "manifest": "webmanifest|manifest.json", "preload": "rel=\"preload|rel=\"preconnect", "minified": ".min.js|.min.css",
}
SIGNS = {k: v.split("|") for k, v in SIGNS.items()}
ISSUES = ("not_mobile", "no_https", "certificate_partly_broken", "frames", "old_html", "table_layout", "old_doctype", "old_tool", "old_wordpress",
          "old_jquery", "stale", "old_file", "free_address", "no_description", "no_title", "thin", "slow")
NAMES = list(SIGNS) + [f"i_{x}" for x in ISSUES] + ["html5", "log_len", "log_words", "log_scripts", "log_css", "log_img", "log_links", "log_style",
                                                    "words_per_kb", "year_gap", "year_known", "wp_version", "lm_age"]


def features(html, a):
    """html: page source as bytes, a: verdict of analyze()"""
    low = html[:600_000].decode("latin-1").lower()
    f = [1.0 if any(s in low for s in v) else 0.0 for v in SIGNS.values()]
    codes = {i["code"] for i in a["issues"]}
    f += [1.0 if c in codes else 0.0 for c in ISSUES]
    n, words, lm = low.count, a.get("words") or 0, a.get("last_modified")
    i = low.find("wordpress ")
    wp = re.match(r"wordpress (\d+\.\d+)", low[i:i + 20]) if i >= 0 else None
    return f + [1.0 if low.lstrip()[:16].startswith("<!doctype html>") else 0.0, np.log1p(len(html)), np.log1p(words), np.log1p(n("<script")),
                np.log1p(n("stylesheet")), np.log1p(n("<img")), np.log1p(n("<a ")), np.log1p(n("style=")), words / (len(html) / 1000 + 1),
                min(15, YEAR - a["copyright_year"]) if a.get("copyright_year") else 4, 1.0 if a.get("copyright_year") else 0.0,
                float(wp.group(1)) if wp else 0.0, YEAR - int(lm[:4]) if lm else -1.0]


DATA = pathlib.Path(__file__).parent / "data"
MODEL = DATA / "design_model.pkl"


def training_set():
    """Sites judged by eye: features and verdict (1 = dated or poor)."""
    import build
    import fetch_sites
    looks, seen = {}, {}
    for f in DATA.glob("review_*.json"):
        looks.update({k: v for k, v in json.loads(f.read_text()).get("design", {}).items() if v})
    for f in fetch_sites.STORE.glob("*.json.gz"):
        if f.name[:-8] in looks:
            seen[f.name[:-8]] = f
    urls = [json.loads(gzip.decompress(f.read_bytes()))["url"] for f in seen.values()]
    v = build.verdicts(sorted(urls), "design")
    rows = [(a["look"], looks[fetch_sites.key(u)]) for u, a in v.items() if a and a.get("look") is not None]
    return np.array([x for x, _ in rows]), np.array([y != "ok" for _, y in rows]).astype(int)


def train():
    from sklearn.isotonic import IsotonicRegression
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    x, y = training_set()
    models = [make_pipeline(StandardScaler(), LogisticRegression(alpha=50, max_iter=2000, class_weight="balanced")),
              ExtraTreesClassifier(300, min_samples_leaf=3, class_weight="balanced", n_jobs=2, random_state=0)]
    cv = StratifiedKFold(5, shuffle=True, random_state=1)
    raw = sum(cross_val_predict(m, x, y, cv=cv, method="predict_proba")[:, 1] for m in models) / 2
    curve = IsotonicRegression(out_of_bounds="clip").fit(raw, y)  # turns the score into a real share
    print(len(y), "sites,", int(y.sum()), "dated; AUC on unseen sites", round(roc_auc_score(y, raw), 3))
    p = cross_val_predict(IsotonicRegression(out_of_bounds="clip"), raw, y, cv=cv)
    for t in (0.4, 0.5, 0.6, 0.7, 0.8):
        n = p >= t
        print(f"estimate >= {t}: {n.sum()} sites, really dated {y[n].mean() if n.any() else 0:.2f}, found {y[n].sum() / y.sum():.2f}")
    MODEL.write_bytes(pickle.dumps(([m.fit(x, y) for m in models], curve)))


def estimate(v):
    """{url: probability that the site looks dated} for all judged pages in v."""
    if not MODEL.exists():
        return {}
    urls = [u for u, a in v.items() if a and a.get("look") is not None]
    if not urls:
        return {}
    models, curve = pickle.loads(MODEL.read_bytes())
    x = np.array([v[u]["look"] for u in urls])
    p = curve.predict(sum(m.predict_proba(x)[:, 1] for m in models) / 2)
    return {u: float(q) for u, q in zip(urls, p)}


if __name__ == "__main__":
    train()
