#!/usr/bin/env python3
"""Static site builder for the MA Medics website.

Pages live in src/pages as HTML fragments with a front-matter comment.
Each fragment is wrapped in the shared layout, tokens are resolved and the
finished site is written to dist/. Uses only the Python standard library.

Usage:  python3 build.py
Tokens: {{root}}  relative path to the site root
        {{site.KEY}}  value from site.json
        {{icon:NAME}}  inline SVG icon
        {{year}}  current year
"""
import datetime
import hashlib
import html as htmllib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import blog
import catalog
import seo

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
PAGES = SRC / "pages"
DIST = HERE / "dist"
SITE = json.loads((HERE / "site.json").read_text(encoding="utf-8"))
# The domain is the single source for the site URL and any value that
# references {domain}. SITE_DOMAIN in the environment overrides site.json.
SITE["domain"] = os.environ.get("SITE_DOMAIN", SITE["domain"]).strip().lower()
if not SITE["domain"] or "/" in SITE["domain"]:
    raise SystemExit("SITE_DOMAIN must be a bare domain such as mamedics.com")
SITE = {k: v.replace("{domain}", SITE["domain"]) if isinstance(v, str) else v for k, v in SITE.items()}
SITE["url"] = f"https://{SITE['domain']}"

ICONS = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "menu": '<path d="M3 6h18M3 12h18M3 18h18"/>',
    "close": '<path d="M18 6 6 18M6 6l12 12"/>',
    "phone": '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
    "mail": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-10 6L2 7"/>',
    "map": '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "wrench": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
    "chip": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
    "code": '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
    "truck": '<path d="M1 3h15v13H1zM16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>',
    "machine": '<rect x="5" y="2" width="14" height="9" rx="1.5"/><path d="M12 11v2"/><rect x="3" y="13" width="18" height="4" rx="1"/><path d="M7 17v3M17 17v3M5 21h4M15 21h4"/>',
    "convex": '<path d="M12 1v2M9.5 3h5v7l3.5 4.5q-6 4-12 0L9.5 10z"/>',
    "linear": '<path d="M12 1v2M10 3h4v8l3 3v6H7v-6l3-3z"/><path d="M7 18h10"/>',
    "phased": '<path d="M12 1v2M9 3h6v10l1.5 2v5h-9v-5L9 13z"/>',
    "endo": '<path d="M12 1v2M9.5 3h5v7h-5z"/><path d="M11 10h2v10.5a1 1 0 0 1-2 0z"/>',
    "wireless": '<path d="M9.5 10h5v4l2.5 3.5q-5 3-10 0L9.5 14z"/><path d="M8.5 6.5a5 5 0 0 1 7 0M6 4a8.5 8.5 0 0 1 12 0"/>',
    "heart": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/><path d="M3.22 12H9.5l.5-1 2 4.5 2-7 1.5 3.5h5.27"/>',
    "building": '<path d="M3 21h18M5 21V7l7-4 7 4v14"/><path d="M10 9h4M12 7v4M9 21v-5h6v5"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    "report": '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="m9 14 2 2 4-4"/>',
    "calendar": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    "refresh": '<path d="M21 12a9 9 0 0 1-15 6.7L3 16M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5M3 21v-5h5"/>',
    "award": '<circle cx="12" cy="8" r="6"/><path d="M15.5 13 17 22l-5-3-5 3 1.5-9"/>',
    "training": '<path d="M22 10 12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/>',
    "package": '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5M12 13v8"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    "pulse": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "layers": '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>',
    "sliders": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    "network": '<rect x="9" y="2" width="6" height="6" rx="1"/><rect x="2" y="16" width="6" height="6" rx="1"/><rect x="16" y="16" width="6" height="6" rx="1"/><path d="M12 8v4M5 16v-2h14v2"/>',
    "zap": '<path d="M13 2 3 14h9l-1 8 10-12h-9z"/>',
    "eye": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "chat": '<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/>',
    "monitor": '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',
    "tablet": '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M12 18h.01"/>',
    "battery": '<rect x="2" y="7" width="16" height="10" rx="2"/><path d="M22 11v2M6 11v2M10 11v2"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "baby": '<circle cx="12" cy="8" r="5"/><path d="M10 8h.01M14 8h.01M10.5 10.5a2 2 0 0 0 3 0M5 21a7 7 0 0 1 14 0"/>',
    "drop": '<path d="M12 2.7 6.3 9.1a8 8 0 1 0 11.4 0z"/>',
    "cable": '<path d="M4 9a2 2 0 0 1-2-2V5h6v2a2 2 0 0 1-2 2zM3 5V3M7 5V3M19 15a2 2 0 0 1 2 2v2h-6v-2a2 2 0 0 1 2-2zM17 21v-2M21 21v-2"/><path d="M5 9v6a4 4 0 0 0 4 4h0a4 4 0 0 0 4-4V9a4 4 0 0 1 4-4h0a4 4 0 0 1 4 4v6"/>',
    "hdd": '<path d="M22 12H2M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11zM6 16h.01M10 16h.01"/>',
    "keyboard": '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
    "fan": '<circle cx="12" cy="12" r="2"/><path d="M12 10c0-4 1-8 4-8s2 5-2 8M14 12c4 0 8 1 8 4s-5 2-8-2M12 14c0 4-1 8-4 8s-2-5 2-8M10 12c-4 0-8-1-8-4s5-2 8 2"/>',
    "printer": '<path d="M6 9V2h12v7M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>',
    "facebook": '<path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z"/>',
    "paw": '<circle cx="11" cy="4" r="2"/><circle cx="18" cy="8" r="2"/><circle cx="20" cy="16" r="2"/><path d="M9 10a5 5 0 0 1 5 5v3.5a3.5 3.5 0 0 1-6.84 1.045Q6.52 17.48 4.46 16.84A3.5 3.5 0 0 1 5.5 10Z"/>',
    "stethoscope": '<path d="M11 2v2M5 2v2M5 3H4a2 2 0 0 0-2 2v4a6 6 0 0 0 12 0V5a2 2 0 0 0-2-2h-1"/><path d="M8 15a6 6 0 0 0 12 0v-3"/><circle cx="20" cy="10" r="2"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
}


