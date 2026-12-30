"""Structured data (schema.org JSON-LD) for the MA Medics website.

Every indexable page receives a connected @graph describing the
organisation, the local business, the website, the page itself and its
breadcrumb trail. Pages opt into additional types through front matter:

    service: <name>        Service offered nationwide by the business
    faq: yes               FAQPage built from the page's <details class="faq-item">
    article: yes           Article, with published / modified dates
    pagetype: <type>       WebPage subtype (AboutPage, ContactPage, CollectionPage)
    audience: <text>       Intended audience of the page and its service or article

Supplementary FAQ sections are WebPageElements with visible questions and answers. URLs are
the clean, extensionless form (/about, /services/probe-repair).
"""
import html
import json
import re

PROVINCES = [
    "Punjab", "Sindh", "Khyber Pakhtunkhwa", "Balochistan",
    "Islamabad Capital Territory", "Gilgit-Baltistan", "Azad Jammu and Kashmir",
]

CITIES = [
    "Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad", "Multan", "Peshawar", "Quetta",
    "Hyderabad", "Gujranwala", "Sialkot", "Bahawalpur", "Sargodha", "Sukkur", "Abbottabad", "Mardan",
]

KNOWS_ABOUT = [
    "Ultrasound machines", "Refurbished ultrasound machines", "Used ultrasound machines",
    "Color Doppler ultrasound", "Ultrasound probes", "Ultrasound transducers",
    "Wireless ultrasound scanners", "Ultrasound probe repair", "Ultrasound machine repair",
    "Ultrasound software", "DICOM and PACS integration", "Ultrasound preventive maintenance",
    "Veterinary ultrasound machines", "Veterinary ultrasound probes", "Rectal linear probes",
    "Bovine and buffalo pregnancy diagnosis ultrasound", "Small animal ultrasound", "Equine ultrasound",
]

CATALOG = {
    "Ultrasound equipment": [
        ("OfferCatalog", "MA Medics stock", "stock.html"),
        ("OfferCatalog", "New and refurbished ultrasound machines", "products/ultrasound-machines.html"),
        ("OfferCatalog", "Ultrasound probes and transducers", "products/probes.html"),
        ("OfferCatalog", "Wireless color Doppler ultrasound scanners", "products/wireless-doppler.html"),
        ("OfferCatalog", "Veterinary ultrasound machines and probes", "veterinary-ultrasound.html"),
    ],
    "Ultrasound services": [
        ("Service", "Ultrasound probe repair", "services/probe-repair.html"),
        ("Service", "Ultrasound machine hardware repair", "services/hardware-repair.html"),
        ("Service", "Ultrasound software services", "services/software-services.html"),
        ("Service", "Doorstep ultrasound maintenance and AMC", "services/doorstep-maintenance.html"),
    ],
}


def clean_path(rel):
    """Public path for a source page: index.html -> '', about.html -> about, a/b.html -> a/b."""
    if rel == "index.html":
        return ""
    if rel.endswith("/index.html"):
        return rel[: -len("index.html")]
    return rel[:-5] if rel.endswith(".html") else rel


# CollectionPages that list a catalog group as their main entity.
LISTINGS = {"products.html": "Ultrasound equipment", "services.html": "Ultrasound services"}


def _text(fragment):
    """Plain text from an HTML fragment, with whitespace collapsed."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def breadcrumbs(body, base):
    """BreadcrumbList items parsed from the page's visible breadcrumb trail."""
    m = re.search(r'<ol class="crumbs">(.*?)</ol>', body, re.S)
    if not m:
        return []
    items = []
    for li in re.findall(r"<li[^>]*>(.*?)</li>", m.group(1), re.S):
        link = re.search(r'href="\{\{root\}\}([^"]*)"', li)
        name = _text(li)
        url = base + "/" + clean_path(link.group(1)) if link else None
        items.append((name, url))
    return items


def faq_entities(body):
    out = []
    for q, a in re.findall(r'<details class="faq-item"[^>]*><summary>(.*?)</summary><div class="faq-body">(.*?)</div></details>', body, re.S):
        out.append({"@type": "Question", "name": _text(q),
                    "acceptedAnswer": {"@type": "Answer", "text": _text(a)}})
    return out


