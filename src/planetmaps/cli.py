"""The `planetmaps` command."""
import argparse
import sys
from pathlib import Path

from . import __version__, assets, page, sheets, worlds


def _sheets(args):
    known = worlds.sheets(args.world or ())
    if "all" in args.sheets:
        return list(known.values())
    missing = [s for s in args.sheets if s not in known]
    if missing:
        raise ValueError(f"no sheet called {', '.join(missing)}: see `planetmaps list`")
    return [known[s] for s in args.sheets]


def listing(args):
    for key, (world, sheet) in worlds.sheets(args.world or ()).items():
        print(f"{key:16s} {sheet['title']}")


def fetch(args):
    chosen = _sheets(args)
    assets.fetch_npm()
    for world, _ in chosen:
        for spec in world["data"].values():
            assets.data(spec)
    print("assets are in", assets.cache())


def build_sheet(world, sheet, out, chromium=None, export=True):
    """Draw one sheet into `out`; returns the path of its interactive page."""
    work = out / "work" / sheet["id"]
    work.mkdir(parents=True, exist_ok=True)
    made = sheets.recipe(sheet["recipe"]).build(world, sheet, work)
    name = sheet["file"]
    html = page.assemble(sheet["title"], made["style"], made["script"], made["constants"])
    path = out / f"{name}.html"
    path.write_text(html, encoding="utf-8")
    print(path)
    if export:
        report = page.export(html, out, work, name, made.get("variants"), chromium)
        if report["unplaced"]:
            print("names with no room:", ", ".join(report["unplaced"]))
        if report["errors"]:
            raise RuntimeError(f"{sheet['id']}: errors in the page: {report['errors']}")
    return path


def build(args):
    for world, sheet in _sheets(args):
        build_sheet(world, sheet, args.out, args.chromium, not args.no_export)


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--world", type=Path, action="append", help="a further world's settings file")
    ap = argparse.ArgumentParser(prog="planetmaps", description="Make hill-map style maps of other worlds.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)

    def command(name, run, help):
        p = sub.add_parser(name, help=help, description=help, parents=[common])
        p.set_defaults(run=run)
        return p

    command("list", listing, "the sheets that can be drawn")
    p = command("fetch", fetch, "download in advance what would otherwise be fetched on first use (gigabytes)")
    p.add_argument("sheets", nargs="+", help="sheet ids, or all")
    p = command("build", build, "draw sheets: interactive page, PNG and PDF")
    p.add_argument("sheets", nargs="+", help="sheet ids, or all")
    p.add_argument("-o", "--out", type=Path, default=Path("out"))
    p.add_argument("--chromium", help="use this browser instead of Playwright's own")
    p.add_argument("--no-export", action="store_true", help="only the interactive page")
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        args.run(args)
    except (assets.Missing, ValueError, RuntimeError) as error:
        sys.exit(f"planetmaps: {error}")