def icon(name):
    if name not in ICONS:
        raise SystemExit(f"Unknown icon: {name}")
    return (f'<svg class="i" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


NAV = [
    ("home", "Home", "index.html", None),
    ("stock", "Stock", "stock.html", None),
    ("products", "Products", "products.html", [
        ("machine", "Ultrasound Machines", "New and refurbished systems", "products/ultrasound-machines.html"),
        ("convex", "Probes and Transducers", "Convex, linear, phased array, TVS", "products/probes.html"),
        ("wireless", "Wireless Doppler", "Brand new handheld scanners", "products/wireless-doppler.html"),
        ("award", "Refurbishment Standard", "How every system is prepared", "refurbishment-standard.html"),
    ]),
    ("services", "Services", "services.html", [
        ("convex", "Probe Repair", "Lens, cable, element and housing", "services/probe-repair.html"),
        ("chip", "Hardware Repair", "Board level system repair", "services/hardware-repair.html"),
        ("code", "Software Services", "All major makes and models", "services/software-services.html"),
        ("truck", "Doorstep Maintenance", "On-site service and contracts", "services/doorstep-maintenance.html"),
    ]),
    ("solutions", "Solutions", "for-doctors.html", [
        ("stethoscope", "For Doctors and Clinics", "Human healthcare by specialty", "for-doctors.html"),
        ("paw", "Veterinary Ultrasound", "Vets, animal hospitals and farms", "veterinary-ultrasound.html"),
        ("package", "Dealers and Vendors", "Trade supply, repairs and buy back", "dealers-and-vendors.html"),
        ("map", "Areas We Serve", "Delivery and service across Pakistan", "service-areas.html"),
        ("report", "Guides and Resources", "Buying, pricing and probe care", "resources.html"),
    ]),
    ("blog", "Blog", "blog.html", None),
    ("about", "About", "about.html", None),
    ("contact", "Contact", "contact.html", None),
]

def logo(cls, height, eager=False):
    """The MA Medics logo artwork, as supplied by the company."""
    width = round(height * 1536 / 1024)
    loading = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return (f'<img class="{cls}" src="{{{{root}}}}assets/img/logo-540.webp" alt="MA Medics" '
            f'width="{width}" height="{height}" decoding="async" {loading}>')


def render_nav(active):
    items = []
    for key, label, href, children in NAV:
        cls = ' class="is-active"' if key == active else ""
        if not children:
            items.append(f'<li{cls}><a class="nav-link" href="{{{{root}}}}{href}">{label}</a></li>')
            continue
        dd = "".join(
            f'<a class="dd-item" href="{{{{root}}}}{h}"><span class="dd-icon">{{{{icon:{ic}}}}}</span>'
            f'<span><strong>{t}</strong><small>{s}</small></span></a>'
            for ic, t, s, h in children)
        items.append(
            f'<li class="has-dd{" is-active" if key == active else ""}">'
            f'<a class="nav-link" href="{{{{root}}}}{href}">{label} {{{{icon:chevron}}}}</a>'
            f'<div class="dd"><div class="dd-inner">{dd}</div></div></li>')
    return "".join(items)


def layout(meta, body, rel):
    base = SITE["url"].rstrip("/")
    canonical = base + "/" + seo.clean_path(rel)
    title = f'{meta["title"]} | {SITE["name"]}' if meta.get("title") else f'{SITE["name"]} | {SITE["tagline"]}'
    body_class = meta.get("bodyclass", "")
    fonts = "" if body_class == "blog-page" else """<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
"""
    guide_css = '<link rel="stylesheet" href="{{root}}assets/css/models.css">' if meta.get("modelguide") == "yes" else ""
    schema = "" if rel == "404.html" else seo.graph(SITE, meta, body, rel, canonical, title, meta.get("extra"))
    og_type = meta.get("ogtype") or ("article" if meta.get("article") == "yes" else "website")
    og_title = htmllib.escape(meta.get("ogtitle") or title)
    og_desc = htmllib.escape(meta.get("ogdescription") or meta.get("description", ""))
    og = meta.get("og") or {"url": f"{base}/assets/img/ma-medics-share.jpg", "type": "image/jpeg",
                            "w": 1200, "h": 630, "alt": "MA Medics logo"}
    og_tags = "".join(f'<meta property="{k}" content="{htmllib.escape(str(v))}">\n' for k, v in (
        ("og:image", og["url"]), ("og:image:secure_url", og["url"]),
        ("og:image:type", og.get("type")), ("og:image:width", og.get("w")),
        ("og:image:height", og.get("h")), ("og:image:alt", og.get("alt"))) if v)
    if meta.get("tags"):
        for key, value in [("published_time", meta["published"]), ("modified_time", meta["modified"]),
                           ("section", meta["tags"][0]), *(("tag", t) for t in meta["tags"])]:
            og_tags += f'<meta property="article:{key}" content="{htmllib.escape(value)}">\n'
    if meta.get("ogprice"):
        og_tags += (f'<meta property="product:price:amount" content="{meta["ogprice"]}">\n'
                    '<meta property="product:price:currency" content="PKR">\n')
    if meta.get("ogavailability"):
        og_tags += f'<meta property="product:availability" content="{meta["ogavailability"]}">\n'
    if meta.get("ogcondition"):
        og_tags += f'<meta property="product:condition" content="{meta["ogcondition"]}">\n'
    keywords = (f'<meta name="keywords" content="{htmllib.escape(meta["keywords"])}">\n'
                if meta.get("keywords") else "")
    wa_link = "https://wa.me/{{site.whatsapp}}"
    if meta.get("watext"):
        wa_link += "?text=" + urllib.parse.quote(meta["watext"], safe="")
    title = htmllib.escape(title)
    desc = htmllib.escape(meta.get("description", ""))
    robots = ('<meta name="robots" content="noindex, follow">' if rel == "404.html" else
              '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">')
    return f"""<!doctype html>
<html lang="en-PK">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta property="og:type" content="{og_type}">
<meta property="og:locale" content="en_PK">
<meta property="og:site_name" content="{SITE['name']}">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{og_desc}">
<meta property="og:url" content="{canonical}">
{og_tags}<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{og_title}">
<meta name="twitter:description" content="{og_desc}">
<meta name="twitter:image" content="{htmllib.escape(og["url"])}">
<meta name="twitter:image:alt" content="{htmllib.escape(og.get("alt") or "")}">
<script src="{{{{root}}}}assets/js/gtm.js"></script>
<script async src="https://www.googletagmanager.com/gtm.js?id={{{{site.gtmId}}}}"></script>
{keywords}{robots}
<link rel="canonical" href="{canonical}">
<link rel="alternate" hreflang="en-pk" href="{canonical}">
<link rel="alternate" hreflang="x-default" href="{canonical}">
<link rel="alternate" type="application/rss+xml" title="MA Medics Blog" href="/blog.xml">
<link rel="sitemap" type="application/xml" title="Sitemap" href="/sitemap.xml">
<meta name="author" content="{SITE['name']}">
<meta name="geo.region" content="PK-PB">
<meta name="geo.placename" content="{SITE['city']}, {SITE['country']}">
<meta name="geo.position" content="{SITE['mapLat']};{SITE['mapLng']}">
<meta name="ICBM" content="{SITE['mapLat']}, {SITE['mapLng']}">
<meta name="format-detection" content="telephone=no">
<meta name="theme-color" content="#000000">
<link rel="icon" href="/favicon.png" sizes="192x192" type="image/png">
<link rel="apple-touch-icon" href="{{{{root}}}}assets/img/apple-touch-icon.png" sizes="180x180">
<link rel="manifest" href="{{{{root}}}}site.webmanifest">
<link rel="preload" as="image" href="{{{{root}}}}assets/img/logo-540.webp" type="image/webp" fetchpriority="high">
{fonts}<link rel="stylesheet" href="{{{{root}}}}assets/css/style.css">{guide_css}
{schema}
</head>
<body class="{body_class}" data-wa="{{{{site.whatsapp}}}}" data-email="{{{{site.email}}}}" data-turnstile="{{{{site.turnstileSiteKey}}}}">
<noscript><iframe src="https://www.googletagmanager.com/ns.html?id={{{{site.gtmId}}}}" height="0" width="0" style="display:none;visibility:hidden" title="Google Tag Manager"></iframe></noscript>
<a class="skip" href="#main">Skip to content</a>
<div class="progress" aria-hidden="true"></div>
<svg class="svg-defs" aria-hidden="true" focusable="false"><defs>
  <linearGradient id="g-brand" gradientUnits="userSpaceOnUse" x1="2" y1="2" x2="22" y2="22"><stop offset="0" stop-color="#14dccf"/><stop offset=".5" stop-color="#57ace2"/><stop offset="1" stop-color="#9b6cf0"/></linearGradient>
  <linearGradient id="g-deep" gradientUnits="userSpaceOnUse" x1="2" y1="2" x2="22" y2="22"><stop offset="0" stop-color="#0a8f88"/><stop offset="1" stop-color="#6a3fd0"/></linearGradient>
</defs></svg>
<div class="topbar">
  <div class="container topbar-inner">
    <div class="tb-group">
      <span class="tb-hide">{{{{icon:map}}}} Head Office: {{{{site.city}}}}</span>
      <span>{{{{icon:truck}}}} Serving all of Pakistan</span>
      <span class="tb-hide tb-wide">{{{{icon:paw}}}} Human and veterinary</span>
      <span class="tb-hide tb-hours">{{{{icon:clock}}}} {{{{site.hours}}}}</span>
    </div>
    <div class="tb-group">
      <a href="tel:{{{{site.phoneHref}}}}">{{{{icon:phone}}}} {{{{site.phone}}}}</a>
      <a class="direct-wa" href="https://wa.me/{{{{site.whatsapp}}}}" target="_blank" rel="noopener" aria-label="Chat with MA Medics on WhatsApp">{{{{icon:chat}}}} WhatsApp</a>
      <a class="tb-hide" href="mailto:{{{{site.email}}}}">{{{{icon:mail}}}} {{{{site.email}}}}</a>
      <a class="tb-hide" href="{{{{site.facebook}}}}" target="_blank" rel="noopener" aria-label="MA Medics on Facebook">{{{{icon:facebook}}}}</a>
    </div>
  </div>
</div>
<header class="site-header" id="top">
  <div class="container header-inner">
    <a class="logo" href="{{{{root}}}}index.html" aria-label="{SITE['name']} home">
      {logo("logo-img", 72, eager=True)}
    </a>
    <nav class="nav" id="site-nav" aria-label="Main">
      <ul class="nav-list">{render_nav(meta.get("nav", ""))}</ul>
      <div class="nav-actions">
        <a class="btn btn-ghost" href="{{{{root}}}}book-service.html">Book a Service</a>
        <a class="btn btn-primary" href="{{{{root}}}}request-quote.html">Request a Quote</a>
      </div>
    </nav>
    <button class="nav-toggle" type="button" aria-controls="site-nav" aria-expanded="false" aria-label="Open menu">
      <span class="when-closed">{{{{icon:menu}}}}</span><span class="when-open">{{{{icon:close}}}}</span>
    </button>
  </div>
</header>
<main id="main">
{body}
</main>
<footer class="site-footer">
  <div class="container">
    <div class="footer-grid">
      <div class="footer-brand">
        <a class="logo logo-light" href="{{{{root}}}}index.html">{logo("logo-img", 120)}</a>
        <p>Supplier of new and refurbished ultrasound systems, transducers and wireless Doppler scanners for human healthcare and veterinary practice, with in-house repair, software and on-site maintenance services across Pakistan. Headquartered in Faisalabad.</p>
        <div class="social">
          <a href="{{{{site.facebook}}}}" target="_blank" rel="noopener me" aria-label="MA Medics on Facebook">{{{{icon:facebook}}}}</a>
          <a href="https://wa.me/{{{{site.whatsapp}}}}" target="_blank" rel="noopener" aria-label="MA Medics on WhatsApp">{{{{icon:chat}}}}</a>
        </div>
      </div>
      <div class="footer-col">
        <h3>Products</h3>
        <a href="{{{{root}}}}products/ultrasound-machines.html">Ultrasound Machines</a>
        <a href="{{{{root}}}}products/probes.html">Probes and Transducers</a>
        <a href="{{{{root}}}}products/wireless-doppler.html">Wireless Doppler</a>
        <a href="{{{{root}}}}stock.html">Stock: Available Now</a>
        <a href="{{{{root}}}}refurbishment-standard.html">Refurbishment Standard</a>
      </div>
      <div class="footer-col">
        <h3>Services</h3>
        <a href="{{{{root}}}}services/probe-repair.html">Probe Repair</a>
        <a href="{{{{root}}}}services/hardware-repair.html">Hardware Repair</a>
        <a href="{{{{root}}}}services/software-services.html">Software Services</a>
        <a href="{{{{root}}}}services/doorstep-maintenance.html">Doorstep Maintenance</a>
      </div>
      <div class="footer-col">
        <h3>Company</h3>
        <a href="{{{{root}}}}about.html">About Us</a>
        <a href="{{{{root}}}}for-doctors.html">For Doctors and Clinics</a>
        <a href="{{{{root}}}}veterinary-ultrasound.html">Veterinary Ultrasound</a>
        <a href="{{{{root}}}}dealers-and-vendors.html">Dealers and Vendors</a>
        <a href="{{{{root}}}}service-areas.html">Areas We Serve</a>
        <a href="{{{{root}}}}blog.html">Ultrasound Blog</a>
        <a href="{{{{root}}}}resources.html">Guides and Resources</a>
        <a href="{{{{root}}}}faq.html">FAQ</a>
        <a href="{{{{root}}}}contact.html">Contact</a>
      </div>
      <div class="footer-col footer-contact">
        <h3>Get in Touch</h3>
        <a href="tel:{{{{site.phoneHref}}}}">{{{{icon:phone}}}} {{{{site.phone}}}}</a>
        <a href="tel:{{{{site.phone2Href}}}}">{{{{icon:phone}}}} {{{{site.phone2}}}}</a>
        <a class="direct-wa" href="https://wa.me/{{{{site.whatsapp}}}}" target="_blank" rel="noopener">{{{{icon:chat}}}} WhatsApp {{{{site.phone}}}}</a>
        <a class="direct-wa" href="https://wa.me/{{{{site.whatsapp2}}}}" target="_blank" rel="noopener">{{{{icon:chat}}}} WhatsApp {{{{site.phone2}}}}</a>
        <a href="mailto:{{{{site.email}}}}">{{{{icon:mail}}}} {{{{site.email}}}}</a>
        <span>{{{{icon:map}}}} {{{{site.street}}}}, {{{{site.region}}}}</span>
        <span>{{{{icon:truck}}}} Service across Pakistan</span>
        <span>{{{{icon:clock}}}} {{{{site.hours}}}}</span>
        <div class="footer-map">
          <iframe title="MA Medics head office location" loading="lazy" referrerpolicy="no-referrer-when-downgrade" src="https://www.google.com/maps/embed?origin=mfe&amp;pb=!1m3!2m1!1s{{{{site.mapLat}}}},{{{{site.mapLng}}}}!6i15"></iframe>
          <a href="{{{{site.mapLink}}}}" target="_blank" rel="noopener">{{{{icon:map}}}} Get Directions</a>
        </div>
      </div>
    </div>
    <nav class="footer-cities" aria-label="Areas we serve">
      <strong>Serving all of Pakistan:</strong>
      <a href="{{{{root}}}}service-areas.html#punjab">Lahore</a>
      <a href="{{{{root}}}}service-areas.html#sindh">Karachi</a>
      <a href="{{{{root}}}}service-areas.html#islamabad">Islamabad</a>
      <a href="{{{{root}}}}service-areas.html#punjab">Rawalpindi</a>
      <a href="{{{{root}}}}service-areas.html#punjab">Faisalabad</a>
      <a href="{{{{root}}}}service-areas.html#punjab">Multan</a>
      <a href="{{{{root}}}}service-areas.html#kpk">Peshawar</a>
      <a href="{{{{root}}}}service-areas.html#balochistan">Quetta</a>
      <a href="{{{{root}}}}service-areas.html#sindh">Hyderabad</a>
      <a href="{{{{root}}}}service-areas.html#punjab">Gujranwala</a>
      <a href="{{{{root}}}}service-areas.html#punjab">Sialkot</a>
      <a href="{{{{root}}}}service-areas.html#punjab">Bahawalpur</a>
      <a href="{{{{root}}}}service-areas.html">All cities</a>
    </nav>
    <div class="footer-bottom">
      <p>&copy; {{{{year}}}} {SITE['name']}. All rights reserved.</p>
      <nav class="footer-legal" aria-label="Policies and site links">
        <a href="{{{{root}}}}warranty.html">Warranty Policy</a>
        <a href="{{{{root}}}}terms.html">Terms and Conditions</a>
        <a href="{{{{root}}}}privacy-policy.html">Privacy Policy</a>
        <a href="/blog">Blog</a>
        <a href="{{{{root}}}}sitemap.html">Sitemap</a>
        <a href="/sitemap.xml" download="mamedics-sitemap.xml" type="application/xml">Download XML Sitemap</a>
      </nav>
    </div>
    <p class="disclaimer">Toshiba, Canon, GE, Hitachi, Aloka, Fujifilm, Siemens, Mindray, SonoScape, Chison and other names are trademarks of their respective owners. {SITE['name']} is an independent supplier and service provider and is not affiliated with or authorised by these manufacturers unless stated in writing.</p>
  </div>
</footer>
<a class="to-top" href="#top" aria-label="Back to top">{{{{icon:up}}}}</a>
<a class="wa-float" href="{wa_link}" target="_blank" rel="noopener" aria-label="Chat on WhatsApp">{{{{icon:chat}}}}</a>
<script src="{{{{root}}}}assets/js/main.js" defer></script>
</body>
</html>
"""


ASSET_REF = re.compile(r'((?:href|src)="[^"]*?)((?:assets/[^"?#]+|favicon\.ico))"')


def fingerprint(html, rel):
    """Append a content hash to local asset URLs so caches refresh when files change."""
    def sub(m):
        target = (DIST / rel).parent / (m.group(1).split('"', 1)[1] + m.group(2))
        if m.group(1).split('"', 1)[1].startswith("/"):
            target = DIST / (m.group(1).split('"', 1)[1].lstrip("/") + m.group(2))
        try:
            digest = hashlib.sha256(target.resolve().read_bytes()).hexdigest()[:10]
        except OSError:
            return m.group(0)
        return f'{m.group(1)}{m.group(2)}?v={digest}"'
    return ASSET_REF.sub(sub, html)


TOKEN = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")


def resolve(html, root, rel):
    def sub(m):
        key = m.group(1)
        if key == "root":
            return root
        if key == "year":
            return str(datetime.date.today().year)
        if key.startswith("icon:"):
            return icon(key[5:])
        if key.startswith("site."):
            k = key[5:]
            if k not in SITE:
                raise SystemExit(f"{rel}: unknown site key {k}")
            return SITE[k]
        raise SystemExit(f"{rel}: unknown token {{{{{key}}}}}")
    # Two passes: layout tokens may expand into icon tokens.
    return TOKEN.sub(sub, TOKEN.sub(sub, html))


def parse(text, rel):
    m = re.match(r"\s*<!--(.*?)-->", text, re.S)
    if not m:
        raise SystemExit(f"{rel}: missing front matter comment")
    meta = {}
    for line in m.group(1).strip().splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    return meta, text[m.end():]


LOCAL_PAGE_LINK = re.compile(r'(href=")((?:\./|(?:\.\./)+|/)?)([^"#?:]*?)\.html((?:[?#][^"]*)?)"')


def clean_links(html):
    """Drop .html from internal page links: /about, ../services/probe-repair, ./ for the home page."""
    def sub(m):
        prefix, path, tail = m.group(2), m.group(3), m.group(4)
        # Form selections are UI state. Point every crawler at the clean form URL.
        if path in ("book-service", "request-quote") and tail.startswith("?"):
            tail = "#prefill=" + tail[1:]
        if path == "index" or path.endswith("/index"):
            path = path[:-5]
            return f'{m.group(1)}{prefix or "./"}{path}{tail}"'
        return f'{m.group(1)}{prefix}{path}{tail}"'
    return LOCAL_PAGE_LINK.sub(sub, html)


# Commit dates per source file. Builds from a git checkout record them here so a later build
# from a plain copy (the admin panel's rebuild on the server) keeps the same lastmod dates.
LASTMOD_CACHE = HERE / ".lastmod.json"
try:
    _LASTMODS = json.loads(LASTMOD_CACHE.read_text(encoding="utf-8"))
except (OSError, ValueError):
    _LASTMODS = {}
_LASTMODS_SEEN = {}


def last_modified(path, meta):
    """Front matter 'modified' wins, then the file's last git commit date, then its mtime."""
    if meta.get("modified"):
        return meta["modified"]
    key = path.relative_to(HERE).as_posix()
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(path)], cwd=HERE,
                             capture_output=True, text=True, timeout=10).stdout.strip()
        if out:
            _LASTMODS_SEEN[key] = out
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    if key in _LASTMODS:
        _LASTMODS_SEEN[key] = _LASTMODS[key]
        return _LASTMODS[key]
    return datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()


