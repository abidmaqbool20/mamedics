"""Blog source posts, catalogue overrides and static pages. No HTML from editors."""
import datetime
import math
import re
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET

from catalog import card_html, clean_text, esc, slugify

POSTS = Path(__file__).with_name("posts")
# Label, icon, enquiry form, prompt, related pages
TOPICS = {
    "machines": ("Request a machine quote", "machine", "request-quote.html?category=Ultrasound%20Machine",
                 "Tell us your city, main applications and required probes.",
                 ["products/ultrasound-machines", "refurbishment-standard", "resources/ultrasound-machine-buying-guide",
                  "resources/ultrasound-machine-price-guide", "for-doctors"]),
    "probes": ("Book a probe assessment", "convex", "book-service.html?service=Probe%20Repair",
               "Share the probe model, console model and what changed.",
               ["services/probe-repair", "products/probes", "resources/ultrasound-probe-care-guide"]),
    "wireless": ("Get a wireless quote", "wireless", "request-quote.html?category=Wireless%20Doppler",
                 "Include the phone or tablet model and the features you need.",
                 ["products/wireless-doppler", "services/software-services", "for-doctors"]),
    "veterinary": ("Request a veterinary quote", "paw",
                   "request-quote.html?sector=Veterinary&category=Veterinary%20Ultrasound%20Machine",
                   "Tell us which species you see and how long you spend in the field.",
                   ["veterinary-ultrasound", "products/ultrasound-machines"]),
    "maintenance": ("Discuss a service plan", "truck", "book-service.html?service=Maintenance%20Contract",
                    "List your equipment, locations and preferred service windows.",
                    ["services/doorstep-maintenance", "services/hardware-repair", "warranty"]),
}
LIMITS = {"title": 120, "seo_title": 65, "description": 160, "slug": 80, "body": 90000,
          "tags": 240, "keywords": 480, "topic": 20}
LINK = re.compile(r'\[([^\]\n]+)\]\(([^)\n]*)\)')
DESTINATION = re.compile(r"/(?:[a-z0-9-]+(?:/[a-z0-9-]+)*(?:#[a-z0-9-]+)?)?|https://[a-zA-Z0-9.-]+/[a-zA-Z0-9_./#-]*")


def terms(value, limit):
    unique = {}
    for part in value.split(","):
        if part.strip():
            unique.setdefault(part.strip().casefold(), part.strip())
    if len(unique) > limit or any(len(t) > 60 or not slugify(t) for t in unique):
        raise ValueError(f"Use up to {limit} comma-separated terms, each up to 60 characters with a letter or number.")
    return list(unique.values())


def edit(payload, previous, stamp):
    post = {}
    for key, limit in LIMITS.items():
        if not isinstance(payload.get(key, ""), str):
            raise ValueError(f"Enter text for {key}.")
        value = clean_text(payload.get(key), limit + 1, multiline=key == "body")
        if len(value) > limit or "{{" in value or "}}" in value:
            raise ValueError(f"Check {key} for double braces or text longer than {limit} characters.")
        post[key] = value
    if not post["title"] or post["topic"] not in TOPICS:
        raise ValueError("Add a title and choose an enquiry type.")
    post["status"] = payload.get("status")
    if post["status"] not in ("published", "draft"):
        raise ValueError("Choose draft or published.")
    post["published_at"] = previous.get("published_at")
    post["slug"] = previous["slug"] if post["published_at"] else slugify(post["slug"] or post["title"])
    if not post["slug"]:
        raise ValueError("Add a URL slug with letters or numbers.")
    for key, count in (("tags", 6), ("keywords", 12)):
        post[key] = ", ".join(terms(post[key], count))
    if "all" in tag_keys(post):
        raise ValueError("Choose a more specific tag than All.")
    if post["status"] == "published":
        if any(not post[k] for k in LIMITS):
            raise ValueError("Complete the article, SEO fields and tags before publishing.")
        if any(not DESTINATION.fullmatch(url) for _, url in LINK.findall(post["body"])):
            raise ValueError("Use clean internal links such as /stock or a full HTTPS reference without query parameters.")
        post["published_at"] = post["published_at"] or stamp
    post["updated_at"] = stamp
    return post


def all_posts(store):
    # An unpublished override must keep hiding its original across subsequent deployments.
    posts = {}
    for path in sorted(POSTS.glob("*.md")):
        header, body = path.read_text(encoding="utf-8").split("\n\n", 1)
        fields = dict(line.split(": ", 1) for line in header.splitlines())
        fields.update(body=body, slug=path.stem, status="published")
        posts[path.stem] = edit(fields, {}, fields["published"])
    posts.update(store.get("posts", {}))
    return posts


def published(store):
    items = [p for p in all_posts(store).values() if p["status"] == "published"]
    return sorted(items, key=lambda p: p["published_at"], reverse=True)


def words(post):
    plain = LINK.sub(r"\1", post["body"])
    return len(re.findall(r"\w+(?:['’-]\w+)*", plain))


def reading(post):
    return f'{max(1, math.ceil(words(post) / 220))} min read'