def graph(site, meta, body, rel, canonical, title, extra=None):
    """The page's JSON-LD. `extra` (generated catalogue pages) may supply "main_entity", additional
    "nodes" and a "primary_image" URL."""
    extra = extra or {}
    base = site["url"].rstrip("/")
    org_id, biz_id, web_id = base + "/#organization", base + "/#business", base + "/#website"
    page_id = canonical + "#webpage"
    logo = {"@type": "ImageObject", "url": base + "/assets/img/logo.png", "width": 1536, "height": 1024}
    address = {"@type": "PostalAddress", "streetAddress": site["street"], "addressLocality": site["city"],
               "addressRegion": site["region"], "addressCountry": "PK"}
    area = [{"@type": "Country", "name": "Pakistan"}] + [
        {"@type": "AdministrativeArea", "name": p} for p in PROVINCES] + [
        {"@type": "City", "name": c} for c in CITIES]

    catalog_groups = []
    for group, items in CATALOG.items():
        entries = []
        for kind, name, href in items:
            url = f"{base}/{clean_path(href)}"
            entry = {"@type": kind, "name": name, "url": url}
            if kind == "Service":
                entry["@id"] = url + "#service"
                entry = {"@type": "Offer", "itemOffered": entry}
            entries.append(entry)
        catalog_groups.append({"@type": "OfferCatalog", "name": group, "itemListElement": entries})

    nodes = [
        {
            "@type": "Organization", "@id": org_id, "name": site["name"], "url": base + "/",
            "logo": logo, "image": logo, "email": site["email"], "telephone": site["phone"],
            "sameAs": [site["facebook"]], "slogan": site["tagline"], "address": address,
            "description": "Human and veterinary ultrasound equipment supplier and service provider in Pakistan.",
            "areaServed": {"@type": "Country", "name": "Pakistan"}, "knowsAbout": KNOWS_ABOUT,
            "knowsLanguage": ["en", "ur"],
            "contactPoint": [
                {"@type": "ContactPoint", "telephone": site["phone"], "contactType": "customer enquiries",
                 "email": site["email"],
                 "areaServed": "PK", "availableLanguage": ["English", "Urdu"]},
                {"@type": "ContactPoint", "telephone": site["phone2"], "contactType": "customer enquiries",
                 "areaServed": "PK", "availableLanguage": ["English", "Urdu"]},
            ],
        },
        {
            "@type": "LocalBusiness", "@id": biz_id, "name": site["name"], "url": base + "/",
            "image": logo["url"], "logo": logo, "telephone": site["phone"], "email": site["email"],
            "description": "Supplier of new and refurbished human and veterinary ultrasound machines, ultrasound "
                           "probes and wireless color Doppler scanners in Pakistan, with probe repair, machine "
                           "repair, software services and doorstep maintenance nationwide for hospitals, clinics, "
                           "veterinary practices and livestock farms.",
            "address": address,
            "geo": {"@type": "GeoCoordinates", "latitude": float(site["mapLat"]), "longitude": float(site["mapLng"])},
            "hasMap": site["mapLink"], "currenciesAccepted": "PKR", "slogan": site["tagline"],
            "openingHoursSpecification": [{
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
                "opens": "09:00", "closes": "19:00"}],
            "areaServed": area,
            "knowsAbout": KNOWS_ABOUT,
            "parentOrganization": {"@id": org_id}, "sameAs": [site["facebook"]],
            "hasOfferCatalog": {
                "@type": "OfferCatalog", "name": "Ultrasound equipment and services",
                "itemListElement": catalog_groups,
            },
        },
        {
            "@type": "WebSite", "@id": web_id, "url": base + "/", "name": site["name"],
            "alternateName": site["domain"], "description": site["tagline"],
            "publisher": {"@id": org_id}, "inLanguage": "en-PK", "about": {"@id": biz_id},
        },
    ]

    page = {
        "@type": meta.get("pagetype") or ("FAQPage" if meta.get("faq") == "yes" else "WebPage"),
        "@id": page_id, "url": canonical, "name": title, "description": meta.get("description", ""),
        "isPartOf": {"@id": web_id}, "about": {"@id": biz_id}, "inLanguage": "en-PK",
        "publisher": {"@id": org_id},
    }
    if meta.get("lastmod"):
        page["dateModified"] = meta["lastmod"]
    if meta.get("audience"):
        page["audience"] = {"@type": "Audience", "audienceType": meta["audience"]}
    page_type = page["@type"]
    if page_type == "ItemPage" and extra.get("main_entity"):
        page["about"] = extra["main_entity"]
        page["spatialCoverage"] = {"@type": "Country", "name": "Pakistan"}
    if page_type == "AboutPage":
        page["mainEntity"] = {"@id": org_id}
    elif page_type == "ContactPage":
        page["mainEntity"] = {"@id": biz_id}

    faqs = faq_entities(body)
    if meta.get("faq") == "yes":
        page["mainEntity"] = faqs
    elif faqs:
        nodes.append({"@type": "WebPageElement", "@id": canonical + "#faq", "name": "Frequently asked questions",
                      "isPartOf": {"@id": page_id}, "about": page["about"], "inLanguage": "en-PK",
                      "mainEntity": faqs})
        page["hasPart"] = {"@id": canonical + "#faq"}

    listing = LISTINGS.get(rel)
    if listing:
        page["mainEntity"] = {
            "@type": "ItemList", "name": listing, "itemListOrder": "https://schema.org/ItemListUnordered",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": name,
                                 "url": f"{base}/{clean_path(href)}"}
                                for i, (_, name, href) in enumerate(CATALOG[listing])]}

    if page_type == "CollectionPage" and not listing:
        cards = re.findall(r'<article class="product-card\b[^"]*"[^>]*>(.*?)</article>', body, re.S)
        names = [_text(m[1]) for card in cards if (m := re.search(r"<h3>(.*?)</h3>", card, re.S))]
        if names:
            page["mainEntity"] = {
                "@type": "ItemList", "numberOfItems": len(names), "itemListElement": [
                    {"@type": "ListItem", "position": i, "name": name} for i, name in enumerate(names, 1)],
            }
        if rel == "for-doctors.html":
            specialties = re.findall(r'<article [^>]*id="([^"]+)">.*?<h3>(.*?)</h3>', body, re.S)
            if specialties:
                page["mainEntity"] = {
                    "@type": "ItemList", "name": "Ultrasound equipment by medical specialty",
                    "numberOfItems": len(specialties), "itemListElement": [
                        {"@type": "ListItem", "position": i, "name": _text(name), "url": canonical + "#" + anchor}
                        for i, (anchor, name) in enumerate(specialties, 1)],
                }

    if extra.get("main_entity"):
        page["mainEntity"] = extra["main_entity"]
    if extra.get("primary_image"):
        page["primaryImageOfPage"] = {"@type": "ImageObject", "url": extra["primary_image"]}
    nodes.extend(extra.get("nodes", []))
    if meta.get("keywords"):
        page["keywords"] = meta["keywords"]

    crumbs = breadcrumbs(body, base)
    if crumbs:
        crumbs[-1] = (crumbs[-1][0], canonical)
        page["breadcrumb"] = {"@id": canonical + "#breadcrumb"}
        nodes.append({
            "@type": "BreadcrumbList", "@id": canonical + "#breadcrumb",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u}
                                for i, (n, u) in enumerate(crumbs)],
        })
    nodes.append(page)

    if meta.get("service"):
        nodes.append({
            "@type": "Service", "@id": canonical + "#service", "name": meta["service"],
            "serviceType": meta["service"], "description": meta.get("description", ""), "url": canonical,
            "provider": {"@id": biz_id}, "areaServed": {"@type": "Country", "name": "Pakistan"},
            "audience": {"@type": "Audience", "audienceType": meta.get("audience") or
                         "Hospitals, diagnostic centres, clinics, doctors, veterinarians, animal hospitals and livestock farms"},
            "category": "Medical and veterinary ultrasound equipment service",
            "termsOfService": base + "/terms",
            "availableChannel": {"@type": "ServiceChannel", "servicePhone": {
                "@type": "ContactPoint", "telephone": site["phone"], "contactType": "customer service"},
                "serviceUrl": base + "/book-service"},
        })
        page["mainEntity"] = {"@id": canonical + "#service"}

    if meta.get("article") == "yes":
        page["mainEntity"] = {"@id": canonical + "#article"}
        nodes.append({
            "@type": "Article", "@id": canonical + "#article", "headline": meta.get("headline", meta["title"]),
            "description": meta.get("description", ""), "datePublished": meta["published"],
            "dateModified": meta.get("modified", meta["published"]), "inLanguage": "en-PK",
            "author": {"@type": "Organization", "@id": base + "/about#technical-team",
                       "name": site["name"] + " technical team", "url": base + "/about#technical-team",
                       "parentOrganization": {"@id": org_id}}, "publisher": {"@id": org_id},
            "mainEntityOfPage": {"@id": page_id}, "articleSection": "Guides",
            "url": canonical,
            "audience": page.get("audience") or {"@type": "Audience", "audienceType": "Doctors, clinics, hospitals and veterinary practices in Pakistan"},
        })
        # Editorial comparisons describe equipment, independent of products for sale.
        models = dict.fromkeys(_text(t) for t in re.findall(r'<span data-model>(.*?)</span>', body, re.S))
        sources = re.findall(r'<a data-source href="(https://[^"]+)">(.*?)</a>', body, re.S)
        if models:
            nodes[-1]["author"] = {"@id": org_id}
            nodes[-1]["mentions"] = [{"@type": "Thing", "name": name} for name in models]
        if sources:
            nodes[-1]["citation"] = [{"@type": "CreativeWork", "url": html.unescape(url),
                                      "name": _text(label)} for url, label in sources]

        if meta.get("tags"):
            nodes[-1].update({
                "@type": "BlogPosting", "author": {"@id": org_id},
                "isPartOf": {"@id": base + "/blog#blog"}, "articleSection": meta["tags"][0],
                "keywords": meta["keywords"].split(", "), "wordCount": meta["word_count"],
                "image": base + "/assets/img/ma-medics-share.jpg",
            })

    return '<script type="application/ld+json">' + json.dumps(
        {"@context": "https://schema.org", "@graph": nodes}, ensure_ascii=False).replace("<", r"\u003c") + "</script>"
