#!/usr/bin/env python3
"""Responsive smoke test. Requires an installed agent-browser CLI.

Run: AGENT_BROWSER_BIN=/path/to/agent-browser python3 tools/test_resume_browser.py
Uses its own local server and browser session; no public site is changed.
"""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import unittest

ROOT = Path(__file__).resolve().parent.parent
BROWSER = os.environ.get("AGENT_BROWSER_BIN") or shutil.which("agent-browser")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(BROWSER, "Install agent-browser or set AGENT_BROWSER_BIN")
class ResponsiveResume(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(ROOT)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        try:
            cls.browser("close")
        finally:
            cls.server.shutdown()
            cls.server.server_close()
            cls.thread.join()

    @staticmethod
    def browser(*args):
        return subprocess.run([BROWSER, "--session", "resume-regression", *args], check=True,
                              capture_output=True, text=True, timeout=45).stdout.strip()

    def test_added_resume_entry_does_not_clip_portfolio_mobile_navigation(self):
        # Regression: four nowrap links overflowed the fixed bar on small phones.
        for route in ("/", "/en/"):
            for width in (320, 375, 390):
                with self.subTest(route=route, width=width):
                    self.browser("set", "viewport", str(width), "844")
                    self.browser("open", self.base + route)
                    result = json.loads(self.browser("eval", "JSON.stringify([...document.querySelectorAll('.navlinks a')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&(r.left<0||r.right>innerWidth)}).map(e=>e.innerText))"))
                    if isinstance(result, str):
                        result = json.loads(result)
                    self.assertEqual(result, [], f"Clipped navigation at {width}px on {route}")

    def test_resume_has_no_horizontal_overflow_on_mobile_and_desktop(self):
        for width in (320, 390, 1440):
            with self.subTest(width=width):
                self.browser("set", "viewport", str(width), "900")
                self.browser("open", self.base + "/resume/")
                result = json.loads(self.browser("eval", "JSON.stringify({overflow:document.documentElement.scrollWidth>innerWidth,heading:document.querySelector('h1')?.innerText})"))
                if isinstance(result, str):
                    result = json.loads(result)
                self.assertFalse(result["overflow"])
                self.assertEqual(result["heading"], "حسین سلیمی")

    def test_resume_keeps_one_download_and_readable_body_text(self):
        # The redundant bottom CTA must not return, nor the old small body text.
        for width in (320, 390, 900, 1440):
            with self.subTest(width=width):
                self.browser("set", "viewport", str(width), "900")
                self.browser("open", self.base + "/resume/")
                result = json.loads(self.browser("eval", "JSON.stringify({downloads:document.querySelectorAll('a[download]').length,topDownload:!!document.querySelector('.topbar a[download]'),sizes:['.profile-text','.job ul','.project ul','.skill-group p'].map(s=>parseFloat(getComputedStyle(document.querySelector(s)).fontSize))})"))
                if isinstance(result, str):
                    result = json.loads(result)
                self.assertEqual(result["downloads"], 1, "Only the header download is needed")
                self.assertTrue(result["topDownload"])
                self.assertGreaterEqual(min(result["sizes"]), 14 if width <= 700 else 15)


if __name__ == "__main__":
    unittest.main(verbosity=2)
