"""Tests des helpers SEO (sitemap XML, page prérendue) — sans base.

Usage : docker exec quadrisigb-api python -m unittest test_seo.py
"""
import unittest
from routers import seo_router as S


class TestSitemapXml(unittest.TestCase):
    def test_urlset_structure(self):
        resp = S._xml([{"loc": "https://x.fr/catalogue/1", "lastmod": "2026-06-19"},
                       {"loc": "https://x.fr/agenda", "changefreq": "weekly"}])
        body = resp.body.decode()
        self.assertIn("<urlset", body)
        self.assertIn("<loc>https://x.fr/catalogue/1</loc>", body)
        self.assertIn("<lastmod>2026-06-19</lastmod>", body)
        self.assertIn("<changefreq>weekly</changefreq>", body)
        self.assertEqual(resp.media_type, "application/xml")

    def test_echappement_loc(self):
        resp = S._xml([{"loc": "https://x.fr/page/a&b"}])
        self.assertIn("a&amp;b", resp.body.decode())


class TestPrerender(unittest.TestCase):
    def test_html_meta_og_jsonld(self):
        html = S._html_page("https://x.fr", "https://x.fr/catalogue/1",
                            "Titre | Bib", "Une description", "book",
                            image="https://x.fr/cover", jsonld={"@type": "Book", "name": "Titre"},
                            body_html="<h1>Titre</h1>")
        self.assertIn("<title>Titre | Bib</title>", html)
        self.assertIn('<meta name="description" content="Une description">', html)
        self.assertIn('<meta property="og:type" content="book">', html)
        self.assertIn('<link rel="canonical" href="https://x.fr/catalogue/1">', html)
        self.assertIn('application/ld+json', html)
        self.assertIn('"@type": "Book"', html)
        self.assertIn("<h1>Titre</h1>", html)

    def test_html_echappe_le_titre(self):
        html = S._html_page("https://x.fr", "https://x.fr/", '<script>x</script>', "d")
        self.assertNotIn("<script>x</script>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
