"""Stock: the product catalogue managed in the website admin panel.

The admin service (admin/catalog_admin.py) stores products in
CATALOG_DIR/products.json and their pictures and videos in CATALOG_DIR/media.
The site build (build.py) reads the same file and generates:

    /stock            listing with filters, search and sorting (main menu: Stock)
    /stock/<slug>     one page per published product
    (old /available-products addresses redirect permanently in nginx)
    stock sections on the home, products and category pages
    Product, Offer, VideoObject, FAQ and ItemList structured data,
    sitemap image entries and llms.txt lines for every product

Shared by both programs so validation, keyword suggestions and the public
pages can never disagree. Standard library only.
"""
import datetime
import html
import json
import os
import re
import unicodedata
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEDIA_URL = "/media/products/"
LISTING_REL = "stock.html"
PRODUCT_DIR = "stock"

CATEGORIES = {
    "machine": {"label": "Ultrasound Machines", "short": "Machines", "noun": "ultrasound machine",
                "icon": "machine", "page": "products/ultrasound-machines.html"},
    "probe": {"label": "Ultrasound Probes", "short": "Probes", "noun": "ultrasound probe",
              "icon": "convex", "page": "products/probes.html"},
    "wireless": {"label": "Wireless Ultrasound Scanners", "short": "Wireless", "noun": "wireless ultrasound scanner",
                 "icon": "wireless", "page": "products/wireless-doppler.html"},
    "accessory": {"label": "Accessories and Parts", "short": "Accessories", "noun": "ultrasound accessory",
                  "icon": "package", "page": None},
}
CONDITIONS = {
    "new": {"label": "Brand New", "schema": "https://schema.org/NewCondition", "tag": "tag-new"},
    "refurbished": {"label": "Refurbished", "schema": "https://schema.org/RefurbishedCondition", "tag": "tag-refurb"},
    "used": {"label": "Used", "schema": "https://schema.org/UsedCondition", "tag": "tag-teal"},
}
AVAILABILITY = {
    "in_stock": {"label": "In stock", "schema": "https://schema.org/InStock"},
    "on_order": {"label": "Available on order", "schema": "https://schema.org/BackOrder"},
    "sold": {"label": "Sold", "schema": "https://schema.org/SoldOut"},
}
APPLICATIONS = {
    "human": "Human healthcare",
    "veterinary": "Veterinary",
    "both": "Human and veterinary",
}
DELIVERY_CITIES = "Lahore, Karachi, Islamabad, Rawalpindi, Multan, Peshawar, Quetta"
MAX_KEYWORDS = 30

LIMITS = {
    "title": 90, "slug": 80, "brand": 40, "model": 60, "sku": 40, "summary": 300, "description": 8000,
    "warranty": 160, "price_note": 160, "promo_label": 40, "seo_title": 70, "seo_description": 170,
    "highlight": 160, "spec_label": 60, "spec_value": 200, "keyword": 80, "faq_q": 200, "faq_a": 1200,
    "alt": 160, "video_title": 120,
}
MAX_PRICE = 1_000_000_000


# ---------------------------------------------------------------- text helpers

CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value, limit, multiline=False):
    """Trim, strip control characters and replace em and en dashes (the site never uses them)."""
    text = CONTROL_RE.sub("", str(value or "")).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?<=\d)\s*[–—]\s*(?=\d)", " to ", text)
    text = re.sub(r"\s*[–—]\s*", ", ", text)
    if not multiline:
        text = re.sub(r"\s+", " ", text)
    else:
        text = "\n".join(line.rstrip() for line in text.split("\n"))
        text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:limit].strip()


def slugify(text, limit=LIMITS["slug"]):
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text[:limit].rstrip("-")


def esc(value):
    """HTML-escape user text and neutralise build tokens ({{...}})."""
    return html.escape(str(value or "")).replace("{", "&#123;").replace("}", "&#125;")


def money(value):
    return f"PKR {int(value):,}"


BROCHURE = re.compile(
    r"^[ \t]*\[([^\[\]\r\n]{1,150})\]\((" + re.escape(MEDIA_URL) +
    r"[a-z0-9][a-z0-9-]{0,90}\.pdf)\)[ \t]*$", re.M
)


def plain(text):
    """User markup (see render_markup) as plain text, for descriptions and structured data."""
    text = BROCHURE.sub(r"\1", str(text or ""))
    text = re.sub(r"^\s*(##\s*|[-*]\s+)", "", text, flags=re.M)
    return re.sub(r"\s+", " ", text.replace("**", "")).strip()


def shorten(text, limit):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit + 1].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return cut + "..."


def render_markup(text):
    """Small, safe text format used in the admin panel description box.

    Blank line: new paragraph. "## Heading": subheading. Lines starting with "- ": bullet list.
    **bold**. A standalone [label](/media/products/file.pdf) downloads a local brochure.
    Everything else is escaped.
    """
    out = []
    for block in re.split(r"\n\s*\n", str(text or "").strip()):
        lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
        if not lines:
            continue
        if lines[0].startswith("##"):
            out.append(f"<h3>{_inline(lines.pop(0).lstrip('#').strip())}</h3>")
            if not lines:
                continue
        # Consecutive "- " lines become a list; other lines become paragraphs with line breaks.
        run, para = [], []
        def flush():
            if para:
                out.append("<p>" + "<br>".join(_inline(l) for l in para) + "</p>")
                para.clear()
            if run:
                out.append('<ul class="checklist">' + "".join(f"<li>{_inline(l)}</li>" for l in run) + "</ul>")
                run.clear()
        for line in lines:
            pdf = BROCHURE.fullmatch(line)
            if pdf:
                flush()
                label, url = pdf.groups()
                out.append(f'<p><a class="btn btn-secondary" href="{esc(url)}" download>{esc(label)}</a></p>')
                continue
            m = re.match(r"[-*]\s+(.*)", line)
            if m:
                if para:
                    flush()
                run.append(m.group(1))
            else:
                if run:
                    flush()
                para.append(line)
        flush()
    return "\n".join(out)


def _inline(text):
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(text))


# ---------------------------------------------------------------- validation

def _int_or_none(value):
    if value in (None, ""):
        return None
    try:
        number = int(round(float(str(value).replace(",", "").strip())))
    except ValueError:
        raise ValueError("Prices must be whole numbers in PKR.")
    if number < 0 or number > MAX_PRICE:
        raise ValueError("Price is out of range.")
    return number


def _date_or_none(value):
    value = str(value or "").strip()
    if not value:
        return None
    try:
        return datetime.date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError("Promotion end date must be a valid date.")