# Human sitemap groups: (heading, [rel paths]). Pages not listed fall into "More".
SITEMAP_GROUPS = [
    ("Main pages", ["index.html", "products.html", "services.html", "about.html", "contact.html"]),
    ("Ultrasound products", ["products/ultrasound-machines.html", "products/probes.html",
                             "products/wireless-doppler.html", "stock.html",
                             "refurbishment-standard.html"]),
    ("Stock", []),  # filled with the published products at build time
    ("Repair and maintenance services", ["services/probe-repair.html", "services/hardware-repair.html",
                                         "services/software-services.html", "services/doorstep-maintenance.html"]),
    ("Solutions", ["for-doctors.html", "veterinary-ultrasound.html", "dealers-and-vendors.html",
                   "service-areas.html"]),
    ("Guides and answers", ["resources.html", "resources/ultrasound-machine-buying-guide.html",
                            "resources/ultrasound-machine-models.html",
                            "resources/ultrasound-machine-price-guide.html",
                            "resources/ultrasound-probe-care-guide.html", "faq.html"]),
    ("Ultrasound blog", []),
    ("Quotes and bookings", ["request-quote.html", "book-service.html"]),
    ("Policies", ["warranty.html", "terms.html", "privacy-policy.html"]),
]

SITEMAP_META = {
    "title": "Sitemap",
    "description": "Every page on the MA Medics website: human and veterinary ultrasound machines, probes, "
                   "repair services, guides, FAQs, quotes and policies.",
    "nav": "",
    "bodyclass": "",
}


