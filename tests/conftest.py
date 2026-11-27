"""
Shared test fixtures for the website tests.

- `server`: serves the repo folder over http (like `python -m http.server`).
- `page`:   a headless Chromium page with the portal loaded. The three
            libraries normally come from cdn.jsdelivr.net; here they are served
            from a local npm copy (tests/.vendor) so tests work offline.
            Map tiles are answered with a blank image.

One-time setup:
    npm install --prefix tests/.vendor maplibre-gl@5.24.1 plotly.js-basic-dist-min@2.35.2 marked@15.0.12
    python -m playwright install chromium   (if not already installed)
"""
import base64
import functools
import http.server
import re
import threading
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "tests" / ".vendor" / "node_modules"
CDN = re.compile(r"https://cdn\.jsdelivr\.net/npm/(?P<pkg>[^@/]+)@[^/]+/(?P<path>.+)")
BLANK_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def server():
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        yield b
        b.close()


def _route(route):
    url = route.request.url
    m = CDN.match(url)
    if m:
        route.fulfill(path=str(VENDOR / m["pkg"] / m["path"]))
    elif "tile.openstreetmap.org" in url or "arcgisonline.com" in url:
        route.fulfill(body=BLANK_PNG, content_type="image/png")
    elif url.startswith("http://127.0.0.1"):
        route.continue_()
    else:
        route.abort()


@pytest.fixture
def page(browser, server):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = context.new_page()
    pg.console_errors = []
    pg.on("console", lambda msg: msg.type == "error" and pg.console_errors.append(msg.text))
    pg.on("pageerror", lambda err: pg.console_errors.append(str(err)))
    pg.route("**/*", _route)
    pg.goto(server + "/index.html")
    pg.wait_for_function("window.app && window.app.ready", timeout=10000)
    pg.evaluate("window.app.ready")
    yield pg
    context.close()
