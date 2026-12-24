"""One module per kind of sheet.  Each has build(world, sheet, work), which writes its pictures into
`work` and returns what the page needs: script, style, constants (JavaScript globals), and optionally
variants (window.VARIANT value: file suffix).
"""
import json
from importlib import import_module

RECIPES = ("apennines", "nearside", "mars", "pluto", "disc")


def recipe(name):
    if name not in RECIPES:
        raise ValueError(f"no recipe called {name!r}: choose from {', '.join(RECIPES)}")
    return import_module(f".{name}", __name__)


def write_sheet(work, sheet):
    path = work / "sheet.json"
    path.write_text(json.dumps(sheet, separators=(",", ":")))
    return sheet