def sitemap_body(pages):
    by_rel = {rel: meta for rel, meta, _ in pages}
    listed, groups = set(), []
    for heading, rels in SITEMAP_GROUPS:
        items = [r for r in rels if r in by_rel]
        listed.update(items)
        groups.append((heading, items))
    rest = [r for r in by_rel if r not in listed and r not in ("404.html", "sitemap.html")]
    groups = [(h, items) for h, items in groups if items]
    if rest:
        groups.append(("More", rest))
    cards = []
    for heading, rels in groups:
        links = "".join(
            f'<li><a href="{{{{root}}}}{r}"><strong>{htmllib.escape(by_rel[r].get("title") or SITE["name"])}</strong></a>'
            f'<small>{htmllib.escape(by_rel[r].get("description", ""))}</small></li>' for r in rels)
        cards.append(f'<div class="sitemap-group reveal"><h2>{heading}</h2><ul class="sitemap-list">{links}</ul></div>')
    return f"""
<section class="page-hero">
  <div class="container">
    <nav aria-label="Breadcrumb"><ol class="crumbs"><li><a href="{{{{root}}}}index.html">Home</a></li><li aria-current="page">Sitemap</li></ol></nav>
    <h1>Sitemap</h1>
    <p class="lead">Every page on the {SITE['name']} website in one place. Search engines and AI assistants can use the
    <a href="/sitemap.xml">XML sitemap</a> and the <a href="/llms.txt">llms.txt summary</a>.</p>
    <p><a class="btn btn-outline" href="/sitemap.xml" download="mamedics-sitemap.xml" type="application/xml">Download XML Sitemap {{{{icon:arrow}}}}</a></p>
  </div>
</section>
<section class="section">
  <div class="container sitemap-grid">{"".join(cards)}</div>
</section>
"""