def normalize(data, existing=None):
    """Validate an edited product from the admin panel. Returns (product, errors, warnings).

    `existing` is the stored product (or None for a new one). Media lists are not
    edited here except for order and alt text, which must refer to stored items.
    """
    errors, warnings = [], []
    old = existing or {}
    p = dict(old)
    p["title"] = clean_text(data.get("title"), LIMITS["title"])
    if len(p["title"]) < 3:
        errors.append("Add a product title.")
    # The web address is fixed once published: search engines and shared WhatsApp links already use it.
    slug = old["slug"] if old.get("ever_published") and old.get("slug") else slugify(data.get("slug") or p["title"])
    p["slug"] = slug
    if not slug:
        errors.append("The web address needs letters or numbers.")
    for key, choices, default in (("category", CATEGORIES, "machine"), ("condition", CONDITIONS, "new"),
                                  ("availability", AVAILABILITY, "in_stock"), ("application", APPLICATIONS, "both")):
        value = str(data.get(key) or default)
        if value not in choices:
            errors.append(f"Unknown {key}.")
            value = default
        p[key] = value
    for key in ("brand", "model", "sku", "warranty", "price_note", "promo_label", "seo_title", "seo_description"):
        p[key] = clean_text(data.get(key), LIMITS[key])
    p["summary"] = clean_text(data.get("summary"), LIMITS["summary"])
    p["description"] = clean_text(data.get("description"), LIMITS["description"], multiline=True)
    p["status"] = "published" if data.get("status") == "published" else "draft"
    p["featured"] = bool(data.get("featured"))
    p["show_compare"] = bool(data.get("show_compare"))
    try:
        p["price"] = _int_or_none(data.get("price"))
        p["compare_price"] = _int_or_none(data.get("compare_price"))
    except ValueError as exc:
        errors.append(str(exc))
        p["price"], p["compare_price"] = old.get("price"), old.get("compare_price")
    try:
        p["promo_ends"] = _date_or_none(data.get("promo_ends"))
    except ValueError as exc:
        errors.append(str(exc))
        p["promo_ends"] = old.get("promo_ends")
    if p["show_compare"]:
        if not p["price"] or not p["compare_price"]:
            errors.append("To show a cut-off price, enter both the price and the original price.")
        elif p["compare_price"] <= p["price"]:
            errors.append("The cut-off (original) price must be higher than the selling price.")

    p["highlights"] = [h for h in (clean_text(x, LIMITS["highlight"]) for x in _list(data.get("highlights")))
                       if h][:12]
    specs = []
    for row in _list(data.get("specs"))[:40]:
        if isinstance(row, dict):
            label = clean_text(row.get("label"), LIMITS["spec_label"])
            value = clean_text(row.get("value"), LIMITS["spec_value"])
            if label and value:
                specs.append({"label": label, "value": value})
    p["specs"] = specs
    seen, keywords = set(), []
    for kw in _list(data.get("keywords")):
        kw = clean_text(kw, LIMITS["keyword"]).strip(" ,;")
        if kw and kw.lower() not in seen:
            seen.add(kw.lower())
            keywords.append(kw)
    p["keywords"] = keywords[:MAX_KEYWORDS]
    faqs = []
    for row in _list(data.get("faqs"))[:15]:
        if isinstance(row, dict):
            q = clean_text(row.get("q"), LIMITS["faq_q"])
            a = clean_text(row.get("a"), LIMITS["faq_a"])
            if q and a:
                faqs.append({"q": q, "a": a})
    p["faqs"] = faqs

    # Media: only reorder and alt/title edits of stored items.
    stored_images = {i["id"]: i for i in old.get("images", [])}
    images = []
    for row in _list(data.get("images")):
        if isinstance(row, dict) and row.get("id") in stored_images:
            img = dict(stored_images.pop(row["id"]))
            img["alt"] = clean_text(row.get("alt"), LIMITS["alt"])
            images.append(img)
    images.extend(stored_images.values())
    p["images"] = images
    stored_videos = {v["id"]: v for v in old.get("videos", [])}
    videos = []
    for row in _list(data.get("videos")):
        if isinstance(row, dict) and row.get("id") in stored_videos:
            vid = dict(stored_videos.pop(row["id"]))
            vid["title"] = clean_text(row.get("title"), LIMITS["video_title"])
            videos.append(vid)
    videos.extend(stored_videos.values())
    p["videos"] = videos

    if p["status"] == "published":
        if not p["images"]:
            errors.append("Upload at least one picture (the first picture is the thumbnail) before publishing.")
        if len(p["summary"]) < 40:
            errors.append("Write a short summary of at least 40 characters before publishing.")
        if len(plain(p["description"])) < 150:
            errors.append("Write a product description of at least 150 characters before publishing.")
    if not p["price"]:
        warnings.append("No price: the page will say \"Price on request\" and Google cannot show a price.")
    if p["seo_title"] and len(p["seo_title"]) > 50:
        warnings.append("Search title is over 50 characters; Google may shorten it.")
    return p, errors, warnings


def _list(value):
    return value if isinstance(value, list) else []


def default_alt(p, index):
    cond = CONDITIONS[p.get("condition", "new")]["label"].lower()
    noun = CATEGORIES[p.get("category", "machine")]["noun"]
    if index == 0:
        return f"{p.get('title', '')}, {cond} {noun} for sale in Pakistan"
    return f"{p.get('title', '')} {noun}, view {index + 1}"


# ---------------------------------------------------------------- keywords

PROBE_TYPES = [
    ("micro convex", "micro convex probe"), ("microconvex", "micro convex probe"),
    ("convex", "convex probe"), ("curvilinear", "convex probe"), ("linear", "linear probe"),
    ("phased", "phased array probe"), ("cardiac", "cardiac probe"), ("transvaginal", "TVS probe"),
    ("tvs", "TVS probe"), ("endocavity", "endocavity probe"), ("rectal", "rectal linear probe"),
    ("4d", "4D volume probe"), ("volume", "4D volume probe"), ("tee", "TEE probe"),
]


def suggest_keywords(p):
    """Stock search aliases drawn from the item itself, subject to editor review."""
    title = clean_text(p.get("title"), LIMITS["title"])
    model = clean_text(p.get("model"), LIMITS["model"])
    kws = [re.sub(r"[ -]+", "", model)] if model else []
    if p.get("category") == "probe":
        kws.append("transducer")
        kws.extend(label for key, label in PROBE_TYPES if re.search(rf"\b{key}\b", f"{title} {model}".lower()))
    if p.get("category") == "machine":
        kws.extend(["sonography", "USG"])
    if p.get("category") == "wireless":
        kws.append("handheld")
    if p.get("application") in ("veterinary", "both"):
        kws.append("veterinary")
    seen, out = set(), []
    for kw in kws:
        kw = re.sub(r"\s+", " ", kw).strip()
        if kw and kw.lower() not in seen:
            seen.add(kw.lower())
            out.append(kw)
    return out


# ---------------------------------------------------------------- store

def catalog_dir():
    return Path(os.environ.get("CATALOG_DIR") or HERE / ".catalog")


def read_store(directory=None):
    path = Path(directory or catalog_dir()) / "products.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"revision": 0, "products": []}
    if not isinstance(data, dict) or not isinstance(data.get("products"), list):
        raise SystemExit(f"{path}: not a product catalogue")
    return data


def promo_active(p, today=None):
    if not (p.get("show_compare") and p.get("price") and p.get("compare_price")
            and p["compare_price"] > p["price"]):
        return False
    today = today or datetime.date.today().isoformat()
    return not p.get("promo_ends") or p["promo_ends"] >= today


def published(directory=None, *, store=None):
    """Published products in display order: featured, then available, newest first; sold last."""
    if store is None:
        store = read_store(directory)
    items = [p for p in store["products"] if p.get("status") == "published" and p.get("slug")]
    for p in items:
        # Pictures without a typed description get one from the product's current details.
        p["images"] = [dict(img, alt=img.get("alt") or default_alt(p, i)) for i, img in enumerate(p.get("images") or [])]
    items.sort(key=lambda p: p.get("published_at") or p.get("created_at") or "", reverse=True)
    items.sort(key=lambda p: (p.get("availability") == "sold", not p.get("featured")))
    return items


def rel_path(p):
    return f"{PRODUCT_DIR}/{p['slug']}.html"


