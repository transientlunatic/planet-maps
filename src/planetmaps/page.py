"""Putting a self-contained interactive page together, and printing it."""
import base64
import json
from pathlib import Path

from . import assets
from .browser import browser

WEB = Path(__file__).parent / "web"
FACES = (("lato", "Lato", ("400", "400-italic", "700")),
         ("eb-garamond", "EB Garamond", ("400", "400-italic", "600")))


def data_url(path, mime=None):
    mime = mime or {".jpg": "image/jpeg", ".png": "image/png"}[Path(path).suffix]
    return f"data:{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode()


def font_faces():
    css = ""
    for pkg, family, weights in FACES:
        for w in weights:
            style = "italic" if "italic" in w else "normal"
            stem = w if "-" in w else f"{w}-normal"
            url = data_url(assets.node(f"@fontsource/{pkg}/files/{pkg}-latin-{stem}.woff2"), "font/woff2")
            css += (f"@font-face{{font-family:'{family}';font-weight:{w[:3]};"
                    f"font-style:{style};src:url({url})}}")
    return css


def script_safe(text):
    return text.replace("</", "<\\/")


def js_value(value):
    """A Python value as JavaScript; paths become data URLs."""
    if isinstance(value, Path):
        return f"'{data_url(value)}'"
    if isinstance(value, dict):
        return "{" + ",".join(f"{json.dumps(k)}:{js_value(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list) and any(isinstance(v, dict) for v in value):
        return "[" + ",".join(js_value(v) for v in value) + "]"
    return script_safe(json.dumps(value, separators=(",", ":")))


def assemble(title, style, script, constants):
    """`style` and `script` name files in web/; `constants` become JavaScript globals."""
    css = (WEB / "base.css").read_text(encoding="utf-8") + (WEB / f"{style}.css").read_text(encoding="utf-8")
    consts = "".join(f"const {name}={js_value(value)};" for name, value in constants.items())
    scripts = [assets.node("d3/dist/d3.min.js").read_text(encoding="utf-8"), None, (WEB / "common.js").read_text(encoding="utf-8"),
               (WEB / f"{script}.js").read_text(encoding="utf-8")]
    body = "".join(f"<script>{consts if s is None else script_safe(s)}</script>" for s in scripts)
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
            f"<style>{font_faces()}{css}</style></head><body><div id='bar'></div><svg id='sheet'></svg>"
            f"{body}</body></html>")


def printable(html, variant=None):
    """The page without its controls, which is what gets printed."""
    extra = f"<script>window.VARIANT={json.dumps(variant)}</script>" if variant else ""
    return html.replace("<div id='bar'></div>", extra, 1)


def export(html, out, work, name, variants=None, chromium=None):
    """PNG (at twice the page size) and PDF of the sheet, and a check that the live page loads.

    `variants` maps a value of window.VARIANT to a file suffix; the first also gets the PDF.
    Returns what the page reported: script errors and the names it could not place.
    """
    errors, unplaced = [], []
    with browser(chromium) as b:
        for i, (variant, suffix) in enumerate((variants or {None: ""}).items()):
            printing = Path(work) / "print.html"
            printing.write_text(printable(html, variant), encoding="utf-8")
            page = b.new_page(device_scale_factor=2)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(printing.resolve().as_uri())
            page.wait_for_function("window.ready", timeout=180000)
            w, h = page.evaluate("[+sheet.getAttribute('width'), +sheet.getAttribute('height')]")
            page.set_viewport_size({"width": int(w), "height": int(h)})
            page.screenshot(path=str(out / f"{name}{suffix}.png"), full_page=True, timeout=180000)
            if i == 0:
                page.pdf(path=str(out / f"{name}.pdf"), width=f"{w}px", height=f"{h + 1}px", print_background=True)
                unplaced = page.evaluate("window.unplaced || []")
            page.close()
        live = b.new_page(viewport={"width": 1400, "height": 900})
        live.on("pageerror", lambda e: errors.append(str(e)))
        live.goto((out / f"{name}.html").resolve().as_uri())
        live.wait_for_function("window.ready", timeout=180000)
    return dict(errors=errors, unplaced=unplaced)