def page_text(body):
    """Readable plain text of a page body for llms-full.txt."""
    body = re.sub(r"<(script|style|svg|form|nav)\b.*?</\1>", " ", body, flags=re.S)
    body = re.sub(r"<h([1-3])[^>]*>(.*?)</h\1>", lambda m: "\n\n" + "#" * (int(m.group(1)) + 1) + " "
                  + re.sub(r"<[^>]+>", "", m.group(2)).strip() + "\n", body, flags=re.S)
    body = re.sub(r"<summary>(.*?)</summary>", r"\n\nQ: \1\nA: ", body, flags=re.S)
    body = re.sub(r"<li[^>]*>", "\n- ", body)
    body = re.sub(r"</(p|li|div|section|ul|ol|details|tr)>", "\n", body)
    body = re.sub(r"<[^>]+>", " ", body)
    body = htmllib.unescape(body)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in body.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def write_llms(pages, base):
    by_rel = {rel: meta for rel, meta, _ in pages}
    def line(r):
        m = by_rel[r]
        return f"- [{m.get('title') or SITE['name']}]({base}/{seo.clean_path(r)}): {m.get('description', '')}"
    sections = []
    for heading, rels in SITEMAP_GROUPS:
        if heading == "Stock":
            items = catalog.llms_lines(PRODUCTS, base)
        else:
            items = [line(r) for r in rels if r in by_rel]
        if items:
            sections.append(f"## {heading}\n\n" + "\n".join(items))
    facts = f"""# {SITE['name']}

> {SITE['name']} supplies new and refurbished human and veterinary ultrasound machines, ultrasound probes
> (transducers) and wireless color Doppler scanners in Pakistan, and repairs and maintains them nationwide:
> probe repair, board level hardware repair, software and DICOM services, and doorstep maintenance (AMC).

Key facts:

- Serves human healthcare (hospitals, diagnostic centres, clinics, doctors) and veterinary practice
  (vets, animal hospitals, dairy and livestock farms, equine practices, veterinary universities).
- Head office: {SITE['street']}, {SITE['region']}, {SITE['country']}. Sales and service across all of Pakistan.
- Phone and WhatsApp: {SITE['phone']} and {SITE['phone2']}. Email: {SITE['email']}.
- Hours: {SITE['hours']} (Pakistan Standard Time).
- Prices are quoted per configuration; request a quote at {base}/request-quote. Book repairs at {base}/book-service.
- Stock: ultrasound machines, probes and scanners at the {SITE['city']} office, with availability and quote options: {base}/stock
- Independent supplier and service provider; not affiliated with equipment manufacturers unless stated in writing.
"""
    (DIST / "llms.txt").write_text(facts + "\n" + "\n\n".join(sections)
                                    + f"\n\n## Optional\n\n- [Full text of every page]({base}/llms-full.txt)\n",
                                    encoding="utf-8")
    full = [facts]
    for rel, meta, body in pages:
        if rel == "404.html":
            continue
        full.append(f"\n---\n\n# {meta.get('title') or SITE['name']}\n\nURL: {base}/{seo.clean_path(rel)}\n\n"
                    f"{meta.get('description', '')}\n\n{page_text(resolve(body, '/', rel))}\n")
    (DIST / "llms-full.txt").write_text("".join(full), encoding="utf-8")