def lastmod(p):
    return (p.get("updated_at") or p.get("created_at") or datetime.date.today().isoformat())[:10]


# ---------------------------------------------------------------- media helpers

def image_url(img, width=None):
    files = img.get("files") or {}
    if not files:
        return ""
    sizes = sorted(int(w) for w in files)
    pick = sizes[-1] if width is None else next((w for w in sizes if w >= width), sizes[-1])
    return MEDIA_URL + files[str(pick)]


def srcset(img):
    return ", ".join(f"{MEDIA_URL}{name} {w}w" for w, name in sorted((int(w), n) for w, n in
                                                                     (img.get("files") or {}).items()))


def img_tag(img, sizes, width_hint, cls="", eager=False):
    w, h = img.get("w") or 1200, img.get("h") or 900
    loading = 'fetchpriority="high" loading="eager"' if eager else 'loading="lazy"'
    cls_attr = f' class="{cls}"' if cls else ""
    return (f'<img{cls_attr} src="{image_url(img, width_hint)}" srcset="{srcset(img)}" sizes="{sizes}" '
            f'width="{w}" height="{h}" alt="{esc(img.get("alt"))}" decoding="async" {loading}>')


def og_image(p, base):
    """The social preview picture: the main picture as a 1200px JPEG (WhatsApp and Facebook read JPEG best)."""
    if not p.get("images"):
        return None
    img = p["images"][0]
    if img.get("og"):
        return {"url": base + MEDIA_URL + img["og"], "w": img.get("og_w"), "h": img.get("og_h"),
                "type": "image/jpeg", "alt": img.get("alt", "")}
    return {"url": base + image_url(img), "w": img.get("w"), "h": img.get("h"), "type": "image/webp",
            "alt": img.get("alt", "")}


def video_poster(v, images, width=960):
    """Cover picture for a video: its own captured frame, YouTube's thumbnail, else the product's main picture."""
    if v.get("poster"):
        return image_url(v["poster"], width)
    if v.get("kind") == "youtube":
        return f"https://i.ytimg.com/vi/{v['youtube_id']}/hqdefault.jpg"
    return image_url(images[0], width) if images else ""


def youtube_id(url):
    """The video id from a YouTube watch, share, shorts or embed link."""
    url = str(url or "").strip()
    m = re.match(r"^(?:https?://)?(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/)|"
                 r"youtube-nocookie\.com/embed/|youtu\.be/)([A-Za-z0-9_-]{11})(?:[?&#/].*)?$", url)
    return m.group(1) if m else None


# ---------------------------------------------------------------- page text

def seo_title(p):
    if p.get("seo_title"):
        return p["seo_title"]
    suffix = "Price in Pakistan" if p.get("price") and p["availability"] != "sold" else "in Pakistan"
    for candidate in (f"{p['title']} {suffix}", f"{p['title']} in Pakistan", p["title"]):
        if len(candidate) <= 50:
            return candidate
    return p["title"]


def seo_description(p):
    if p.get("seo_description"):
        return p["seo_description"]
    cond = CONDITIONS[p["condition"]]["label"].lower()
    price = f" for {money(p['price'])}" if p.get("price") and p["availability"] != "sold" else ""
    lead = f"{p['title']} ({cond}) available in Pakistan{price}."
    if p["availability"] == "sold":
        lead = f"{p['title']} ({cond}), recently sold by MA Medics. Ask for similar stock in Pakistan."
    return shorten(f"{lead} {p.get('summary', '')}", 158)


def wa_message(p, url):
    lines = ["Hello MA Medics, I am interested in this product:", "", f"*{p['title']}*"]
    details = [CONDITIONS[p["condition"]]["label"]]
    if p.get("brand") or p.get("model"):
        details.append(" ".join(x for x in (p.get("brand"), p.get("model")) if x))
    lines.append(" | ".join(details))
    if p.get("price") and p["availability"] != "sold":
        price = f"Price: {money(p['price'])}"
        if promo_active(p):
            price += f" (was {money(p['compare_price'])})"
        lines.append(price)
    if p.get("sku"):
        lines.append(f"Ref: {p['sku']}")
    lines += [url, "", "Please share availability, delivery and warranty details."]
    return "\n".join(lines)


def wa_href(site, p, url):
    return f"https://wa.me/{site['whatsapp']}?text=" + urllib.parse.quote(wa_message(p, url), safe="")


def auto_faqs(p, site):
    """Questions buyers ask about every product, answered from the product's own data."""
    title, cat = p["title"], CATEGORIES[p["category"]]
    cond = CONDITIONS[p["condition"]]["label"].lower()
    faqs = []
    if p["availability"] == "sold":
        faqs.append((f"Is the {title} still available?",
                     f"This {title} has been sold. MA Medics regularly receives similar {cat['noun']}s; message us on "
                     f"WhatsApp at {site['phone']} with your budget and we will share current stock and prices."))
    elif p.get("price"):
        promo = ""
        if promo_active(p):
            promo = (f" This is a promotional price, reduced from {money(p['compare_price'])}"
                     + (f" until {_nice_date(p['promo_ends'])}" if p.get("promo_ends") else "") + ".")
        note = f" {p['price_note'].rstrip('.')}." if p.get("price_note") else ""
        faqs.append((f"What is the price of the {title} in Pakistan?",
                     f"The {title} ({cond}) is available from MA Medics for {money(p['price'])}.{promo}{note} "
                     f"The final price, delivery and warranty are confirmed in writing on your quotation."))
    else:
        faqs.append((f"What is the price of the {title} in Pakistan?",
                     f"MA Medics quotes the {title} in PKR on request. Send your city and "
                     + ("phone or tablet model and the scanning modes you need" if p["category"] == "wireless" else
                        "console model and existing probe code" if p["category"] == "probe" else
                        "equipment requirements")
                     + f" to {site['phone']} on WhatsApp for an itemised quote including delivery."))
    cond_answer = {
        "new": f"The {title} is brand new and supplied with its accessories as listed on this page.",
        "refurbished": f"The {title} is refurbished: inspected, restored and tested by MA Medics engineers to our "
                       f"documented refurbishment standard before delivery.",
        "used": f"The {title} is a used unit, tested by MA Medics engineers before sale. Its condition is described "
                f"on this page and confirmed on your quotation.",
    }[p["condition"]]
    faqs.append((f"Is the {title} new or refurbished?", cond_answer))
    warranty = (f"The {title} comes with {p['warranty'].rstrip('.')}." if p.get("warranty") else
                f"The {title} comes with MA Medics written warranty terms, stated on your quotation.")
    faqs.append((f"What warranty comes with the {title}?",
                 warranty + " Repairs and maintenance are handled by MA Medics engineers anywhere in Pakistan."))
    faqs.append((f"Do you deliver the {title} outside {site['city']}?",
                 f"Yes. MA Medics is based in {site['city']} and delivers across Pakistan, including {DELIVERY_CITIES}. "
                 f"Delivery time depends on stock and your location and is confirmed when you order."))
    if p["category"] in ("machine", "wireless") or p["application"] in ("veterinary", "both"):
        if p["application"] == "veterinary":
            faqs.append((f"Is the {title} suitable for veterinary use?",
                         f"Yes. The {title} is offered for veterinary ultrasound, such as reproduction and pregnancy "
                         f"checks in cattle and buffalo, and small animal imaging, depending on the probes supplied."))
        elif p["application"] == "both":
            faqs.append((f"Can the {title} be used for both human and veterinary ultrasound?",
                         f"Yes. MA Medics supplies the {title} for human healthcare and for veterinary practice; tell "
                         f"us your application so the right probes and presets are included."))
    faqs.append((f"How can I buy the {title}?",
                 f"Press the WhatsApp button on this page to send us the product details, call {site['phone']}, or "
                 f"request a written quote. Our team replies {site['hours']}."))
    return faqs


