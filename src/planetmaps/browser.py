"""A headless browser for the PNG and PDF sheets."""
import os
from contextlib import contextmanager


@contextmanager
def browser(chromium=None):
    """Playwright's Chromium, or the one given (or named by PLANETMAPS_CHROMIUM)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError("this needs a browser: pip install playwright && playwright install chromium") from error
    chromium = chromium or os.environ.get("PLANETMAPS_CHROMIUM")
    with sync_playwright() as p:
        launched = p.chromium.launch(executable_path=chromium)
        try:
            yield launched
        finally:
            launched.close()
