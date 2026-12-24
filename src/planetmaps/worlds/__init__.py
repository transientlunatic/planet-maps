"""The worlds that can be drawn, one TOML file each, and the sheets in them."""
import tomllib
from pathlib import Path

HERE = Path(__file__).parent


def load(path):
    with open(path, "rb") as f:
        world = tomllib.load(f)
    world.setdefault("id", Path(path).stem)
    return world


def sheets(extra=()):
    """{sheet id: (world, sheet)} for the shipped worlds and any further settings files."""
    out = {}
    for path in [*sorted(HERE.glob("*.toml")), *extra]:
        world = load(path)
        for sheet in world["sheet"]:
            out[sheet["id"]] = (world, sheet)
    return out