def _nice_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


# ---------------------------------------------------------------- HTML pieces

def tags_html(p):
    out = [f'<span class="tag {CONDITIONS[p["condition"]]["tag"]}">{CONDITIONS[p["condition"]]["label"]}</span>']
    if promo_active(p) and p["availability"] != "sold":
        out.append(f'<span class="tag tag-sale">{esc(p.get("promo_label") or "Sale")}</span>')
    if p["availability"] == "sold":
        out.append('<span class="tag tag-sold">Sold</span>')
    return "".join(out)


def price_html(p, cls="sc-price"):
    if p["availability"] == "sold":
        return f'<p class="{cls}"><strong>Sold</strong></p>'
    if not p.get("price"):
        return f'<p class="{cls}"><strong>Price on request</strong></p>'
    was = (f' <s aria-label="Original price {money(p["compare_price"])}">{money(p["compare_price"])}</s>'
           if promo_active(p) else "")
    return f'<p class="{cls}"><strong>{money(p["price"])}</strong>{was}</p>'


def card_html(p, site, *, site_search=False):
    """A product card for the listing, category sections and related products."""
    href = "{{root}}" + rel_path(p)
    cat = CATEGORIES[p["category"]]
    if p.get("images"):
        visual = img_tag(p["images"][0], "(max-width: 760px) 92vw, (max-width: 1100px) 46vw, 420px", 480)
    else:
        visual = f'<span class="sc-icon">{{{{icon:{cat["icon"]}}}}}</span>'
    tags = [p["category"], p["condition"], p["availability"]]
    if p["application"] in ("veterinary", "both"):
        tags.append("veterinary")
    if promo_active(p):
        tags.append("sale")
    terms = [p["title"], p.get("brand"), p.get("model"), cat["label"], CONDITIONS[p["condition"]]["label"]]
    if site_search:
        terms.extend(p.get("keywords") or [])
        terms.extend(spec["value"] for spec in p.get("specs", []))
    search = " ".join(filter(None, terms)).lower()
    byline = " ".join(x for x in (p.get("brand"), cat["short"]) if x)
    stock = AVAILABILITY[p["availability"]]["label"]
    url = site["url"].rstrip("/") + "/" + rel_path(p)[:-5]
    return (
        f'<article class="product-card stock-card" data-tags="{" ".join(tags)}" data-search="{esc(search)}" '
        f'data-price="{p.get("price") or 0}" data-date="{esc(p.get("published_at") or "")}">'
        f'<a class="sc-media" href="{href}" tabindex="-1" aria-hidden="true">{visual}'
        f'<span class="sc-tags">{tags_html(p)}</span></a>'
        f'<div class="pc-body"><span class="sc-by">{esc(byline)}</span>'
        f'<h3><a href="{href}">{esc(p["title"])}</a></h3>'
        f'<p>{esc(shorten(p.get("summary"), 130))}</p>'
        f'{price_html(p)}'
        f'<span class="sc-stock is-{p["availability"]}">{stock}</span>'
        f'<div class="pc-actions"><a class="btn btn-primary" href="{href}">View Details</a>'
        f'<a class="btn btn-wa" href="{esc(wa_href(site, p, url))}" target="_blank" rel="noopener" '
        f'data-wa-product="{esc(p["title"])}" aria-label="Ask about {esc(p["title"])} on WhatsApp">'
        f'{{{{icon:chat}}}}</a></div></div></article>')


def section_html(products, site, heading, intro, eyebrow="Available now", limit=6, soft=True):
    """A stock section embedded in another page. Empty when there is nothing to show."""
    items = [p for p in products if p["availability"] == "in_stock"][:limit]
    if not items:
        return ""
    cards = "".join(card_html(p, site) for p in items)
    return f"""
<section class="section{' section-soft' if soft else ''}" id="in-stock">
  <div class="container">
    <div class="section-head reveal">
      <span class="eyebrow">{eyebrow}</span>
      <h2>{heading}</h2>
      <p>{intro}</p>
    </div>
    <div class="product-grid stock-grid">{cards}</div>
    <p class="mt-40"><a class="btn btn-outline" href="{{{{root}}}}{LISTING_REL}">View All Stock {{{{icon:arrow}}}}</a></p>
  </div>
</section>
"""


def home_html(products, site, limit=8):
    """The stock showcase under the home page hero: every product in stock, featured first."""
    items = [p for p in products if p["availability"] == "in_stock"]
    if not items:
        return ""
    counts = {}
    for p in items:
        counts[p["category"]] = counts.get(p["category"], 0) + 1
    words = {"machine": ("machine", "machines"), "probe": ("probe", "probes"),
             "wireless": ("wireless scanner", "wireless scanners"), "accessory": ("accessory", "accessories")}
    parts = [f"{n} {words.get(key, (key, key))[n != 1]}" for key, n in counts.items()]
    if len(counts) == 1:
        key = next(iter(counts))
        label = words.get(key, (key, key))[len(items) != 1] + " in stock"
    else:
        label = ("unit" if len(items) == 1 else "units") + " in stock: " + ", ".join(parts)
    label = label[0].upper() + label[1:]
    cards = "".join(card_html(p, site) for p in items[:limit])
    wa = esc(f"https://wa.me/{site['whatsapp']}?text=" + urllib.parse.quote(
        "Assalam o Alaikum MA Medics, I saw your stock on mamedics.com. Please share the latest available machines and prices.", safe=""))
    return f"""
<section class="home-stock" id="in-stock" aria-labelledby="home-stock-title">
  <div class="container">
    <div class="hs-head reveal">
      <div class="hs-copy">
        <span class="hs-live"><i aria-hidden="true"></i>Stock: available now</span>
        <h2 id="home-stock-title">Ultrasound equipment <span>in stock today</span></h2>
        <p>Real units in our Faisalabad office, with their own pictures and videos. Open any product for
        specifications or ask for a price on WhatsApp.</p>
      </div>
      <div class="hs-side">
        <div class="hs-count"><strong>{len(items)}</strong><span>{esc(label)}<small>Ready for delivery across Pakistan</small></span></div>
        <div class="hs-actions">
          <a class="btn btn-primary" href="{{{{root}}}}{LISTING_REL}">View All Stock {{{{icon:arrow}}}}</a>
          <a class="btn btn-wa-ghost" href="{wa}" target="_blank" rel="noopener" data-wa-product="Home stock">{{{{icon:chat}}}} Ask on WhatsApp</a>
        </div>
      </div>
    </div>
    <div class="hs-grid stock-grid">{cards}</div>
    <ul class="hs-trust reveal">
      <li>{{{{icon:check}}}} Tested before delivery</li>
      <li>{{{{icon:truck}}}} Delivery across Pakistan</li>
      <li>{{{{icon:eye}}}} Pictures and videos of the actual unit</li>
      <li>{{{{icon:chat}}}} Quick reply on WhatsApp</li>
    </ul>
  </div>
</section>
"""


