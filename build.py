#!/usr/bin/env python3
"""Builds the Vetra Services site. Run: python3 build.py

Outputs (all generated, do not edit by hand):
  index.html, quote.html            English
  pt/index.html, pt/quote.html      Portuguese (translated from assets/i18n.js)
  es/index.html, es/quote.html      Spanish
  services/<slug>/index.html        one page per service (content in src/pages.py)
  service-areas/index.html          cities we serve
  404.html, sitemap.xml
"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote as urlquote

ROOT = Path(__file__).parent
SITE = "https://www.vetraservices.tech"
LANGS = ["en", "pt", "es"]
LOCALE = {"en": "en_US", "pt": "pt_BR", "es": "es_US"}
sys.path.insert(0, str(ROOT / "src"))
from pages import SERVICES, AREAS  # noqa: E402

SPRITE = (ROOT / "src/sprite.svg").read_text()


# ---------------------------------------------------------------- dictionary
def load_dict():
    """Reads the PT/ES dictionaries from assets/i18n.js (single source of truth)."""
    js = (ROOT / "assets/i18n.js").read_text()
    start = js.index("var D = {")
    end = js.index("\n  };", start) + 4
    obj = js[start + len("var D = "):end]
    out = subprocess.run(["node", "-e", "process.stdout.write(JSON.stringify(" + obj + "))"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


D = load_dict()


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


MISSING = set()
# Names that stay the same in every language (no warning for these).
KEEP = {"Orlando", "Windermere", "Winter Park", "Dr. Phillips", "Lake Nona", "Winter Garden", "Kissimmee",
        "Clermont", "Lake Mary", "Sanford", "Oviedo", "Apopka", "WhatsApp", "vetraservices25@gmail.com"}


def tr_text(raw, lang):
    """Translates one HTML text node, keeping surrounding whitespace and escaping."""
    if lang == "en":
        return raw
    plain = html.unescape(raw)
    key = norm(plain)
    if not key:
        return raw
    val = D[lang].get(key)
    if val is None:
        if re.search(r"[A-Za-z]{3,}", key) and key not in KEEP:
            MISSING.add(key)
        return raw
    lead = re.match(r"^\s*", plain).group(0)
    trail = re.search(r"\s*$", plain).group(0)
    return lead + html.escape(val, quote=False) + trail


ATTRS = ("placeholder", "aria-label", "alt", "title")


def tr_tag(tag, lang):
    def attr(m):
        name, q, val = m.group(1), m.group(2), m.group(3)
        if lang != "en" and name in ATTRS:
            k = norm(html.unescape(val))
            if k in D[lang]:
                val = html.escape(D[lang][k], quote=True)
        return f'{name}={q}{val}{q}'

    low = tag.lower()
    if low.startswith("<meta") and ('name="description"' in low or 'property="og:title"' in low or 'property="og:description"' in low):
        if lang != "en":
            tag = re.sub(r'content="([^"]*)"', lambda m: 'content="%s"' % html.escape(D[lang].get(norm(html.unescape(m.group(1))), html.unescape(m.group(1))), quote=True), tag)
        return tag
    if low.startswith("<option") and "value=" not in low:
        return tag  # value added in translate_html (needs the option text)
    return re.sub(r'([a-zA-Z-]+)=(["\'])(.*?)\2', attr, tag)


def translate_html(src, lang):
    """Walks tags and text nodes; translates text outside script/style/svg."""
    out = []
    skip = None
    pos = 0
    for m in re.finditer(r"<!--.*?-->|<[^>]+>", src, re.S):
        text = src[pos:m.start()]
        if text:
            out.append(text if skip else tr_text(text, lang))
        tag = m.group(0)
        low = tag.lower()
        if skip:
            if re.match(r"</%s\b" % skip, low):
                skip = None
            out.append(tag)
        else:
            if re.match(r"<(script|style|svg)\b", low) and not low.endswith("/>"):
                skip = re.match(r"<(\w+)", low).group(1)
                out.append(tag)
            elif low.startswith("<option") and "value=" not in low:
                # keep the English text as the submitted value
                nxt = src[m.end():src.index("<", m.end())]
                out.append(tag[:-1] + ' value="%s">' % html.escape(norm(html.unescape(nxt)), quote=True))
            else:
                out.append(tr_tag(tag, lang) if not low.startswith("<!--") else tag)
        pos = m.end()
    out.append(src[pos:])
    res = "".join(out)
    if lang != "en":
        en_wa = urlquote("Hi Vetra, I'd like an estimate.", safe="")
        res = res.replace("text=Hi%20Vetra%2C%20I%27d%20like%20an%20estimate.",
                          "text=" + urlquote(D[lang]["Hi Vetra, I'd like an estimate."], safe=""))
        res = res.replace("text=" + en_wa, "text=" + urlquote(D[lang]["Hi Vetra, I'd like an estimate."], safe=""))
        res = res.replace("body=Hi%20Vetra%2C%20I%27d%20like%20an%20estimate.",
                          "body=" + urlquote(D[lang]["Hi Vetra, I'd like an estimate."], safe=""))
    return res


# ---------------------------------------------------------------- shared bits
def lang_path(page, lang):
    base = "" if lang == "en" else lang + "/"
    return "/" + base + ("" if page == "index" else page + ".html")


def lang_switch(page, cur):
    links = []
    for l in LANGS:
        href = lang_path(page, l) if page in ("index", "quote") else lang_path("index", l)
        cur_attr = ' aria-current="true"' if l == cur else ""
        links.append(f'<a href="{href}" hreflang="{l}" lang="{l}"{cur_attr}>{l.upper()}</a>')
    return '<nav class="lang-switch" aria-label="Language">' + "".join(links) + "</nav>"


def seo_links(page, cur):
    tags = [f'<link rel="canonical" href="{SITE}{lang_path(page, cur)}">']
    for l in LANGS:
        tags.append(f'<link rel="alternate" hreflang="{l}" href="{SITE}{lang_path(page, l)}">')
    tags.append(f'<link rel="alternate" hreflang="x-default" href="{SITE}{lang_path(page, "en")}">')
    tags.append(f'<meta property="og:url" content="{SITE}{lang_path(page, cur)}">')
    tags.append(f'<meta property="og:locale" content="{LOCALE[cur]}">')
    return "\n  ".join(tags)


def faq_schema(page_html):
    qs = re.findall(r"<summary>(.*?)<span class=\"pm\">.*?</summary>\s*<div class=\"ans\">(.*?)</div>", page_html, re.S)
    items = [{"@type": "Question", "name": html.unescape(re.sub(r"<[^>]+>", "", q)).strip(),
              "acceptedAnswer": {"@type": "Answer", "text": html.unescape(re.sub(r"<[^>]+>", "", a)).strip()}}
             for q, a in qs]
    if not items:
        return ""
    data = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": items}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>\n"


def write(rel, text):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    print("built", rel)


# ---------------------------------------------------------------- home + quote
BUILT = {}
for page in ("index", "quote"):
    src = (ROOT / f"src/{page}.src.html").read_text().replace("{{SPRITE}}", SPRITE)
    for lang in LANGS:
        h = src.replace("{{SEO_LINKS}}", seo_links(page, lang)).replace("{{LANG_SWITCH}}", lang_switch(page, lang))
        h = h.replace('<html lang="en">', f'<html lang="{lang}">', 1)
        # <!--en-->...<!--/en--> only on English pages (e.g. SMS button); <!--intl-->...<!--/intl--> only on PT/ES.
        drop = "intl" if lang == "en" else "en"
        h = re.sub(r"<!--%s-->.*?<!--/%s-->\n?" % (drop, drop), "", h, flags=re.S)
        h = re.sub(r"<!--/?(en|intl)-->", "", h)
        h = translate_html(h, lang)
        if lang != "en":
            h = re.sub(r'(src|href)="assets/', r'\1="../assets/', h)
            h = h.replace('href="index.html"', 'href="./"')
            h = h.replace('href="/services/', f'href="/{lang}/services/').replace('href="/service-areas/', f'href="/{lang}/service-areas/')
        if page == "index":
            h = h.replace("</head>", faq_schema(h) + "</head>", 1)
        BUILT[(page, lang)] = h
        write(("" if lang == "en" else lang + "/") + f"{page}.html", h)

# ---------------------------------------------------------------- page chrome
from pages_i18n import UI, AREAS as AREAS_I18N, SERVICES as SERVICES_I18N  # noqa: E402


def L(lang, path):
    """Path of a page in a given language: L('pt', '/services/x/') -> '/pt/services/x/'."""
    return path if lang == "en" else "/" + lang + path


def U(lang, key, en):
    return en if lang == "en" else UI[lang].get(key, en)


LS_MARK = "<!--LANG_SWITCH-->"


def absolutize(chunk, lang):
    home_path = L(lang, "/")
    chunk = re.sub(r'(<a\b[^>]*?\bhref=")#(?!main)([\w-]+)"', lambda m: f'{m.group(1)}{home_path}#{m.group(2)}"', chunk)
    chunk = chunk.replace(f'href="{home_path}#top"', f'href="{home_path}"')
    chunk = chunk.replace('href="./"', f'href="{home_path}"')
    chunk = re.sub(r'(src|href)="(\.\./)?assets/', r'\1="/assets/', chunk)
    chunk = re.sub(r'href="quote\.html', f'href="{L(lang, "/quote.html")}', chunk)
    return chunk


CHROME = {}
for lang in LANGS:
    home = BUILT[("index", lang)]
    head_common = home[home.index('  <meta name="theme-color"'):home.index("  <script type=\"application/ld+json\">")]
    head_common = re.sub(r'  <link rel="canonical".*?\n(  <link rel="alternate".*?\n)*  <meta property="og:url".*?\n  <meta property="og:locale".*?\n', "", head_common, flags=re.S)
    head_common = re.sub(r'  <meta property="og:(title|description)".*?\n', "", head_common)
    pixel = home[home.index("<!-- Meta Pixel -->"):home.index("<!-- End Meta Pixel -->") + len("<!-- End Meta Pixel -->")]
    top = re.sub(r'<nav class="lang-switch".*?</nav>', LS_MARK, home[home.index('<div class="topbar">'):home.index('<main id="main">')], count=1, flags=re.S)
    assert LS_MARK in top
    bottom = home[home.index("</main>") + len("</main>"):home.index("</body>")]
    CHROME[lang] = {"head": absolutize(head_common, lang), "pixel": pixel,
                    "top": absolutize(top, lang), "bottom": absolutize(bottom, lang)}


def switch_for(paths, cur):
    links = []
    for l in LANGS:
        cur_attr = ' aria-current="true"' if l == cur else ""
        links.append(f'<a href="{paths[l]}" hreflang="{l}" lang="{l}"{cur_attr}>{l.upper()}</a>')
    return '<nav class="lang-switch" aria-label="Language">' + "".join(links) + "</nav>"


def page_shell(lang, title, desc, paths, body, extra_schema, og_image=f"{SITE}/assets/og-image.jpg"):
    c = CHROME[lang]
    path = paths[lang]
    alts = "".join(f'\n  <link rel="alternate" hreflang="{l}" href="{SITE}{paths[l]}">' for l in LANGS)
    alts += f'\n  <link rel="alternate" hreflang="x-default" href="{SITE}{paths["en"]}">'
    return f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(desc)}">
  <link rel="canonical" href="{SITE}{path}">{alts}
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(desc)}">
  <meta property="og:url" content="{SITE}{path}">
  <meta property="og:locale" content="{LOCALE[lang]}">
{c['head'].replace(f'{SITE}/assets/og-image.jpg', og_image)}{extra_schema}{c['pixel']}
</head>
<body>
{SPRITE}
<a class="sr-only" href="#main">{e(U(lang, "Skip to content", "Skip to content")) if lang == "en" else e(D[lang]["Skip to content"])}</a>
{c['top'].replace(LS_MARK, switch_for(paths, lang))}<main id="main">
{body}
</main>
{c['bottom']}</body>
</html>
"""