def date_label(stamp):
    d = datetime.date.fromisoformat(stamp[:10])
    return f'<time datetime="{d}">{d.day} {d:%B %Y}</time>'


def render_body(post, routes):
    """Escape all text and only link recognised destinations. A withdrawn post becomes plain text."""
    def link(m):
        label, url = m.groups()
        if not DESTINATION.fullmatch(url) or (url.startswith("/") and url.partition("#")[0] not in routes):
            return label
        form = TOPICS[post["topic"]][2]
        if url == "/" + form.partition(".html")[0]:
            url = "/" + esc(form)
        return f'<a href="{url}">{label}</a>'

    out, contents = [], []
    for block in post["body"].split("\n\n"):
        if block.startswith("## "):
            heading = esc(block[3:].strip())
            anchor = f"section-{len(contents) + 1}"
            contents.append(f'<a href="#{anchor}">{heading}</a>')
            out.append(f'<h2 id="{anchor}">{heading}</h2>')
            continue
        block = LINK.sub(link, esc(block))
        block = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", block)
        if block.startswith("- "):
            out.append("<ul>" + "".join(f"<li>{line.removeprefix('- ')}</li>" for line in block.splitlines()) + "</ul>")
        else:
            out.append(f"<p>{block}</p>")
    return "\n".join(out), "".join(contents)


def tag_keys(post):
    return [slugify(t) for t in post["tags"].split(", ")]


def card(p, heading="h3"):
    tags = " ".join(tag_keys(p))
    return f"""<a class="card card-link blog-card" data-tags="{tags}" href="/blog/{p['slug']}">
    <span class="blog-category"><span class="card-icon">{{{{icon:{TOPICS[p['topic']][1]}}}}}</span>
    <span class="tag tag-teal">{esc(p['tags'].split(', ')[0])}</span></span>
    <{heading} class="mt-24">{esc(p['title'])}</{heading}><p>{esc(p['description'])}</p>
    <small>{date_label(p['published_at'])} &middot; {reading(p)}</small>
    <span class="link-arrow">Read article {{{{icon:arrow}}}}</span></a>"""


def highlights(posts, rel):
    items = [p for p in posts if rel in ("index.html", "resources.html") or rel[:-5] in TOPICS[p["topic"]][4]]
    if not items:
        return ""
    return f"""<section class="section-sm"><div class="container">
    <div class="blog-heading"><h2>From the MA Medics blog</h2>
    <a class="link-arrow" href="/blog">All articles {{{{icon:arrow}}}}</a></div>
    <div class="grid blog-grid">{''.join(map(card, items[:3]))}</div></div></section>"""


def listing(posts, base, modified):
    title = "Ultrasound Equipment Blog for Pakistan"
    desc = "Practical buying, repair and maintenance advice for clinics, hospitals, veterinary practices and livestock farms in Pakistan from MA Medics."
    url = base + "/blog"
    node = {"@type": "Blog", "@id": url + "#blog", "name": title, "description": desc, "url": url,
            "publisher": {"@id": base + "/#organization"}, "isPartOf": {"@id": base + "/#website"},
            "inLanguage": "en-PK", "blogPost": [
                {"@type": "BlogPosting", "@id": url + "/" + p["slug"] + "#article",
                 "url": url + "/" + p["slug"], "headline": p["title"], "datePublished": p["published_at"]}
                for p in posts]}
    meta = dict(title=title, description=desc, nav="blog", bodyclass="blog-page", pagetype="CollectionPage", lastmod=modified,
                extra={"main_entity": {"@id": node["@id"]}, "nodes": [node]})
    tags = {}
    for p in posts:
        for label in p["tags"].split(", "):
            tags.setdefault(slugify(label), label)
    filters = "".join(f'<button class="filter-btn" id="tag-{key}" data-filter="{key}" aria-pressed="false">{esc(label)}</button>'
                      for key, label in tags.items())
    options = "".join(f'<option value="{key}">{esc(label)}</option>' for key, label in tags.items())
    cards = "".join(card(post, "h2") for post in posts) or '<p>Explore our <a href="/resources">ultrasound guides</a>.</p>'
    return "blog.html", meta, f"""
    <section class="page-hero"><div class="container">
    <ol class="crumbs"><li><a href="{{{{root}}}}index.html">Home</a></li><li aria-current="page">Blog</li></ol>
    <h1>Ultrasound equipment <span class="grad">blog</span></h1><p class="lead">{desc}</p></div></section>
    <section class="section"><div class="container">
    <div class="chips blog-filters" data-filter-group="articles" role="group" aria-label="Filter by topic">
    <select aria-label="Filter articles by topic"><option value="all">All articles</option>{options}</select>
    <button class="filter-btn is-active" data-filter="all" aria-pressed="true">All articles</button>{filters}</div>
    <div class="grid blog-grid" id="articles">{cards}</div></div></section>"""


