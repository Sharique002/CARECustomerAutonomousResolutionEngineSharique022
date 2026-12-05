"""Regression checks for the standalone Anna UI Runtime SPA bundle."""

import json
import re
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
UI_APP_ROOT = REPO_ROOT / "anna-ui-bundle"
BUNDLE_DIR = UI_APP_ROOT / "bundle"


def test_anna_ui_manifest_and_app_metadata():
    app_meta = json.loads((UI_APP_ROOT / "app.json").read_text("utf-8"))
    manifest = json.loads((UI_APP_ROOT / "manifest.json").read_text("utf-8"))

    assert app_meta["slug"] == "care-customer-support-ui"
    assert manifest["schema"] == 4

    ui = manifest["ui"]
    assert ui["bundle"]["format"] == "static-spa"
    assert ui["bundle"]["entry"] == "index.html"
    assert "https://care-api-aytm.onrender.com" in ui["bundle"]["external_origins"]
    assert "https://care-api-aytm.onrender.com" in ui["csp_overrides"]["connect-src"]
    assert "desktop" in ui["form_factors"]
    assert "mobile" in ui["form_factors"]
    assert any(view.get("default") is True for view in ui["views"])


def test_anna_ui_bundle_uses_relative_paths_and_strict_csp():
    index_html = (BUNDLE_DIR / "index.html").read_text("utf-8")
    app_css = (BUNDLE_DIR / "assets" / "app.css").read_text("utf-8")
    app_js = (BUNDLE_DIR / "assets" / "app.js").read_text("utf-8")

    # Entry HTML must exist and only reference relative assets cleanly
    assert './assets/app.css' in index_html
    assert './assets/app.js' in index_html
    assert './favicon.ico' in index_html

    # Zero inline scripts or styles (strict script-src 'self' / style-src compatibility)
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", index_html, re.IGNORECASE)
    assert not re.search(r"<style\b", index_html, re.IGNORECASE)

    # Zero root-absolute asset paths or Next.js runtime references
    assert "/_next/" not in index_html
    assert "/_next/" not in app_css
    assert "/_next/" not in app_js
    assert not re.search(r'(?:href|src)=["\']\/(?!\/)', index_html)
    assert "../care-bg.jpg" in app_css
    assert not re.search(r'url\(["\']?\/care-bg\.jpg', app_css)

    # Required static media assets copied into bundle root
    assert (BUNDLE_DIR / "care-bg.jpg").is_file()
    assert (BUNDLE_DIR / "care-logo.png").is_file()
    assert (BUNDLE_DIR / "favicon.ico").is_file()

    # Render API target and verified POST fields compiled into production JS bundle
    assert "https://care-api-aytm.onrender.com" in app_js
    for field in ("input", "email", "customer_id", "order_id"):
        assert field in app_js
    assert not re.search(r"\beval\s*\(", app_js)
    assert "new Function" not in app_js
