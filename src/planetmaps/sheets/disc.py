"""A world described wholly by its settings: stereographic hemispheres with tinted, shaded relief,
contours and graded names.  This is the quick way to add a world; see README.md.

Only [grid], [data.dem], [data.names] and [disc] are needed.  A world may add further palettes, bright
ground from an image mosaic ([data.image]), marked places, and names to letter large.
"""
import json
import math

import numpy as np
from PIL import Image
from scipy import ndimage

from .. import assets, gazetteer, relief
from ..cache import cached
from ..grids import block_average, extremes, sample, west_edge
from ..projection import Disc, Stereographic
from . import write_sheet


def grid(world):
    """Heights in metres on a global grid (rows +90 to -90), and the longitude of its first column."""
    spec, s = world["data"]["dem"], world["grid"]
    ppd, gain = s.get("pixels_per_degree", 16), s.get("gain", 1.0)

    def make(path):
        np.save(path, block_average(assets.data(spec), 180 * ppd, 360 * ppd, gain=gain))

    heights = np.load(cached(world["id"], "dem.npy", [spec["url"], ppd, gain], make))
    return heights, s["west"] if "west" in s else west_edge(assets.data(spec))


def extreme_points(world):
    """The lowest and highest points of the full-resolution model."""
    spec, gain = world["data"]["dem"], world["grid"].get("gain", 1.0)
    path = cached(world["id"], "extremes.json", [spec["url"], gain],
                  lambda p: p.write_text(json.dumps(extremes(assets.data(spec), gain))))
    return json.loads(path.read_text())


def bright_ground(world):
    """Where the surface is much brighter than its surroundings (rays and fresh ejecta): 0 to 1, and its west."""
    spec, s = world["data"]["image"], world["rays"]
    ppd = world["grid"].get("pixels_per_degree", 16)

    def make(path):
        a = block_average(assets.data(spec), 180 * ppd, 360 * ppd, band=s.get("band", 1))
        seen = a > s.get("nodata_below", 5)
        a[~seen] = np.median(a[seen])
        step = 4  # the surroundings are smooth, so find them on a coarser grid
        surround = ndimage.gaussian_filter(a[::step, ::step], s["surround_degrees"] * ppd / step, mode=("nearest", "wrap"))
        surround = ndimage.zoom(surround, step, order=1)[:a.shape[0], :a.shape[1]]
        out = np.clip((a - surround - s["threshold"]) / s["range"], 0, 1) * seen
        np.save(path, out.astype(np.float32))

    return np.load(cached(world["id"], "bright.npy", [spec["url"], ppd, s], make)), west_edge(assets.data(spec))


def unique(records):
    """The gazetteer lists a few features twice, a fraction of a degree apart: keep one of each."""
    out, seen = [], {}
    for r in records:
        near = seen.setdefault((r["name"], r["kind"]), [])
        if not any(abs(r["lat"] - a) < 2 and abs((r["lon"] - o + 180) % 360 - 180) < 3 for o, a in near):
            out.append(r)
        near.append((r["lon"], r["lat"]))
    return out


def build(world, sheet, work):
    radius, style = world["radius_km"], world["disc"]
    n, size = style.get("raster", 3400), style.get("size", 1700)
    palettes = style.get("palettes") or {"hill": style["colours"]}
    heights, west = grid(world)
    bright = bright_ground(world) if "rays" in world else None
    ends = extreme_points(world)
    records = unique(gazetteer.records(world["data"]["names"]))
    centres = [Stereographic(d.get("lat", 0), d["lon"], radius) for d in style["discs"]]
    # each feature goes on the disc it is nearest the middle of
    onto = lambda lon, lat: int(np.argmax([c.forward(lon, lat)[2] for c in centres]))
    nearest = [onto(r["lon"], r["lat"]) for r in records]

    discs, base = [], []
    for i, (stereo, spec) in enumerate(zip(centres, style["discs"])):
        disc = Disc(stereo, size)
        xs = stereo.centres(n)
        x, y = np.meshgrid(xs, -xs)
        lon, lat = stereo.inverse(x, y)
        rho = np.hypot(x, y) / stereo.limb
        dem = sample(heights, lon, lat, west)
        files = {}
        if bright:
            ray = sample(bright[0], lon, lat, bright[1]) * (rho <= 1) * world["rays"].get("strength", .7)
            files["rays"] = work / f"disc{i}_rays.jpg"
            Image.fromarray((ray * 255).astype(np.uint8)).resize((n // 2, n // 2), Image.BOX).save(files["rays"], quality=86)
        del x, y, lon, lat
        res = 2 * stereo.limb / n
        _, light = relief.disc_light(dem, res * 1000, (1 + rho ** 2, style.get("exaggeration", 3.0)), .8, .8)
        for name, colours in palettes.items():
            img = np.clip(relief.ramp(dem, list(zip(style["breaks"], colours))) * light, 0, 255)
            img[rho > 1] = relief.PAPER
            files[name] = work / f"disc{i}_{name}.jpg"
            relief.save_jpg(img, files[name], 86)
        files["heights"] = work / f"disc{i}_heights.png"
        relief.heights_png(dem[::4, ::4], files["heights"], offset=style.get("height_offset", 20000))
        base.append(files)

        smooth = np.ma.masked_array(ndimage.gaussian_filter(dem, 3.0), rho > 1 - 2 / n)
        parts, labels = relief.trace(smooth, size / n, style["levels"], 30, 80, 60, 480)
        feats = []
        for r, where in zip(records, nearest):
            if where != i or disc.angle(r["lon"], r["lat"]) > 89 or r["kind"] == "Satellite Feature" or r["kind"].startswith("Albedo"):
                continue
            px, py = disc.point(r["lon"], r["lat"])
            feats.append(dict(name=r["name"], kind=r["kind"], d=round(r["diameter"], 1), x=px, y=py,
                              r=disc.radius_on_page(r["lon"], r["lat"], r["diameter"])))
        sites = []
        for s in style.get("sites", []):
            if onto(s["lon"], s["lat"]) == i:
                px, py = disc.point(s["lon"], s["lat"])
                sites.append(dict(name=s["name"], note=s.get("note", ""), mark=s.get("mark", "site"), x=px, y=py))
        marks = {}
        for key, (h, lon_, lat_) in ends.items():
            if onto(lon_, lat_) == i:
                px, py = disc.point(lon_, lat_)
                marks[key] = dict(h=math.floor(h + .5), x=px, y=py)
        lon0 = stereo.lon0
        graticule = (disc.graticule(range(-60, 90, 30), [lon0 + v for v in (-60, -30, 0, 30, 60)]) if stereo.lat0 == 0
                     else disc.graticule_oblique())
        discs.append(dict(lat0=stereo.lat0, lon0=lon0, label=spec.get("label", ""),
                          contours="".join(d for level, d in parts if level != 0),
                          zero="".join(d for level, d in parts if level == 0),
                          clabels=labels, graticule=graticule, features=feats, sites=sites, extremes=marks))

    data = dict(size=size, radius=radius, breaks=style["breaks"], palettes=palettes, discs=discs,
                offset=style.get("height_offset", 20000), title=style["title"], subtitle=style.get("subtitle", ""),
                datum=style.get("datum", f"Heights in metres from a sphere of radius {radius} km"),
                credit=style["credit"], rays=world.get("rays", {}).get("label", ""),
                lettering=style.get("lettering", {}))
    write_sheet(work, data)
    variants = {name: "" if k == 0 else f"-{name}" for k, name in enumerate(palettes)}
    return dict(script="disc", style="disc", constants=dict(SHEET=data, BASE=base), variants=variants)