def quote_href(p):
    """Use the exact option values from the quote form."""
    category = {"machine": "Ultrasound Machine", "probe": "Probe", "wireless": "Wireless Doppler",
                "accessory": "Accessories and Parts"}[p["category"]]
    if p["application"] == "veterinary" and p["category"] == "machine":
        category = "Veterinary Ultrasound Machine"
    fields = {"category": category, "product": p["title"]}
    if p["application"] != "both":
        fields["sector"] = APPLICATIONS[p["application"]]
    if p["condition"] != "used":
        fields["condition"] = CONDITIONS[p["condition"]]["label"]
    return "{{root}}request-quote.html?" + esc(urllib.parse.urlencode(fields, quote_via=urllib.parse.quote))


def machine_comparison(products):
    """Link real machines to their listed probes without promising a particular bundle."""
    rows = []
    for p in products:
        if p["category"] != "machine" or p["availability"] != "in_stock":
            continue
        name = " ".join(filter(None, (p.get("brand"), p.get("model")))) if p.get("model") else p["title"]
        probe = next((s["value"] for s in p.get("specs", [])
                      if s["label"].lower() in {"probe in the pictures", "probes in the pictures",
                                               "probes shown", "probes available", "probes", "probe"}), "Ask for details")
        price = f'{money(p["price"])}<br>' if p.get("price") else ""
        rows.append(
            f'<tr><th scope="row"><a href="{{{{root}}}}{rel_path(p)}">{esc(name)}</a>'
            f'<small>{CONDITIONS[p["condition"]]["label"]}</small></th><td>{esc(probe)}</td>'
            f'<td>{price}<a href="{quote_href(p)}" aria-label="Request quote for {esc(name)}">Request quote</a></td></tr>')
    if not rows:
        return '<p>Ask us for the latest <a href="{{root}}request-quote.html?category=Ultrasound%20Machine">machine and probe quotation</a>.</p>'
    return ('<p>Open a model to see its condition and photos. The probes shown or listed may cost extra. '
            'Ask for a written price that names each probe, its warranty and the delivery charge.</p>'
            '<div class="table-wrap"><table class="compare price-table"><thead><tr><th scope="col">Machine</th>'
            '<th scope="col">Probes listed</th><th scope="col">Price</th></tr></thead>'
            '<tbody>' + "".join(rows) + '</tbody></table></div>')


def embed(token, products, site):
    """Body for a {{catalog:...}} token in a page source."""
    if token == "comparison":
        return machine_comparison(products)
    if token == "featured":
        return home_html(products, site)
    if token == "all":
        return section_html(products, site, "Ultrasound equipment in stock",
                            "Check the condition and specifications of each unit and request a written quote in PKR.")
    if token == "veterinary":
        items = [p for p in products if p["application"] in ("veterinary", "both")]
        return section_html(items, site, "Veterinary ultrasound in stock",
                            "Machines, probes and scanners available now for veterinary practice and farms.")
    if token in CATEGORIES:
        cat = CATEGORIES[token]
        items = [p for p in products if p["category"] == token]
        return section_html(items, site, f"{cat['label']} available now",
                            "View the actual units and ask for a written price including delivery and warranty.")
    raise SystemExit(f"Unknown catalogue token: catalog:{token}")


# ---------------------------------------------------------------- listing page

def listing_page(products, site):
    base = site["url"].rstrip("/")
    counts = {}
    for p in products:
        for tag in (p["category"], p["condition"]):
            counts[tag] = counts.get(tag, 0) + 1
        if p["application"] in ("veterinary", "both"):
            counts["veterinary"] = counts.get("veterinary", 0) + 1
        if promo_active(p):
            counts["sale"] = counts.get("sale", 0) + 1
    filters = [("all", "All products")] + [(k, c["label"]) for k, c in CATEGORIES.items()] + [
        ("veterinary", "Veterinary"), ("new", "Brand New"), ("refurbished", "Refurbished"), ("used", "Used"),
        ("sale", "On Sale")]
    buttons = "".join(
        f'<button class="filter-btn{" is-active" if key == "all" else ""}" type="button" data-filter="{key}" '
        f'aria-pressed="{"true" if key == "all" else "false"}">{label}'
        f'{f" <span>({counts[key]})</span>" if key != "all" else ""}</button>'
        for key, label in filters if key == "all" or counts.get(key))
    if products:
        grid = f"""
    <div class="stock-tools" data-stock-tools="stock-grid">
      <div class="filter-bar" role="group" aria-label="Filter products">{buttons}</div>
      <div class="stock-controls">
        <label class="stock-search"><span class="sr-only">Search products</span>{{{{icon:search}}}}<input type="search" placeholder="Search brand, model or probe" data-stock-search></label>
        <label class="stock-sort"><span class="sr-only">Sort products</span><select data-stock-sort>
          <option value="default">Recommended</option><option value="price-asc">Price: low to high</option>
          <option value="price-desc">Price: high to low</option><option value="newest">Newest first</option>
        </select></label>
      </div>
    </div>
    <div class="product-grid stock-grid" id="stock-grid">{"".join(card_html(p, site, site_search=True) for p in products)}</div>
    <p class="stock-empty" data-stock-empty hidden>No products match. <a href="https://wa.me/{{{{site.whatsapp}}}}" target="_blank" rel="noopener">Tell us what you need on WhatsApp</a> and we will source it.</p>"""
    else:
        grid = """
    <div class="notice">{{icon:package}}<p><strong>New stock is being added.</strong> Our current machines, probes and scanners are being photographed and listed. Message us on WhatsApp for today's stock and prices.</p></div>"""

    body = f"""
<section class="page-hero">
  <div class="container">
    <ol class="crumbs"><li><a href="{{{{root}}}}index.html">Home</a></li><li aria-current="page">Stock</li></ol>
    <h1>Ultrasound equipment <span class="grad">stock in Pakistan</span></h1>
    <p class="lead">Check the condition, photos and specifications of equipment at MA Medics in {site['city']}. Where a price is on request, ask for a quote in PKR including delivery to your city.</p>
    <div class="btn-row">
      <a class="btn btn-primary btn-lg" href="#stock">Browse Stock {{{{icon:arrow}}}}</a>
      <a class="btn btn-glass btn-lg" href="{{{{root}}}}resources/ultrasound-machine-price-guide.html#stock-comparison">Compare machines and probes</a>
      <a class="btn btn-glass btn-lg" href="https://wa.me/{{{{site.whatsapp}}}}" target="_blank" rel="noopener">{{{{icon:chat}}}} Ask on WhatsApp</a>
    </div>
  </div>
</section>

<section class="section" id="stock">
  <div class="container">{grid}
  </div>
</section>

<section class="section section-soft">
  <div class="container">
    <div class="section-head reveal">
      <span class="eyebrow">Buying from MA Medics</span>
      <h2>What every purchase includes</h2>
      <p>Prices on this page are for the configuration shown. Your written quotation confirms the final price, delivery and warranty.</p>
    </div>
    <div class="grid g-4">
      <div class="card card-static reveal"><span class="card-icon">{{{{icon:shield}}}}</span><h3>Tested before delivery</h3><p>Every machine and probe is checked by our engineers before it leaves {site['city']}.</p></div>
      <div class="card card-static reveal"><span class="card-icon">{{{{icon:truck}}}}</span><h3>Delivery across Pakistan</h3><p>Safe packing and delivery to {DELIVERY_CITIES} and every other city.</p></div>
      <div class="card card-static reveal"><span class="card-icon">{{{{icon:award}}}}</span><h3>Written warranty</h3><p>Warranty terms are stated on each product and on your quotation.</p></div>
      <div class="card card-static reveal"><span class="card-icon">{{{{icon:wrench}}}}</span><h3>Service after sale</h3><p>Probe repair, hardware repair and doorstep maintenance by the same team.</p></div>
    </div>
  </div>
</section>

<section class="section">
  <div class="container">
    <div class="split top">
      <div class="reveal">
        <span class="eyebrow">Stock questions</span>
        <h2>Buying ultrasound equipment <span class="grad">in stock</span></h2>
        <p class="lead">Quick answers about prices, availability and delivery.</p>
        <a class="btn btn-outline mt-24" href="{{{{root}}}}resources/ultrasound-machine-price-guide.html">Ultrasound Price Guide {{{{icon:arrow}}}}</a>
      </div>
      <div class="faq reveal">
        <details class="faq-item" open><summary>Are the prices on this page final?</summary><div class="faq-body"><p>Any listed price is in PKR. For items marked “Price on request”, tell us which accessories you need. MA Medics confirms the final price, delivery and warranty in writing on your quotation before you pay.</p></div></details>
        <details class="faq-item"><summary>How do I ask about a product on WhatsApp?</summary><div class="faq-body"><p>Press the WhatsApp button on any product. WhatsApp opens with the product name, condition and link already written, so our team knows exactly which item you mean.</p></div></details>
        <details class="faq-item"><summary>Do you deliver ultrasound machines outside {site['city']}?</summary><div class="faq-body"><p>Yes. MA Medics delivers across Pakistan, including {DELIVERY_CITIES}. Delivery time depends on stock and location and is confirmed when you order.</p></div></details>
        <details class="faq-item"><summary>Where can I see MA Medics stock in person?</summary><div class="faq-body"><p>All stock is kept at the MA Medics head office, {site['street']}, {site['region']}. Visit {site['hours']} for a live demonstration, or ask on WhatsApp for a video call of any machine.</p></div></details>
        <details class="faq-item"><summary>What if the machine or probe I need is not listed?</summary><div class="faq-body"><p>Stock changes often and not every item is listed. Send us the brand, model, application or animal species on WhatsApp or through the quote form and we will source suitable options.</p></div></details>
      </div>
    </div>
  </div>
</section>

<section class="section-sm">
  <div class="container">
    <div class="cta-band reveal">
      <div>
        <h2>Looking for a specific model?</h2>
        <p>Tell us the make, model or application and we will share what is in stock or arriving soon.</p>
      </div>
      <div class="btn-row">
        <a class="btn btn-light btn-lg" href="{{{{root}}}}request-quote.html">Request a Quote</a>
        <a class="btn btn-glass btn-lg" href="tel:{{{{site.phoneHref}}}}">{{{{icon:phone}}}} Call Now</a>
      </div>
    </div>
  </div>
</section>
"""
    meta = {
        "title": "Ultrasound Stock in Pakistan by Model and Condition",
        "description": "Browse ultrasound equipment from MA Medics in Faisalabad. Compare models, photos and condition, then request a quote for delivery across Pakistan.",
        "nav": "stock", "pagetype": "CollectionPage",
        "keywords": "ultrasound machine price in Pakistan, ultrasound machine for sale, ultrasound probe price in "
                    "Pakistan, refurbished ultrasound machine, wireless ultrasound scanner Pakistan",
        "lastmod": max([lastmod(p) for p in products], default=None),
    }
    if products and products[0].get("images"):
        meta["og"] = og_image(products[0], base)
    canonical = f"{base}/{LISTING_REL[:-5]}"
    items = []
    for i, p in enumerate(products, 1):
        url = f"{base}/{rel_path(p)[:-5]}"
        item = {"@type": "ListItem", "position": i, "url": url, "name": p["title"]}
        if p.get("images"):
            item["image"] = base + image_url(p["images"][0])
        items.append(item)
    extra = {"main_entity": {"@type": "ItemList", "@id": canonical + "#products", "name": "MA Medics ultrasound stock",
                             "numberOfItems": len(items), "itemListOrder": "https://schema.org/ItemListUnordered",
                             "itemListElement": items}}
    return meta, body, extra