def crumbs(items):
    parts = []
    for i, (name, href) in enumerate(items):
        if href and i < len(items) - 1:
            parts.append(f'<a href="{href}">{html.escape(name)}</a>')
        else:
            parts.append(f'<span aria-current="page">{html.escape(name)}</span>')
    return '<nav class="crumbs" aria-label="Breadcrumb">' + '<span aria-hidden="true">/</span>'.join(parts) + "</nav>"


def crumbs_schema(items):
    data = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + h} for i, (n, h) in enumerate(items)]}
    return json.dumps(data, ensure_ascii=False)


def icon(name):
    return f'<svg><use href="#{name}"/></svg>'


def cta(lang, heading, q):
    e = html.escape
    return f"""<section style="padding-bottom:0">
  <div class="container">
    <div class="cta-band reveal">
      <div>
        <h2>{e(heading)}</h2>
        <p>{e(U(lang, 'cta_p', 'Tell us what you need and get a written estimate within 24 hours.'))}</p>
      </div>
      <div class="cta-actions">
        <a class="btn btn-lime" href="{L(lang, '/quote.html')}{q}">{e(U(lang, 'Get my free estimate', 'Get my free estimate'))} <svg><use href="#i-arrow"/></svg></a>
        <a class="btn btn-outline-white" href="tel:+16892487410"><svg><use href="#i-phone"/></svg>(689) 248-7410</a>
      </div>
    </div>
  </div>
</section>"""