ROBOTS_AI_AGENTS = [
    "Googlebot", "Bingbot", "Applebot", "DuckDuckBot", "YandexBot",
    "OAI-SearchBot", "ChatGPT-User",
    "Claude-SearchBot", "Claude-User",
    "PerplexityBot", "Perplexity-User",
    "MistralAI-User", "DuckAssistBot",
]


def write_robots(base):
    rules = "Allow: /\nDisallow: /api/\nDisallow: /admin/\nDisallow: /404\n"
    agents = "".join(f"User-agent: {a}\n" for a in ROBOTS_AI_AGENTS)
    (DIST / "robots.txt").write_text(
        f"# {SITE['name']}: {base}/\n"
        "# Search engines and AI answer engines are welcome to crawl, index and cite this site.\n"
        "# Business systems (erp., webmail.) are separate hosts with their own robots.txt that block all crawling.\n\n"
        f"User-agent: *\n{rules}\n"
        f"# Named search and AI assistant crawlers\n{agents}{rules}\n"
        f"Sitemap: {base}/sitemap.xml\n", encoding="utf-8")


def video_sitemap_entry(video):
    """Keep the sitemap in sync with the visible video and its VideoObject."""
    source = ("content_loc", video["contentUrl"]) if video.get("contentUrl") else ("player_loc", video["embedUrl"])
    fields = [("thumbnail_loc", video["thumbnailUrl"]), ("title", video["name"]),
              ("description", video["description"]), source]
    return ("    <video:video>\n"
            + "".join(f"      <video:{tag}>{htmllib.escape(value)}</video:{tag}>\n" for tag, value in fields)
            + "    </video:video>\n")


