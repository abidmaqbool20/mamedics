"""Check the generated site with python3 check_seo.py after python3 build.py."""
import json
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urljoin, urlsplit
from xml.etree import ElementTree

from build import DIST, SITE


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.urls, self.canonicals, self.titles, self.graphs = [], [], [], []
        self.ids, self.meta = set(), {}
        self.options, self.select = {}, None
        self.models, self.sources = [], []
        self.headings = 0
        self.capture = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "span" and "data-model" in a:
            self.capture = []
        if tag == "a" and "data-source" in a:
            self.sources.append(a["href"])
        if tag == "title" or (tag == "script" and a.get("type") == "application/ld+json"):
            self.capture = []
        if tag == "select" and a.get("name"):
            self.select = self.options.setdefault(a["name"], set())
        if tag == "option" and self.select is not None:
            self.capture = []
            self.option_value = a.get("value")
        if tag == "h1":
            self.headings += 1
        if tag == "meta":
            self.meta[a.get("name") or a.get("property")] = a.get("content", "")
        if tag == "link" and a.get("rel") == "canonical":
            self.canonicals.append(a["href"])
        if "id" in a:
            self.ids.add(a["id"])
        if tag in {"a", "link", "script", "img"}:
            url = a.get("href") or a.get("src")
            if url:
                self.urls.append(url)

    def handle_data(self, data):
        if self.capture is not None:
            self.capture.append(data)

    def handle_endtag(self, tag):
        if tag == "span" and self.capture is not None:
            self.models.append("".join(self.capture).strip())
            self.capture = None
        if tag == "select":
            self.select = None
        if tag == "option" and self.select is not None:
            self.select.add(self.option_value if self.option_value is not None else "".join(self.capture).strip())
            self.capture = None
        if self.capture is not None and tag in {"title", "script"}:
            content = "".join(self.capture)
            if tag == "title":
                self.titles.append(content)
            else:
                self.graphs.extend(json.loads(content)["@graph"])
            self.capture = None


def products(data):
    """Catch nested product snippets as well as top-level ones."""
    if isinstance(data, dict):
        if data.get("@type") == "Product":
            yield data
        for item in data.values():
            yield from products(item)
    elif isinstance(data, list):
        for item in data:
            yield from products(item)


def main():
    base = SITE["url"].rstrip("/")
    urls = [e.text for e in ElementTree.parse(DIST / "sitemap.xml").findall("{*}url/{*}loc")]
    pages = {}
    for path in DIST.rglob("*.html"):
        route = path.relative_to(DIST).with_suffix("").as_posix()
        pages["/" if route == "index" else "/" + route] = Page(path)
    assert "noindex" in pages.pop("/404").meta["robots"]
    assert sorted(urls) == sorted(base + route for route in pages), "Sitemap coverage"
    guide = pages["/resources/ultrasound-machine-models"]
    comparison = next(n for n in guide.graphs if n["@type"] == "Article")
    assert len(guide.models) == len(set(guide.models)) >= 50, "Unique model names"
    assert [item["name"] for item in comparison["mentions"]] == guide.models
    assert [item["url"] for item in comparison["citation"]] == guide.sources and guide.sources
    assert str(len(guide.models)) in guide.meta["description"], "Update the model count"
    doctors = pages["/for-doctors"]
    listing = next(n for n in doctors.graphs if n["@type"] == "CollectionPage")["mainEntity"]
    anchors = {urlsplit(item["url"]).fragment for item in listing["itemListElement"]}
    assert len(anchors) == listing["numberOfItems"] and anchors <= doctors.ids, "Specialty links"
    assert f"Sitemap: {base}/sitemap.xml" in (DIST / "robots.txt").read_text()
    articles = {base + route for route in pages if route.startswith("/blog/")}
    feed = ElementTree.parse(DIST / "blog.xml").findall("channel/item/link")
    assert sorted(item.text for item in feed) == sorted(articles), "Blog feed coverage"
    blog = next(node for node in pages["/blog"].graphs if node["@type"] == "Blog")
    assert {post["url"] for post in blog["blogPost"]} == articles, "Blog schema coverage"
    for url in articles:
        path = urlsplit(url).path
        for source in ("/blog", "/sitemap"):
            assert url in {urljoin(base + source, href) for href in pages[source].urls}, (source, path)
        post = pages[path]
        node = next(n for n in post.graphs if n["@type"] == "BlogPosting")
        assert node["isPartOf"]["@id"] == blog["@id"] and node["url"] == url, path
        assert node["datePublished"] == post.meta["article:published_time"], path
        assert node["dateModified"] == post.meta["article:modified_time"], path
        assert node["wordCount"] > 0 and node["keywords"] and post.meta["keywords"], path
        assert any(href.startswith("/blog#tag-") for href in post.urls), path
        assert any("#prefill=" in href for href in post.urls), path
    titles, descriptions, linked = set(), set(), set()
    prefills = 0
    for route, page in pages.items():
        url = base + route
        assert page.headings == 1 and page.canonicals == [url], route
        assert "noindex" not in page.meta["robots"].lower(), route
        assert len(page.titles) == 1 and page.titles[0] and page.titles[0] not in titles, route
        titles.add(page.titles[0])
        desc = page.meta["description"]
        assert desc and desc not in descriptions, route
        descriptions.add(desc)
        assert page.meta["og:url"] == url, route
        for key in ("title", "description", "image"):
            value = page.meta["og:" + key]
            assert value and value == page.meta["twitter:" + key], (route, key)
        image = page.meta["og:image"]
        assert image.startswith(base + "/") and image == page.meta["og:image:secure_url"], route
        asset = DIST / urlsplit(image).path.lstrip("/")
        assert asset.is_file(), image
        if route == "/":
            assert page.meta["og:title"].startswith(SITE["name"]), route
            assert page.meta["og:image:type"] == "image/jpeg" and asset.suffix == ".jpg", image
            assert 0 < asset.stat().st_size < 300_000, "Keep the default chat thumbnail lightweight"
        assert any(n.get("url") == url for n in page.graphs), route
        items = list(products(page.graphs))
        if items:
            assert route.startswith("/stock/") and len(items) == 1, route
            offer = items[0]["offers"]
            assert offer["url"] == url and offer["priceCurrency"] == "PKR", route
            assert float(offer["price"]) > 0 and offer["price"] == page.meta["product:price:amount"], route
        assert bool(items) == ("product:price:amount" in page.meta), route
        for href in page.urls:
            u = urlsplit(urljoin(url, href))
            if u.netloc != urlsplit(base).netloc:
                continue
            if u.path not in pages:
                assert (DIST / u.path.lstrip("/")).is_file(), (route, href)
                continue
            assert not u.query, (route, href)
            if u.fragment.startswith("prefill="):
                assert u.path in {"/book-service", "/request-quote"}, (route, href)
                for name, value in parse_qsl(u.fragment.removeprefix("prefill=")):
                    if name != "product":
                        assert value in pages[u.path].options[name], (route, href, name, value)
                prefills += 1
            elif u.fragment:
                assert u.fragment in pages[u.path].ids, (route, href)
            if route != u.path and route != "/sitemap":
                linked.add(u.path)
    assert linked == set(pages), sorted(set(pages) - linked)
    print(f"Checked {len(pages)} sitemap pages, internal links, metadata, JSON-LD and {prefills} prefilled links.")


if __name__ == "__main__":
    main()
