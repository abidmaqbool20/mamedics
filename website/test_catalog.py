"""Regression tests for quote links, availability, and visible prices."""
import html
import json
import unittest
from xml.etree import ElementTree
from urllib.parse import parse_qs, urlsplit

import catalog
import seo
from build import SITE, clean_links, video_sitemap_entry


class StockTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(id="ref1", title="S8 & S9", slug="s8", category="machine", condition="refurbished",
                      application="human", availability="in_stock", model="S8", brand="Test", price=None,
                      keywords=["alias"], specs=[{"label": "Probes shown", "value": "C1-5 & 9L"}])

    def test_brochure_download(self):
        url = "/media/products/scanner-123.pdf"
        text = f"Details\n[Specs & <more>]({url})\n- Included"
        rendered = catalog.render_markup(text)
        self.assertIn(f'href="{url}" download>Specs &amp; &lt;more&gt;</a>', rendered)
        self.assertEqual(catalog.plain(text), "Details Specs & <more> Included")
        for unsafe in ("javascript:alert(1)", "//example.com/a.pdf", "/media/products/../a.pdf",
                       "/media/products/a.html", url + '" onclick="x', url + "?redirect=x"):
            with self.subTest(unsafe=unsafe):
                self.assertNotIn("<a ", catalog.render_markup(f"[Download]({unsafe})"))

    def test_quote_only_scanner_resources(self):
        item = dict(self.p, category="wireless", description="[Brochure](/media/products/guide.pdf)",
                    images=[{"files": {"480": "front.webp"}}],
                    videos=[{"kind": "file", "file": "clip.mp4", "title": "Probe & display"}])
        meta, body, extra = catalog.product_page(item, [item], SITE)
        product, video, pdf = extra["nodes"]
        self.assertNotIn("offers", product)
        self.assertEqual(pdf["url"], SITE["url"] + "/media/products/guide.pdf")
        self.assertEqual(pdf["about"], extra["main_entity"])
        self.assertIn(pdf["url"], "".join(catalog.llms_lines([item], SITE["url"])))
        graph = seo.graph(SITE, meta, body, catalog.rel_path(item), product["url"], item["title"], extra)
        nodes = json.loads(graph.split(">", 1)[1].split("</script>")[0])["@graph"]
        for kind in ("ItemPage", "WebPageElement"):
            self.assertEqual(next(n for n in nodes if n["@type"] == kind)["about"], extra["main_entity"])
        for source, tag in [(video, "content_loc"), (dict(video, embedUrl="https://example.com/embed"), "player_loc")]:
            if tag == "player_loc":
                del source["contentUrl"]
            xml = ElementTree.fromstring('<root xmlns:video="urn:video">' + video_sitemap_entry(source) + '</root>')
            self.assertEqual(xml.findtext(".//{*}title"), "Probe & display")
            self.assertEqual(xml.findtext(".//{*}" + tag), source.get("contentUrl") or source["embedUrl"])

    def test_detail_schema(self):
        for state, price, eligible in [("sold", 90000, False), ("in_stock", None, False),
                                      ("in_stock", 90000, True), ("on_order", 90000, True)]:
            with self.subTest(state=state, price=price):
                item = dict(self.p, availability=state, price=price)
                meta, body, extra = catalog.product_page(item, [item], SITE)
                node = extra["nodes"][0]
                self.assertEqual(node["@type"] == "Product", eligible)
                self.assertEqual("offers" in node, eligible)
                self.assertNotIn("related-searches", body)
                self.assertNotIn("alias", body)
                if eligible:
                    self.assertEqual(node["offers"]["price"], meta["ogprice"])
                    self.assertIn(catalog.money(price), body)
                else:
                    self.assertNotIn("ogprice", meta)

    def test_comparison(self):
        excluded = [dict(self.p, availability=status) for status in ("sold", "on_order")]
        excluded.append(dict(self.p, category="probe"))
        self.assertNotIn("<table", catalog.machine_comparison(excluded))
        result = catalog.machine_comparison(excluded + [self.p])
        self.assertEqual(result.count("stock/s8.html"), 1)
        self.assertIn("C1-5 &amp; 9L", result)
        self.assertNotIn("PKR 0", result)
        self.assertIn("alias", catalog.listing_page([self.p], SITE)[1])

    def test_form_options(self):
        for cat, app, option in [("machine", "human", "Ultrasound Machine"),
                                 ("machine", "veterinary", "Veterinary Ultrasound Machine"),
                                 ("probe", "both", "Probe"), ("wireless", "both", "Wireless Doppler"),
                                 ("accessory", "human", "Accessories and Parts")]:
            item = dict(self.p, category=cat, application=app)
            href = html.unescape(catalog.quote_href(item)).replace("{{root}}", "/")
            url = urlsplit(clean_links(f'href="{href}"')[6:-1])
            self.assertEqual(url.path, "/request-quote")
            self.assertFalse(url.query)
            values = parse_qs(url.fragment.removeprefix("prefill="))
            self.assertEqual(values["category"], [option])
            self.assertEqual(values["product"], [item["title"]])
            self.assertEqual("sector" in values, app != "both")