def svc(lang, slug):
    base = BY_SLUG[slug]
    return base if lang == "en" else {**base, **SERVICES_I18N[lang][slug]}


BY_SLUG = {s["slug"]: s for s in SERVICES}
e = html.escape

# ---------------------------------------------------------------- service pages
for base in SERVICES:
    slug = base["slug"]
    paths = {l: L(l, f"/services/{slug}/") for l in LANGS}
    for lang in LANGS:
        s = svc(lang, slug)
        path = paths[lang]
        q = f"?service={s['quote']}"
        home_path = L(lang, "/")
        items = [(U(lang, "Home", "Home"), home_path), (U(lang, "Services", "Services"), home_path + "#services"), (s["name"], path)]
        if s["image"]:
            visual = f'<div class="hero-photo"><img src="/assets/img/services/{s["image"]}" alt="{e(s["image_alt"])}" width="1200" height="1020" fetchpriority="high"></div>'
        else:
            visual = f'<div class="hero-art" aria-hidden="true">{icon(s["icon"])}</div>'
        li = lambda xs: "".join(f'<li>{icon("i-check-c")}{e(x)}</li>' for x in xs)
        faqs = "".join(
            f'<details class="reveal"{" open" if i == 0 else ""}><summary>{e(qq)}<span class="pm"><svg><use href="#i-plus"/></svg></span></summary><div class="ans"><p>{e(a)}</p></div></details>'
            for i, (qq, a) in enumerate(s["faqs"]))
        related = "".join(
            f'<a href="{L(lang, "/services/" + r + "/")}"><span class="ic">{icon(BY_SLUG[r]["icon"])}</span>{e(svc(lang, r)["name"])}</a>'
            for r in s["related"])
        body = f"""<section class="page-hero">
  <div class="container grid">
    <div>
      {crumbs(items)}
      <span class="eyebrow">{e(s['eyebrow'])}</span>
      <h1>{e(s['h1'])}</h1>
      <p class="lead">{e(s['lead'])}</p>
      <div class="hero-actions">
        <a class="btn btn-lime" href="{L(lang, '/quote.html')}{q}">{e(U(lang, 'Get a Free Estimate', 'Get a Free Estimate'))} <svg><use href="#i-arrow"/></svg></a>
        <a class="btn btn-ghost" href="tel:+16892487410"><svg><use href="#i-phone"/></svg>{e(U(lang, 'Call (689) 248-7410', 'Call (689) 248-7410'))}</a>
      </div>
    </div>
    {visual}
  </div>
</section>

<section class="section" style="padding-top:0">
  <div class="container two-col">
    <div class="prose reveal">
      <h2>{e(s['intro_h2'])}</h2>
      {''.join(f'<p>{e(p)}</p>' for p in s['intro'])}
    </div>
    <div class="info-card reveal">
      <h3>{e(s['signs_h'])}</h3>
      <ul class="checklist">{li(s['signs'])}</ul>
    </div>
  </div>
</section>

<section class="section services">
  <div class="container two-col">
    <div class="section-head reveal" style="margin-bottom:0">
      <span class="eyebrow">Vetra Services</span>
      <h2>{e(s['includes_h'])}</h2>
      <p>{e(U(lang, 'includes_sub', 'Licensed and insured electrical work in Orlando and Central Florida, with a written estimate before we start.'))}</p>
    </div>
    <ul class="checklist reveal" style="margin-top:8px">{li(s['includes'])}</ul>
  </div>
</section>

<section class="section">
  <div class="container faq-wrap">
    <div class="section-head reveal" style="margin-bottom:0">
      <span class="eyebrow">{e(U(lang, 'FAQ', 'FAQ'))}</span>
      <h2>{e(U(lang, 'Common questions', 'Common questions'))}</h2>
      <p>{e(U(lang, "Don't see yours? Call or text and a real person will answer.", "Don't see yours? Call or text and a real person will answer."))}</p>
    </div>
    <div class="faq">{faqs}</div>
  </div>
</section>

<section class="section" style="padding-top:0;padding-bottom:clamp(48px,6vw,72px)">
  <div class="container">
    <div class="section-head reveal" style="margin-bottom:24px"><span class="eyebrow">{e(U(lang, 'Related services', 'Related services'))}</span><h2>{e(U(lang, 'More from Vetra', 'More from Vetra'))}</h2></div>
    <div class="related reveal">{related}<a href="{L(lang, '/service-areas/')}"><span class="ic">{icon('i-pin')}</span>{e(U(lang, 'Service areas', 'Service areas'))}</a></div>
  </div>
</section>

{cta(lang, U(lang, 'Ready to start your project?', 'Ready to start your project?'), q)}"""
        service_ld = {
            "@context": "https://schema.org", "@type": "Service", "name": s["h1"], "serviceType": s["name"],
            "description": s["description"], "url": SITE + path, "inLanguage": lang,
            "provider": {"@type": "Electrician", "name": "Vetra Services", "url": SITE + "/", "telephone": "+1-689-248-7410"},
            "areaServed": [{"@type": "City", "name": a} for a, _ in AREAS],
        }
        schema = ('<script type="application/ld+json">' + json.dumps(service_ld, ensure_ascii=False) + "</script>\n"
                  + '<script type="application/ld+json">' + crumbs_schema(items) + "</script>\n" + faq_schema(body))
        write(path.lstrip("/") + "index.html", page_shell(lang, s["title"], s["description"], paths, body, schema))