# ---------------------------------------------------------------- product page

def product_page(p, products, site):
    base = site["url"].rstrip("/")
    url = f"{base}/{rel_path(p)[:-5]}"
    cat = CATEGORIES[p["category"]]
    cond = CONDITIONS[p["condition"]]
    avail = AVAILABILITY[p["availability"]]
    wa = wa_href(site, p, url)
    if p["availability"] == "sold":
        price_summary = "Ask us for similar equipment."
    elif p.get("price"):
        price_summary = f"Price {money(p['price'])}. Delivery across Pakistan."
    else:
        price_summary = f'<a href="{quote_href(p)}">Request a price in PKR</a> including delivery to your city.'

    # Gallery: pictures and videos in one strip; the main stage plays videos in place and
    # opens a full screen viewer with previous / next (main.js builds both from the thumbnails).
    images = p.get("images") or []
    items = []
    for i, img in enumerate(images):
        items.append(
            f'<button class="pd-thumb" type="button" data-kind="image" data-src="{image_url(img, 960)}" '
            f'data-srcset="{srcset(img)}" data-full="{image_url(img)}" data-alt="{esc(img.get("alt"))}" '
            f'data-w="{img.get("w")}" data-h="{img.get("h")}" aria-label="Show picture {i + 1}">'
            f'{img_tag(img, "96px", 120)}</button>')
    for v in p.get("videos") or []:
        label = esc(v.get("title") or f"{p['title']} video")
        poster = video_poster(v, images, 480)
        big = video_poster(v, images, 960)
        if v.get("kind") == "youtube":
            data = f'data-kind="youtube" data-yt="{v["youtube_id"]}"'
        else:
            data = f'data-kind="video" data-video="{MEDIA_URL}{v["file"]}" data-type="{v.get("type", "video/mp4")}"'
        items.append(
            f'<button class="pd-thumb pd-thumb-video" type="button" {data} data-poster="{big}" data-title="{label}" '
            f'aria-label="Play video: {label}">'
            + (f'<img src="{poster}" alt="" width="120" height="90" loading="lazy" decoding="async">' if poster else "")
            + '<span class="pd-play" aria-hidden="true"></span></button>')
    if images:
        main = img_tag(images[0], "(max-width: 1000px) 92vw, 640px", 960, cls="pd-main-img", eager=True)
        count = len(items)
        thumbs = (f'<div class="pd-thumbs{" is-single" if count < 2 else ""}" aria-label="Pictures and videos">'
                  + "".join(items) + "</div>")
        gallery = (f'<div class="pd-gallery" data-gallery>'
                   f'<div class="pd-stage" data-stage><button class="pd-main" type="button" data-open '
                   f'aria-label="Open picture 1 of {count} full screen">{main}</button>'
                   f'<button class="pd-expand" type="button" data-open aria-label="Full screen">{{{{icon:search}}}}</button></div>'
                   f'{thumbs}'
                   f'<dialog class="pd-viewer" aria-label="{esc(p["title"])} pictures and videos">'
                   f'<div class="pv-top"><span class="pv-count" data-count></span>'
                   f'<button class="pv-btn" type="button" data-close aria-label="Close">{{{{icon:close}}}}</button></div>'
                   f'<div class="pv-stage" data-viewer-stage></div>'
                   f'<button class="pv-btn pv-prev" type="button" data-prev aria-label="Previous">{{{{icon:arrow}}}}</button>'
                   f'<button class="pv-btn pv-next" type="button" data-next aria-label="Next">{{{{icon:arrow}}}}</button>'
                   f'<p class="pv-caption" data-caption></p></dialog></div>')
    else:
        gallery = f'<div class="pd-gallery"><div class="pd-main pd-placeholder">{{{{icon:{cat["icon"]}}}}}</div></div>'

    # Buy box
    facts = [("Price", (money(p["price"]) if p.get("price") else "On request") if p["availability"] != "sold"
              else "Sold"), ("Condition", cond["label"]), ("Category", cat["label"])]
    if p.get("brand"):
        facts.append(("Brand", p["brand"]))
    if p.get("model"):
        facts.append(("Model", p["model"]))
    facts += [("Availability", avail["label"]), ("Suitable for", APPLICATIONS[p["application"]])]
    if p.get("warranty"):
        facts.append(("Warranty", p["warranty"]))
    facts += [("Delivery", "All of Pakistan"), ("Seller", f"{site['name']}, {site['city']}")]
    if p.get("sku"):
        facts.append(("Reference", p["sku"]))
    facts_html = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in facts)

    saving = ""
    if promo_active(p) and p["availability"] != "sold":
        off = p["compare_price"] - p["price"]
        pct = round(off * 100 / p["compare_price"])
        until = f" Offer ends {_nice_date(p['promo_ends'])}." if p.get("promo_ends") else ""
        saving = f'<p class="pd-save">You save {money(off)} ({pct}%).{until}</p>'
    note = f'<p class="pd-note">{esc(p["price_note"])}</p>' if p.get("price_note") else ""
    highlights = ""
    if p.get("highlights"):
        highlights = '<ul class="checklist pd-highlights">' + "".join(
            f"<li>{esc(h)}</li>" for h in p["highlights"][:6]) + "</ul>"
    sold_note = ""
    if p["availability"] == "sold":
        sold_note = ('<div class="notice">{{icon:package}}<p><strong>This item has been sold.</strong> Similar '
                     'stock arrives regularly. Message us on WhatsApp and we will share what is available now.</p></div>')

    buy = f"""<div class="pd-buy">
      <p class="pd-by">{esc(" ".join(x for x in (p.get("brand"), p.get("model")) if x) or cat["label"])}</p>
      <div class="pd-tags">{tags_html(p)}</div>
      {price_html(p, "pd-price")}{saving}{note}
      <p class="pd-stock is-{p['availability']}">{avail['label']}</p>
      {sold_note}
      <p class="pd-summary">{esc(p.get('summary'))}</p>
      {highlights}
      <div class="pd-actions">
        <a class="btn btn-wa btn-lg" href="{esc(wa)}" target="_blank" rel="noopener" data-wa-product="{esc(p['title'])}">{{{{icon:chat}}}} Ask on WhatsApp</a>
        <a class="btn btn-outline btn-lg" href="tel:{{{{site.phoneHref}}}}">{{{{icon:phone}}}} Call {{{{site.phone}}}}</a>
      </div>
      <p class="pd-wa-hint">WhatsApp opens with this product's name and link already written.</p>
    </div>"""

    # Details
    specs = ""
    if p.get("specs"):
        rows = "".join(f'<tr><th scope="row">{esc(s["label"])}</th><td>{esc(s["value"])}</td></tr>'
                       for s in p["specs"])
        specs = f"""
      <section id="specifications">
        <h2>{esc(p['title'])} specifications</h2>
        <div class="table-wrap"><table class="compare pd-specs"><tbody>{rows}</tbody></table></div>
      </section>"""

    videos = ""
    if p.get("videos"):
        blocks = []
        for v in p["videos"]:
            poster = video_poster(v, images)
            label = esc(v.get("title") or f"{p['title']} video")
            if v.get("kind") == "youtube":
                blocks.append(
                    f'<figure class="pd-video"><button class="yt-lite" type="button" data-yt="{v["youtube_id"]}" '
                    f'data-title="{label}" aria-label="Play video: {label}">'
                    f'<img src="https://i.ytimg.com/vi/{v["youtube_id"]}/hqdefault.jpg" alt="{label}" width="480" '
                    f'height="360" loading="lazy" decoding="async"><span class="yt-play" aria-hidden="true"></span>'
                    f'</button><figcaption>{label}</figcaption></figure>')
            else:
                blocks.append(
                    f'<figure class="pd-video"><video controls preload="none" playsinline'
                    f'{f' poster="{poster}"' if poster else ""} aria-label="{label}">'
                    f'<source src="{MEDIA_URL}{v["file"]}" type="{v.get("type", "video/mp4")}"></video>'
                    f'<figcaption>{label}</figcaption></figure>')
        videos = f"""
      <section id="videos">
        <h2>{esc(p['title'])} videos</h2>
        <div class="pd-videos">{"".join(blocks)}</div>
      </section>"""

    faqs = [(f["q"], f["a"]) for f in p.get("faqs", [])] + auto_faqs(p, site)
    faq_html = "".join(
        f'<details class="faq-item"{" open" if i == 0 else ""}><summary>{esc(q)}</summary>'
        f'<div class="faq-body"><p>{esc(a)}</p></div></details>' for i, (q, a) in enumerate(faqs))

    related = [r for r in products if r["slug"] != p["slug"] and r["availability"] != "sold"]
    related.sort(key=lambda r: (r["category"] != p["category"], r["condition"] != p["condition"]))
    related_html = ""
    if related[:3]:
        related_html = f"""
<section class="section section-soft">
  <div class="container">
    <div class="section-head reveal">
      <span class="eyebrow">More from MA Medics</span>
      <h2>Compare similar equipment</h2>
    </div>
    <div class="product-grid stock-grid">{"".join(card_html(r, site) for r in related[:3])}</div>
  </div>
</section>"""

    cat_link = (f'<li><a href="{{{{root}}}}{cat["page"]}">{esc(cat["label"])}</a></li>' if cat["page"] else "")
    aside_links = "".join(
        f'<a href="{{{{root}}}}{href}">{{{{icon:{ic}}}}} {label}</a>' for ic, label, href in (
            ("package", "All stock", LISTING_REL),
            (cat["icon"], cat["label"], cat["page"] or "products.html"),
            ("report", "Handheld vs portable ultrasound", "blog/wireless-vs-portable-ultrasound.html")
            if p["category"] == "wireless" else ("award", "Refurbishment standard", "refurbishment-standard.html"),
            ("report", "Compare machines and probes", "resources/ultrasound-machine-price-guide.html#stock-comparison")
            if p["category"] == "machine" else ("report", "Ultrasound price guide", "resources/ultrasound-machine-price-guide.html"),
            ("shield", "Warranty policy", "warranty.html"),
        ))
    body = f"""
<section class="page-hero pd-hero">
  <div class="container">
    <ol class="crumbs"><li><a href="{{{{root}}}}index.html">Home</a></li><li><a href="{{{{root}}}}{LISTING_REL}">Stock</a></li>{cat_link}<li aria-current="page">{esc(p['title'])}</li></ol>
    <h1>{esc(p['title'])}</h1>
    <p class="lead">{esc(cond['label'])} {esc(cat['noun'])}. {avail['label']} at {site['name']}, {site['city']}. {price_summary}</p>
  </div>
</section>

<section class="section pd-top">
  <div class="container pd-grid">
    {gallery}
    {buy}
  </div>
</section>

<section class="section section-soft">
  <div class="container svc-layout">
    <div class="svc-main">{videos}
      <section id="overview">
        <h2>About the {esc(p['title'])}</h2>
        <div class="prose">{render_markup(p.get('description'))}</div>
      </section>
      <section id="quick-facts">
        <h2>Quick facts</h2>
        <dl class="pd-facts">{facts_html}</dl>
      </section>{specs}
      <section id="faq">
        <h2>{esc(p['title'])}: questions and answers</h2>
        <div class="faq">{faq_html}</div>
      </section>
    </div>
    <aside class="svc-aside">
      <div class="aside-card aside-cta">
        <h3>Interested in this {esc(cat['noun'])}?</h3>
        <p>Send the product to our team on WhatsApp in one tap, or call for price, delivery and warranty details.</p>
        <a class="btn btn-wa" href="{esc(wa)}" target="_blank" rel="noopener" data-wa-product="{esc(p['title'])}">{{{{icon:chat}}}} Ask on WhatsApp</a>
        <a class="btn btn-glass" href="{quote_href(p)}">Request a Written Quote</a>
        <a class="contact-line" href="tel:{{{{site.phoneHref}}}}">{{{{icon:phone}}}} {{{{site.phone}}}}</a>
      </div>
      <div class="aside-card">
        <h3>Useful links</h3>
        <nav class="aside-nav" aria-label="Related pages">{aside_links}</nav>
      </div>
    </aside>
  </div>
</section>
{related_html}
"""

    description = seo_description(p)
    meta = {
        "title": seo_title(p), "description": description,
        "nav": "stock", "pagetype": "ItemPage", "lastmod": lastmod(p),
        "watext": wa_message(p, url), "ogtype": "product",
        "og": og_image(p, base),
    }
    if p.get("price") and p["availability"] != "sold":
        meta["ogprice"] = str(p["price"])
    meta["ogavailability"] = {"in_stock": "instock", "on_order": "available for order",
                              "sold": "out of stock"}[p["availability"]]
    meta["ogcondition"] = {"new": "new", "refurbished": "refurbished", "used": "used"}[p["condition"]]

    product_id = url + "#product"
    biz_id = base + "/#business"
    node = {
        "@type": "Product", "@id": product_id, "name": p["title"], "url": url,
        "description": shorten(f"{p.get('summary', '')} {plain(p.get('description'))}", 4900),
        "category": cat["label"], "itemCondition": cond["schema"],
        "mainEntityOfPage": {"@id": url + "#webpage"},
    }
    if images:
        node["image"] = [base + image_url(img) for img in images]
    if p.get("brand"):
        node["brand"] = {"@type": "Brand", "name": p["brand"]}
    if p.get("model"):
        node["model"] = p["model"]
    node["sku"] = p.get("sku") or p["id"]
    props = [{"@type": "PropertyValue", "name": s["label"], "value": s["value"]} for s in p.get("specs", [])]
    props.append({"@type": "PropertyValue", "name": "Suitable for", "value": APPLICATIONS[p["application"]]})
    if p.get("warranty"):
        props.append({"@type": "PropertyValue", "name": "Warranty", "value": p["warranty"]})
    node["additionalProperty"] = props
    if p["application"] in ("veterinary", "both"):
        node["audience"] = {"@type": "Audience", "audienceType": "Veterinarians, animal hospitals and livestock farms"
                            if p["application"] == "veterinary" else
                            "Hospitals, clinics, doctors, veterinarians and livestock farms"}
    if p.get("price") and p["availability"] != "sold":
        offer = {
            "@type": "Offer", "url": url, "priceCurrency": "PKR", "price": str(p["price"]),
            "availability": avail["schema"], "itemCondition": cond["schema"], "seller": {"@id": biz_id},
            "areaServed": {"@type": "Country", "name": "Pakistan"},
            "eligibleRegion": {"@type": "Country", "name": "PK"},
            # Where the item is: the Faisalabad office (a LocalBusiness is a Place)
            "availableAtOrFrom": {"@id": biz_id},
        }
        if promo_active(p):
            offer["priceSpecification"] = [
                {"@type": "UnitPriceSpecification", "price": str(p["price"]), "priceCurrency": "PKR"},
                {"@type": "UnitPriceSpecification", "price": str(p["compare_price"]), "priceCurrency": "PKR",
                 "priceType": "https://schema.org/StrikethroughPrice"}]
            if p.get("promo_ends"):
                offer["priceValidUntil"] = p["promo_ends"]
        node["offers"] = offer
    else:
        # A quote-only or sold listing has no public offer, reviews or rating.
        # Keep the ItemPage and video links without declaring a Google product snippet.
        node = {key: node[key] for key in ("@id", "name", "url", "description", "image", "mainEntityOfPage") if key in node}
        node["@type"] = "Thing"
    documents = []
    for _, path in BROCHURE.findall(p.get("description") or ""):
        documents.append({"@type": "DigitalDocument", "@id": base + path, "url": base + path,
                          "name": p["title"] + " brochure", "encodingFormat": "application/pdf",
                          "about": {"@id": product_id}})
    video_nodes = []
    for i, v in enumerate(p.get("videos", []), 1):
        vid = {"@type": "VideoObject", "@id": f"{url}#video-{i}", "name": v.get("title") or f"{p['title']} video",
               "description": shorten(f"{v.get('title') or p['title']}. {p.get('summary', '')}", 300),
               "uploadDate": v.get("added_at") or lastmod(p), "inLanguage": "en-PK",
               "publisher": {"@id": base + "/#organization"}, "about": {"@id": product_id}}
        if v.get("kind") == "youtube":
            vid["thumbnailUrl"] = f"https://i.ytimg.com/vi/{v['youtube_id']}/hqdefault.jpg"
            vid["embedUrl"] = f"https://www.youtube.com/embed/{v['youtube_id']}"
        else:
            vid["contentUrl"] = base + MEDIA_URL + v["file"]
            if video_poster(v, images):
                vid["thumbnailUrl"] = base + video_poster(v, images, 1600)
        if vid.get("thumbnailUrl"):
            video_nodes.append(vid)
    resources = video_nodes + documents
    if resources:
        node["subjectOf"] = [{"@id": v["@id"]} for v in resources]
    extra = {"main_entity": {"@id": product_id}, "nodes": [node] + resources,
             "primary_image": node.get("image", [None])[0]}
    return meta, body, extra


def sitemap_images(p, base):
    return [(base + image_url(img), img.get("alt", "")) for img in (p.get("images") or [])]


def llms_lines(products, base):
    lines = []
    for p in products:
        price = (money(p["price"]) if p.get("price") else "price on request") if p["availability"] != "sold" else "sold"
        if promo_active(p) and p["availability"] != "sold":
            price += f" (reduced from {money(p['compare_price'])})"
        lines.append(f"- [{p['title']}]({base}/{rel_path(p)[:-5]}): {CONDITIONS[p['condition']]['label']} "
                     f"{CATEGORIES[p['category']]['noun']}, {price}, {AVAILABILITY[p['availability']]['label'].lower()} "
                     f"at the MA Medics office in Faisalabad, delivered across Pakistan."
                     f" {shorten(p.get('summary'), 160)}")
        for _, path in BROCHURE.findall(p.get("description") or ""):
            lines.append(f"  - [{p['title']} brochure (PDF)]({base}{path})")
    return lines
