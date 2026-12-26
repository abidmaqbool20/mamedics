"""Run from website with python3 -m unittest test_blog."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import blog


class BlogTests(unittest.TestCase):
    def setUp(self):
        self.posts = blog.all_posts({})
        self.post = next(iter(self.posts.values()))
        self.stamp = "2026-12-27T08:00:00+05:00"

    def test_source_articles(self):
        self.assertGreaterEqual(len(self.posts), 5)
        for slug, post in self.posts.items():
            with self.subTest(slug=slug):
                self.assertEqual(slug, post["slug"])
                self.assertGreater(blog.words(post), 2000)
                urls = [url for _, url in blog.LINK.findall(post["body"]) if url.startswith("/")]
                self.assertGreaterEqual(len(set(urls)), 8)
                self.assertTrue(any(u.startswith("/blog/") for u in urls))
                self.assertTrue(any(u in ("/request-quote", "/book-service") for u in urls))
                for url in urls:
                    route = url.partition("#")[0]
                    if route.startswith("/blog/"):
                        self.assertIn(route[6:], self.posts)
                    elif route != "/stock":
                        self.assertTrue(Path("src/pages" + route + ".html").is_file(), route)

    def test_admin_overrides_source_and_keeps_address(self):
        draft = blog.edit(dict(self.post, status="draft", slug="new-url"), self.post, self.stamp)
        self.assertEqual(draft["slug"], self.post["slug"])
        store = {"posts": {draft["slug"]: draft}}
        public = blog.published(store)
        self.assertFalse(any(p["slug"] == draft["slug"] for p in public))
        body, _ = blog.render_body({"body": "[Read more](/blog/" + draft["slug"] + ")"}, set())
        self.assertEqual(body, "<p>Read more</p>")
        with TemporaryDirectory() as folder:
            blog.write_feed(public, "https://example.com", Path(folder))
            items = ElementTree.parse(Path(folder) / "blog.xml").findall("channel/item")
            self.assertEqual(len(items), len(public))
            self.assertFalse(any(i.findtext("link").endswith(draft["slug"]) for i in items))
        revised = blog.edit(dict(draft, status="published", title="Revised"), draft, self.stamp)
        self.assertEqual(revised["published_at"], self.post["published_at"])

    def test_draft_to_public(self):
        payload = {"title": "New article", "topic": "probes", "status": "draft"}
        draft = blog.edit(payload, {}, self.stamp)
        self.assertEqual(draft["slug"], "new-article")
        self.assertIsNone(draft["published_at"])
        with self.assertRaises(ValueError):
            blog.edit(dict(draft, status="published"), draft, self.stamp)
        edited = blog.edit(dict(self.post, tags="Care, care, Repair"), draft, self.stamp)
        self.assertEqual(edited["tags"], "Care, Repair")
        self.assertEqual(edited["published_at"], self.stamp)

    def test_stock_widget(self):
        site = {"url": "https://example.com", "whatsapp": "123"}
        item = dict(slug="scanner", title="Scanner", availability="in_stock", application="human",
                    category="machine", condition="new")
        unavailable = [dict(item, availability=status) for status in ("sold", "on_order")]
        empty = blog.stock_widget("machines", unavailable, site)
        self.assertIn('href="/stock"', empty)
        self.assertIn('href="/products"', empty)
        self.assertNotIn("stock-card", empty)
        probe = dict(item, slug="probe", category="probe")
        widget = blog.stock_widget("probes", unavailable + [item, item, item, probe], site)
        self.assertEqual(widget.count("stock-card"), 3)
        self.assertLess(widget.index("stock/probe.html"), widget.index("stock/scanner.html"))
        self.assertNotIn("is-sold", widget)
        self.assertNotIn("is-on_order", widget)

    def test_editor_text_is_not_code(self):
        for body in ("[Bad](javascript:alert)", "[Bad](//example.com)", "{{root}}", "a" * 90001):
            with self.assertRaises(ValueError):
                blog.edit(dict(self.post, body=body), self.post, self.stamp)
        body, _ = blog.render_body({"topic": "probes", "body": "<script>alert(1)</script> [Stock](/stock)"}, {"/stock"})
        self.assertNotIn("<script>", body)
        self.assertIn('<a href="/stock">Stock</a>', body)
