"""Tests des parsers d'enrichissement externe (sans réseau).

Usage : docker exec quadrisigb-api python -m unittest test_enrichment.py
"""
import unittest
from services import enrichment as E


class TestWikipedia(unittest.TestCase):
    def test_ok(self):
        data = {"type": "standard", "extract": "Victor Hugo est un écrivain.",
                "content_urls": {"desktop": {"page": "https://fr.wikipedia.org/wiki/Victor_Hugo"}},
                "thumbnail": {"source": "https://img/vh.jpg"}}
        bio = E.parse_wikipedia(data)
        self.assertEqual(bio["extrait"], "Victor Hugo est un écrivain.")
        self.assertIn("Victor_Hugo", bio["url"])
        self.assertEqual(bio["source"], "Wikipédia")

    def test_disambiguation_rejected(self):
        self.assertIsNone(E.parse_wikipedia({"type": "disambiguation", "extract": "x"}))

    def test_empty_rejected(self):
        self.assertIsNone(E.parse_wikipedia({"type": "standard", "extract": "  "}))
        self.assertIsNone(E.parse_wikipedia(None))


class TestGoogleBooks(unittest.TestCase):
    def test_ok(self):
        data = {"items": [{"volumeInfo": {"description": "Un roman."}}]}
        r = E.parse_google_books(data)
        self.assertEqual(r["texte"], "Un roman.")
        self.assertEqual(r["source"], "Google Books")

    def test_no_items(self):
        self.assertIsNone(E.parse_google_books({"items": []}))
        self.assertIsNone(E.parse_google_books({}))
        self.assertIsNone(E.parse_google_books({"items": [{"volumeInfo": {}}]}))


class TestDetectVideo(unittest.TestCase):
    def test_youtube_watch(self):
        d = E.detect_video("https://www.youtube.com/watch?v=abc123XYZ")
        self.assertEqual(d["provider"], "youtube")
        self.assertEqual(d["embed_url"], "https://www.youtube.com/embed/abc123XYZ")

    def test_youtu_be(self):
        d = E.detect_video("https://youtu.be/abc123XYZ")
        self.assertEqual(d["embed_url"], "https://www.youtube.com/embed/abc123XYZ")

    def test_dailymotion(self):
        d = E.detect_video("https://www.dailymotion.com/video/x7abcd")
        self.assertEqual(d["provider"], "dailymotion")
        self.assertEqual(d["embed_url"], "https://www.dailymotion.com/embed/video/x7abcd")

    def test_vimeo(self):
        d = E.detect_video("https://vimeo.com/123456789")
        self.assertEqual(d["provider"], "vimeo")
        self.assertEqual(d["embed_url"], "https://player.vimeo.com/video/123456789")

    def test_non_video(self):
        self.assertIsNone(E.detect_video("https://example.com/page.pdf"))
        self.assertIsNone(E.detect_video(""))


if __name__ == "__main__":
    unittest.main()