def stock_widget(topic, products, site):
    """Show up to three available units, keeping catalogue order within each group."""
    available = [p for p in products if p["availability"] == "in_stock"]
    if topic == "veterinary":
        available.sort(key=lambda p: p["application"] not in ("veterinary", "both"))
    else:
        category = {"probes": "probe", "wireless": "wireless"}.get(topic, "machine")
        available.sort(key=lambda p: p["category"] != category)
    grid = ""
    if available:
        cards = "".join(card_html(p, site) for p in available[:3])
        grid = f'<div class="hs-grid stock-grid mt-24">{cards}</div>'
    heading = "Ultrasound equipment in stock" if available else "Explore our ultrasound equipment"
    return f"""
    <section class="blog-stock" id="in-stock" aria-labelledby="stock-heading">
      <div class="container">
        <div class="blog-heading">
          <div><h2 id="stock-heading">{heading}</h2>
            <p>Check current availability or browse our full range of machines, probes and wireless scanners.</p>
          </div>
          <div class="btn-row">
            <a class="btn btn-primary" href="/stock">View All Stock {{{{icon:arrow}}}}</a>
            <a class="btn btn-outline" href="/products">Browse All Products {{{{icon:arrow}}}}</a>
          </div>
        </div>
        {grid}
      </div>
    </section>"""


def article(p, posts, routes, site, products):
    base = site["url"].rstrip("/")
    slug = p["slug"]
    label, _, form, hint, _ = TOPICS[p["topic"]]
    tags = p["tags"].split(", ")
    keywords = ", ".join(terms(p["keywords"] + ", " + p["tags"], 18))
    text, contents = render_body(p, routes)
    message = "Hello MA Medics, I read " + base + "/blog/" + slug + " and would like to discuss my equipment."
    meta = dict(title=p["seo_title"], headline=p["title"], description=p["description"], nav="blog", bodyclass="blog-page",
                article="yes", published=p["published_at"], modified=p["updated_at"], lastmod=p["updated_at"][:10],
                keywords=keywords, tags=tags, word_count=words(p), watext=message, ogtitle=p["title"] + " | MA Medics")
    related = sorted((other for other in posts if other != p),
                     key=lambda other: len(set(tag_keys(other)) & set(tag_keys(p))), reverse=True)[:3]
    more = ""
    if related:
        more = f"""<section class="section section-soft"><div class="container"><h2>Related reading</h2>
        <div class="grid blog-grid mt-24">{''.join(map(card, related))}</div></div></section>"""
    tags_html = "".join(f'<a class="chip" href="/blog#tag-{slugify(tag)}">{esc(tag)}</a>' for tag in tags)
    toc = (f'<details class="aside-card blog-toc"><summary>In this article</summary>'
           f'<nav aria-label="In this article">{contents}</nav></details>') if contents else ""
    actions = (f'<a class="btn btn-primary" href="/{esc(form)}">{label}</a>'
               f'<a class="btn btn-glass" href="https://wa.me/{site["whatsapp"]}?text={quote(message, safe="")}">'
               '{{icon:chat}} WhatsApp MA Medics</a>')
    updated = (" &middot; Updated " + date_label(p["updated_at"])) if p["published_at"][:10] != p["updated_at"][:10] else ""
    return f"blog/{slug}.html", meta, f"""
    <section class="page-hero"><div class="container">
    <ol class="crumbs"><li><a href="{{{{root}}}}index.html">Home</a></li><li><a href="{{{{root}}}}blog.html">Blog</a></li>
    <li aria-current="page">{esc(tags[0])}</li></ol>
    <h1>{esc(p['title'])}</h1><p class="lead">{esc(p['description'])}</p>
    <p class="article-meta">By <a href="/about">MA Medics</a> &middot; {date_label(p['published_at'])}{updated} &middot; {reading(p)}</p>
    <a class="blog-mobile-action" href="/{esc(form)}">{label} {{{{icon:arrow}}}}</a>
    </div></section>
    <section class="section"><div class="container svc-layout blog-layout">
    <article class="svc-main prose blog-body">{text}<div class="chips mt-24">{tags_html}</div></article>
    <aside class="svc-aside">{toc}<div class="aside-card aside-cta"><h3>Talk to MA Medics</h3><p>{hint}</p>{actions}</div></aside>
    </div></section>
    <section class="section-sm"><div class="container"><div class="cta-band">
    <div><h2>Planning your next step?</h2><p>{hint}</p></div><div class="btn-row">{actions}</div></div></div></section>
    {stock_widget(p["topic"], products, site)}{more}"""


def write_feed(posts, base, dist):
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = "MA Medics Blog"
    ET.SubElement(channel, "link").text = base + "/blog"
    ET.SubElement(channel, "description").text = "Ultrasound equipment and service in Pakistan"
    for p in posts:
        item = ET.SubElement(channel, "item")
        for field in ("title", "description"):
            ET.SubElement(item, field).text = p[field]
        for field in ("guid", "link"):
            ET.SubElement(item, field).text = base + "/blog/" + p["slug"]
        ET.SubElement(item, "pubDate").text = format_datetime(datetime.datetime.fromisoformat(p["published_at"]))
        for tag in p["tags"].split(", "):
            ET.SubElement(item, "category").text = tag
    ET.ElementTree(root).write(dist / "blog.xml", encoding="utf-8", xml_declaration=True)
