"""Structured data (schema.org JSON-LD) for the MA Medics website.

Every indexable page receives a connected @graph describing the
organisation, the local business, the website, the page itself and its
breadcrumb trail. Pages opt into additional types through front matter:

    service: <name>        Service offered nationwide by the business
    faq: yes               FAQPage built from the page's <details class="faq-item">
    article: yes           Article, with published / modified dates
    pagetype: <type>       WebPage subtype (AboutPage, ContactPage, CollectionPage)
    audience: <text>       Audience for the Service node (defaults to human and veterinary)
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
        ("Product", "New and refurbished ultrasound machines", "products/ultrasound-machines.html"),
        ("Product", "Ultrasound probes and transducers", "products/probes.html"),
        ("Product", "Wireless color Doppler ultrasound scanners", "products/wireless-doppler.html"),
        ("Product", "Veterinary ultrasound machines and probes", "veterinary-ultrasound.html"),
    ],
    "Ultrasound services": [
        ("Service", "Ultrasound probe repair", "services/probe-repair.html"),
        ("Service", "Ultrasound machine hardware repair", "services/hardware-repair.html"),
        ("Service", "Ultrasound software services", "services/software-services.html"),
        ("Service", "Doorstep ultrasound maintenance and AMC", "services/doorstep-maintenance.html"),
    ],
}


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
        url = base + "/" + ("" if not link or link.group(1) == "index.html" else link.group(1)) if link else None
        items.append((name, url))
    return items


def faq_entities(body):
    out = []
    for q, a in re.findall(r'<details class="faq-item"[^>]*><summary>(.*?)</summary><div class="faq-body">(.*?)</div></details>', body, re.S):
        out.append({"@type": "Question", "name": _text(q),
                    "acceptedAnswer": {"@type": "Answer", "text": _text(a)}})
    return out


def graph(site, meta, body, rel, canonical, title):
    base = site["url"].rstrip("/")
    org_id, biz_id, web_id = base + "/#organization", base + "/#business", base + "/#website"
    page_id = canonical + "#webpage"
    logo = {"@type": "ImageObject", "url": base + "/assets/img/logo.png", "width": 1536, "height": 1024}
    address = {"@type": "PostalAddress", "streetAddress": site["street"], "addressLocality": site["city"],
               "addressRegion": site["region"], "addressCountry": "PK"}
    area = [{"@type": "Country", "name": "Pakistan"}] + [
        {"@type": "AdministrativeArea", "name": p} for p in PROVINCES] + [
        {"@type": "City", "name": c} for c in CITIES]

    nodes = [
        {
            "@type": "Organization", "@id": org_id, "name": site["name"], "url": base + "/",
            "logo": logo, "email": site["email"], "sameAs": [site["facebook"]],
            "description": "Human and veterinary ultrasound equipment supplier and service provider in Pakistan.",
            "contactPoint": [
                {"@type": "ContactPoint", "telephone": site["phone"], "contactType": "sales",
                 "areaServed": "PK", "availableLanguage": ["English", "Urdu"]},
                {"@type": "ContactPoint", "telephone": site["phone2"], "contactType": "technical support",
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
            "hasMap": site["mapLink"],
            "openingHoursSpecification": [{
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
                "opens": "09:00", "closes": "19:00"}],
            "areaServed": area,
            "knowsAbout": KNOWS_ABOUT,
            "parentOrganization": {"@id": org_id}, "sameAs": [site["facebook"]],
            "hasOfferCatalog": {
                "@type": "OfferCatalog", "name": "Ultrasound equipment and services",
                "itemListElement": [
                    {"@type": "OfferCatalog", "name": group, "itemListElement": [
                        {"@type": "Offer", "itemOffered": {"@type": kind, "name": name, "url": f"{base}/{href}"}}
                        for kind, name, href in items]}
                    for group, items in CATALOG.items()],
            },
        },
        {
            "@type": "WebSite", "@id": web_id, "url": base + "/", "name": site["name"],
            "publisher": {"@id": org_id}, "inLanguage": "en-PK",
        },
    ]

    page = {
        "@type": meta.get("pagetype") or ("FAQPage" if meta.get("faq") == "yes" else "WebPage"),
        "@id": page_id, "url": canonical, "name": title, "description": meta.get("description", ""),
        "isPartOf": {"@id": web_id}, "about": {"@id": biz_id}, "inLanguage": "en-PK",
        "primaryImageOfPage": logo,
    }
    if meta.get("faq") == "yes":
        page["mainEntity"] = faq_entities(body)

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
        })

    if meta.get("article") == "yes":
        nodes.append({
            "@type": "Article", "@id": canonical + "#article", "headline": meta.get("headline", meta["title"]),
            "description": meta.get("description", ""), "datePublished": meta["published"],
            "dateModified": meta.get("modified", meta["published"]), "inLanguage": "en-PK",
            "author": {"@id": org_id}, "publisher": {"@id": org_id}, "image": logo["url"],
            "mainEntityOfPage": {"@id": page_id},
        })

    return '<script type="application/ld+json">' + json.dumps(
        {"@context": "https://schema.org", "@graph": nodes}, ensure_ascii=False) + "</script>"
