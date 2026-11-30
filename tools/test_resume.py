#!/usr/bin/env python3
"""Exercise the public resume routes and the actual release upload manifest.

Run with: python3 tools/test_resume.py
No third-party dependencies are required.
"""
import functools
import hashlib
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import threading
import unittest
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent.parent
PDF_HASH = "4940c6227b26dc12f362a69cce7bd5947c9d374521f34c5694ff47f43ce3f118"


class Document(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.elements = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class ResumeRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(QuietHandler, directory=str(ROOT))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def get(self, path):
        return urlopen(self.base + path)

    def test_portfolio_links_to_reachable_resume_in_both_languages(self):
        # A missing entry point must not leave the resume undiscoverable.
        for route in ("/", "/en/"):
            with self.subTest(route=route), self.get(route) as response:
                doc = Document(response.read().decode())
                self.assertTrue(any(tag == "a" and attrs.get("href") == "/resume/"
                                    for tag, attrs in doc.elements),
                                f"{route} has no technical resume link")

    def test_resume_route_renders_semantic_farsi_content_and_local_assets(self):
        # A missing route, heading or asset breaks a direct resume visit.
        with self.get("/resume") as response:
            self.assertTrue(response.url.endswith("/resume/"))
            text = response.read().decode()
        doc = Document(text)
        self.assertNotIn('از پیاده‌سازی تا استقرار', text)
        self.assertIn(("html", {"lang": "fa", "dir": "rtl"}), doc.elements)
        self.assertEqual(sum(tag == "h1" for tag, _ in doc.elements), 1)
        for name in ("Python", "Django", "React", "حسین سلیمی", "دانشگاه صنعتی اصفهان"):
            self.assertIn(name, text)
        for tag, attrs in doc.elements:
            asset = attrs.get("src") or (attrs.get("href") if tag == "link" else None)
            if asset and asset.startswith("/resume/"):
                with self.get(asset) as response:
                    self.assertEqual(response.status, 200)
                    self.assertTrue(response.read(), f"Empty asset: {asset}")

    def test_download_serves_the_approved_pdf_without_replacing_it(self):
        # Shipping a stale or broken file must fail even if its filename is right.
        with self.get("/resume/") as response:
            doc = Document(response.read().decode())
        links = [attrs for tag, attrs in doc.elements if tag == "a" and "download" in attrs]
        self.assertTrue(links, "No PDF download action")
        for attrs in links:
            with self.get(attrs["href"]) as response:
                data = response.read()
                self.assertEqual(response.headers.get_content_type(), "application/pdf")
            self.assertTrue(data.startswith(b"%PDF-"))
            self.assertEqual(hashlib.sha256(data).hexdigest(), PDF_HASH)

    def test_server_release_includes_resume_and_pdf(self):
        # Exercise the workflow's upload sources with real rsync, locally only.
        workflow = (ROOT / ".github/workflows/deploy.yml").read_text()
        command = re.search(r"^\s*(rsync .+)$", workflow, re.M)
        self.assertIsNotNone(command, "No release upload command")
        args = shlex.split(command.group(1))
        sources = args[args.index("-e") + 2:-1]
        with tempfile.TemporaryDirectory(prefix="resume-release-test-") as directory:
            subprocess.run(["rsync", "-a", *sources, directory + "/"], cwd=ROOT, check=True)
            release = Path(directory)
            self.assertTrue((release / "resume/index.html").is_file(), "Resume omitted from server release")
            data = (release / "resume/Hossein-Salimi-Resume-FA.pdf").read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), PDF_HASH)


if __name__ == "__main__":
    unittest.main(verbosity=2)