# ---------------------------------------------------------------- service areas
paths = {l: L(l, "/service-areas/") for l in LANGS}
for lang in LANGS:
    home_path = L(lang, "/")
    items = [(U(lang, "Home", "Home"), home_path), (U(lang, "Service areas", "Service areas"), paths[lang])]
    descs = [t for _, t in AREAS] if lang == "en" else AREAS_I18N[lang]
    cities = "".join(f'<div class="city reveal"><h3>{icon("i-pin")}{e(c)}</h3><p>{e(t)}</p></div>' for (c, _), t in zip(AREAS, descs))
    svc_links = "".join(f'<a href="{L(lang, "/services/" + b["slug"] + "/")}"><span class="ic">{icon(b["icon"])}</span>{e(svc(lang, b["slug"])["name"])}</a>' for b in SERVICES)
    body = f"""<section class="page-hero">
  <div class="container">
    {crumbs(items)}
    <span class="eyebrow">{e(U(lang, 'areas_eyebrow', 'Service areas'))}</span>
    <h1>{e(U(lang, 'areas_h1', 'Electrician serving Orlando and Central Florida'))}</h1>
    <p class="lead">{e(U(lang, 'areas_lead', 'Vetra Services is based in Orlando and works across Orange, Seminole, Osceola and Lake counties. Here are the cities we serve most often.'))}</p>
    <div class="hero-actions">
      <a class="btn btn-lime" href="{L(lang, '/quote.html')}">{e(U(lang, 'Get a Free Estimate', 'Get a Free Estimate'))} <svg><use href="#i-arrow"/></svg></a>
      <a class="btn btn-ghost" href="tel:+16892487410"><svg><use href="#i-phone"/></svg>{e(U(lang, 'Call (689) 248-7410', 'Call (689) 248-7410'))}</a>
    </div>
  </div>
</section>
<section class="section" style="padding-top:0">
  <div class="container">
    <div class="city-grid">{cities}</div>
    <p class="svc-note reveal" style="justify-content:flex-start;margin-top:28px">{icon('i-pin')}{e(U(lang, 'areas_note', 'Not on the list? If you are in Central Florida, call or text us. We likely cover your area.'))}</p>
  </div>
</section>
<section class="section services">
  <div class="container">
    <div class="section-head reveal" style="margin-bottom:24px"><span class="eyebrow">{e(U(lang, 'What we do', 'What we do'))}</span><h2>{e(U(lang, 'Services in every area', 'Services in every area'))}</h2></div>
    <div class="related reveal">{svc_links}</div>
  </div>
</section>
{cta(lang, U(lang, 'Need an electrician near you?', 'Need an electrician near you?'), '')}"""
    area_ld = {"@context": "https://schema.org", "@type": "Electrician", "name": "Vetra Services", "url": SITE + "/",
               "telephone": "+1-689-248-7410", "areaServed": [{"@type": "City", "name": a} for a, _ in AREAS]}
    schema = ('<script type="application/ld+json">' + json.dumps(area_ld, ensure_ascii=False) + "</script>\n"
              + '<script type="application/ld+json">' + crumbs_schema(items) + "</script>\n")
    write(paths[lang].lstrip("/") + "index.html", page_shell(
        lang,
        U(lang, "areas_title", "Service Areas: Electrician in Orlando & Central Florida | Vetra"),
        U(lang, "areas_desc", "Vetra Services is an electrician serving Orlando, Windermere, Winter Park, Dr. Phillips, Lake Nona, Kissimmee, Clermont, Lake Mary and nearby Central Florida cities."),
        paths, body, schema))