def write_sitemap(urls, images=None, videos=None):
    images = dict(images or {})
    videos = videos or {}
    images.setdefault(SITE["url"] + "/", [f"{SITE['url']}/assets/img/logo.png"])
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1" '
        'xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">\n'
        + "".join(
            f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{m}</lastmod>\n"
            + "".join(f"    <image:image><image:loc>{htmllib.escape(i)}</image:loc></image:image>\n"
                      for i in images.get(u, [])[:20])
            + "".join(video_sitemap_entry(v) for v in videos.get(u, []))
            + "  </url>\n" for u, m in urls)
        + "</urlset>\n", encoding="utf-8")


PRODUCTS = []  # published catalogue products, loaded in main()
CATALOG_TOKEN = re.compile(r"\{\{catalog:([a-z]+)\}\}")


def main():
    global PRODUCTS
    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(SRC / "assets", DIST / "assets")
    shutil.copy2(SRC / "favicon.ico", DIST / "favicon.ico")
    shutil.copy2(SRC / "assets/img/icon-192.png", DIST / "favicon.png")
    (DIST / "site.webmanifest").write_text(json.dumps({
        "name": SITE["name"],
        "short_name": SITE["name"],
        "description": SITE["tagline"],
        "icons": [
            {"src": "/assets/img/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/assets/img/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
        "theme_color": "#000000",
        "background_color": "#000000",
        "display": "standalone",
        "start_url": "/",
        "lang": "en-PK",
    }, indent=2) + "\n", encoding="utf-8")
    base = SITE["url"].rstrip("/")

    faq_path = SRC / "partials" / "ultrasound-faq.html"
    faq_library = faq_path.read_text(encoding="utf-8")
    faq_modified = last_modified(faq_path, {})
    # Stock from the admin panel's catalogue (CATALOG_DIR)
    cat_dir = catalog.catalog_dir()
    store = catalog.read_store(cat_dir)
    PRODUCTS = catalog.published(cat_dir, store=store)
    posts = blog.published(store)
    blog_mod = max([last_modified(HERE / "blog.py", {}), store.get("blog_modified", "")[:10]]
                   + [p["updated_at"][:10] for p in posts])
    blog.write_feed(posts, base, DIST)
    if (cat_dir / "media").is_dir():
        # Production serves /media/ from the catalogue directly (nginx); the link serves local previews.
        (DIST / "media").symlink_to((cat_dir / "media").resolve(), target_is_directory=True)
    catalog_mod = max((catalog.lastmod(p) for p in PRODUCTS), default=None)
    pages = []  # (rel, meta, body)
    for path in sorted(PAGES.rglob("*.html")):
        rel = path.relative_to(PAGES).as_posix()
        meta, body = parse(path.read_text(encoding="utf-8"), rel)
        meta["lastmod"] = last_modified(path, meta)
        if "{{faq-library}}" in body:
            body = body.replace("{{faq-library}}", faq_library)
            meta["lastmod"] = max(meta["lastmod"], faq_modified)
        if CATALOG_TOKEN.search(body):
            body = CATALOG_TOKEN.sub(lambda m: catalog.embed(m.group(1), PRODUCTS, SITE), body)
            if catalog_mod:
                meta["lastmod"] = max(meta["lastmod"], catalog_mod)
        highlights = blog.highlights(posts, rel)
        if highlights:
            body += highlights
            meta["lastmod"] = max(meta["lastmod"], blog_mod)
        pages.append((rel, meta, body))

    template_mod = last_modified(HERE / "catalog.py", {})
    meta, body, extra = catalog.listing_page(PRODUCTS, SITE)
    meta["extra"] = extra
    meta["lastmod"] = max(filter(None, [meta["lastmod"], template_mod]))
    pages.append((catalog.LISTING_REL, meta, body))
    sitemap_images = {}
    sitemap_videos = {}
    for product in PRODUCTS:
        meta, body, extra = catalog.product_page(product, PRODUCTS, SITE)
        meta["lastmod"] = max(meta["lastmod"], template_mod)
        meta["extra"] = extra
        pages.append((catalog.rel_path(product), meta, body))
        product_url = base + "/" + seo.clean_path(catalog.rel_path(product))
        sitemap_images[product_url] = [u for u, _ in catalog.sitemap_images(product, base)]
        sitemap_videos[product_url] = [n for n in extra["nodes"] if n["@type"] == "VideoObject"]
    pages.append(blog.listing(posts, base, blog_mod))
    routes = {"/" + seo.clean_path(rel) for rel, _, _ in pages if rel != "404.html"}
    routes.update("/blog/" + p["slug"] for p in posts)
    pages.extend(blog.article(p, posts, routes, SITE, PRODUCTS) for p in posts)
    for i, (heading, _) in enumerate(SITEMAP_GROUPS):
        if heading == "Ultrasound blog":
            SITEMAP_GROUPS[i] = (heading, ["blog.html"] + [f"blog/{p['slug']}.html" for p in posts])
        if heading == "Stock":
            SITEMAP_GROUPS[i] = (heading, [catalog.rel_path(p) for p in PRODUCTS])
    sitemap_meta = dict(SITEMAP_META, lastmod=max(m["lastmod"] for _, m, _ in pages))
    pages.append(("sitemap.html", sitemap_meta, sitemap_body(pages)))

    urls = []  # (url, lastmod)
    for rel, meta, body in pages:
        # The error page is served at arbitrary URLs, so it links from the site root.
        root = "/" if rel == "404.html" else ("../" * rel.count("/") or "./")
        html = resolve(layout(meta, body, rel), root, rel)
        if "—" in html or "–" in html:
            raise SystemExit(f"{rel}: contains an em or en dash")
        out = DIST / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(clean_links(fingerprint(html, rel)), encoding="utf-8")
        if rel != "404.html":
            urls.append((base + "/" + seo.clean_path(rel), meta["lastmod"]))

    # Home page first, then the rest in path order.
    urls.sort(key=lambda u: (u[0] != base + "/", u[0]))
    write_sitemap(urls, sitemap_images, sitemap_videos)
    write_robots(base)
    write_llms(pages, base)
    if SITE.get("indexNowKey"):
        (DIST / f"{SITE['indexNowKey']}.txt").write_text(SITE["indexNowKey"], encoding="utf-8")
    # The catalogue revision this build published (read by the admin panel; nginx hides dotfiles).
    (DIST / ".catalog-revision").write_text(str(store.get("revision", 0)), encoding="utf-8")
    merged = {**_LASTMODS, **_LASTMODS_SEEN}
    if merged != _LASTMODS:
        try:
            LASTMOD_CACHE.write_text(json.dumps(merged, indent=0, sort_keys=True), encoding="utf-8")
        except OSError:
            pass
    print(f"Built {len(urls) + 1} pages into {DIST} ({len(PRODUCTS)} stock products)")


if __name__ == "__main__":
    main()