# ---------------------------------------------------------------- 404
body = """<section class="page-hero">
  <div class="container" style="text-align:center;max-width:720px">
    <span class="eyebrow">Page not found</span>
    <h1>This page doesn't exist</h1>
    <p class="lead" style="margin-inline:auto">The link may be old or mistyped. Go back to the home page or request your free estimate.</p>
    <div class="hero-actions" style="justify-content:center">
      <a class="btn btn-lime" href="/">Go to home page <svg><use href="#i-arrow"/></svg></a>
      <a class="btn btn-ghost" href="/quote.html">Free estimate</a>
    </div>
  </div>
</section>"""
write("404.html", page_shell("en", "Page not found | Vetra Services", "The page you are looking for does not exist.", {l: L(l, "/") for l in LANGS} | {"en": "/404.html"}, body, "")
      .replace("<head>", '<head>\n  <meta name="robots" content="noindex">', 1))

# ---------------------------------------------------------------- sitemap
urls = []
for page in ("index", "quote"):
    for lang in LANGS:
        alts = "".join(f'\n    <xhtml:link rel="alternate" hreflang="{l}" href="{SITE}{lang_path(page, l)}"/>' for l in LANGS)
        alts += f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{SITE}{lang_path(page, "en")}"/>'
        pr = "1.0" if page == "index" else "0.9"
        urls.append(f"  <url>\n    <loc>{SITE}{lang_path(page, lang)}</loc>{alts}\n    <changefreq>monthly</changefreq>\n    <priority>{pr}</priority>\n  </url>")
for rel, pr in [(f"/services/{x['slug']}/", "0.8") for x in SERVICES] + [("/service-areas/", "0.7")]:
    for lang in LANGS:
        alts = "".join(f'\n    <xhtml:link rel="alternate" hreflang="{l}" href="{SITE}{L(l, rel)}"/>' for l in LANGS)
        alts += f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{SITE}{rel}"/>'
        urls.append(f"  <url>\n    <loc>{SITE}{L(lang, rel)}</loc>{alts}\n    <changefreq>monthly</changefreq>\n    <priority>{pr}</priority>\n  </url>")
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
      + "\n".join(urls) + "\n</urlset>\n")

if MISSING:
    print("\nWARNING: texts without a translation (add them to assets/i18n.js):")
    for m in sorted(MISSING):
        print("  -", m)
