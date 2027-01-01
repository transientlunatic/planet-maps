"""A world described wholly by its settings: stereographic hemispheres with tinted, shaded relief,
contours and graded names.  This is the quick way to add a world; see README.md.

Only [grid], [data.dem], [data.names] and [disc] are needed.  A world may add further palettes, bright
ground ([rays]) or surface texture ([texture]) from an image mosaic ([data.image]), marked places, and
names to letter large.  The Moon's sheets also draw seas: `seas = "lava"` on a sheet tints the dark, smooth
plains found in [data.wac], and `seas = "gravity"` floods everything below `level` metres from the
equipotential of [data.gravity].  A sheet may override any of [disc] with a `disc` table.  [grid] gaps = true says that the height model has holes: they are filled for
drawing and covered by a layer that says so.
"""
import json
import math

import numpy as np
from PIL import Image
from scipy import ndimage

from .. import assets, gazetteer, relief
from ..cache import cached
from ..grids import block_average, extremes, fill_gaps, sample, west_edge
from ..projection import Disc, Stereographic
from . import write_sheet

# water tints by height, as on the Moon's near-side sheet
SEA = [(-6000, "#94aec0"), (-3000, "#a9c3d1"), (-1000, "#bfd3dc"), (1000, "#ccdbe0")]


def grid(world):
    """Heights in metres on a global grid (rows +90 to -90), and the longitude of its first column.

    Cells the model does not cover are NaN (only with [grid] gaps = true).
    """
    spec, s = world["data"]["dem"], world["grid"]
    ppd, gain, offset, gaps = s.get("pixels_per_degree", 16), s.get("gain", 1.0), s.get("offset", 0.0), s.get("gaps", False)

    def make(path):
        np.save(path, block_average(assets.data(spec), 180 * ppd, 360 * ppd, gain=gain, gaps=gaps) + np.float32(offset))

    heights = np.load(cached(world["id"], "dem.npy", [spec["url"], ppd, gain, offset, gaps], make))
    return heights, s["west"] if "west" in s else west_edge(assets.data(spec))


def lava_seas(world, heights, west):
    """The Moon's dark, smooth plains on the global height grid: 0 to 1."""
    from .nearside import mare_mask

    spec, ppd = world["data"]["wac"], world["grid"].get("pixels_per_degree", 16)
    if ppd != 16 or west != -180 or west_edge(assets.data(spec)) != -180:
        raise ValueError("lava seas are found on 16 pixels per degree grids starting at 180 W")

    def make(path):
        albedo = block_average(assets.data(spec), 180 * ppd, 360 * ppd)
        pad = 256  # so that a plain across 180 degrees is not cut in two
        wrap = [np.pad(a, ((0, 0), (pad, pad)), mode="wrap") for a in (heights, albedo)]
        np.save(path, mare_mask(*wrap)[:, pad:-pad])

    return np.load(cached(world["id"], "seas.npy", [world["data"]["dem"]["url"], spec["url"], ppd], make))


def equipotential(world, lmax=360):
    """The selenoid on the global height grid (16 pixels per degree, starting at 180 W)."""
    spec = world["data"]["gravity"]

    def make(path):
        from .selenoid import selenoid

        fine = selenoid(assets.data(spec), lmax, globe=True)  # 32 pixels per degree
        rows, cols = fine.shape
        np.save(path, fine.reshape(rows // 2, 2, cols // 2, 2).mean((1, 3)))

    return np.load(cached(world["id"], "selenoid_globe.npy", [spec["url"], lmax, 16], make))


def extreme_points(world):
    """The lowest and highest points of the full-resolution model."""
    spec, gain = world["data"]["dem"], world["grid"].get("gain", 1.0)
    path = cached(world["id"], "extremes.json", [spec["url"], gain],
                  lambda p: p.write_text(json.dumps(extremes(assets.data(spec), gain))))
    offset = world["grid"].get("offset", 0.0)
    return {key: [value + offset, lon, lat] for key, (value, lon, lat) in json.loads(path.read_text()).items()}


def texture(world):
    """Image brightness against its wider surroundings, as a grey (128 is neutral), and its west."""
    spec, s = world["data"]["image"], world["texture"]
    ppd = world["grid"].get("pixels_per_degree", 16)

    def make(path):
        a = block_average(assets.data(spec), 180 * ppd, 360 * ppd, band=s.get("band", 1), gaps=True)
        step = 4
        seen = np.isfinite(a)
        total, weight = (ndimage.gaussian_filter(v[::step, ::step], s["surround_degrees"] * ppd / step, mode=("nearest", "wrap"))
                         for v in (np.where(seen, a, 0), seen.astype(np.float32)))
        surround = ndimage.zoom(total / np.maximum(weight, 1e-6), step, order=1)[:a.shape[0], :a.shape[1]]
        out = np.where(seen, 128 + 127 * np.clip((a - surround) / s["range"], -1, 1), 128)
        np.save(path, out.astype(np.float32))

    return np.load(cached(world["id"], "texture.npy", [spec["url"], ppd, s], make)), west_edge(assets.data(spec))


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
    radius, style = world["radius_km"], world["disc"] | sheet.get("disc", {})
    seas, level = sheet.get("seas"), sheet.get("level")
    n, size = style.get("raster", 3400), style.get("size", 1700)
    palettes = style.get("palettes") or {"hill": style["colours"]}
    heights, west = grid(world)
    heights, gap = fill_gaps(heights)
    if seas == "gravity":
        if world["grid"].get("pixels_per_degree", 16) != 16 or west != -180:
            raise ValueError("gravity seas need a 16 pixels per degree grid starting at 180 W")
        heights = heights - equipotential(world)
    lava = lava_seas(world, heights, west) if seas == "lava" else None
    bright = bright_ground(world) if "rays" in world else None
    grain = texture(world) if "texture" in world else None
    ends = extreme_points(world) if style.get("extremes", ["low", "high"]) else {}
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
        if grain:
            a = sample(grain[0], lon, lat, grain[1])
            a[rho > 1] = 128
            files["texture"] = work / f"disc{i}_texture.jpg"
            Image.fromarray(a.astype(np.uint8)).save(files["texture"], quality=80)
        hole = None
        if gap.any():
            hole = (sample(gap.astype(np.float32), lon, lat, west) > .5) & (rho <= 1)
            veil = np.zeros((n, n, 4), np.uint8)
            veil[hole] = (*relief.rgb(style.get("gap_colour", "#d9d7d2")), 235)
            files["gaps"] = work / f"disc{i}_gaps.png"
            Image.fromarray(veil).resize((n // 2, n // 2), Image.BOX).save(files["gaps"])
        res = 2 * stereo.limb / n
        _, light = relief.disc_light(dem, res * 1000, (1 + rho ** 2, style.get("exaggeration", 3.0)), .8, .8)
        mare, coast = None, ""
        if lava is not None:
            mare = np.clip((sample(lava, lon, lat, west) - .5) * 2.5 + .5, 0, 1)  # crisp, but antialiased, shore
        del x, y, lon, lat
        if lava is None and level is not None:
            mare = ndimage.gaussian_filter((dem < level).astype(np.float32), .8)
        if mare is not None:
            coast = relief.outlines(np.where(rho > 1 - 2 / n, 0, mare), size / n, .5, 12, .35)
        for name, colours in palettes.items():
            tint = relief.ramp(dem, list(zip(style["breaks"], colours)))
            grounds = [(name, tint)]
            if mare is not None:  # with and without the water, so that the page can hide it
                grounds = [(name, tint + (relief.ramp(dem, SEA) - tint) * mare[..., None]), (f"{name}_dry", tint)]
            for key, ground in grounds:
                img = np.clip(ground * light, 0, 255)
                img[rho > 1] = relief.PAPER
                files[key] = work / f"disc{i}_{key}.jpg"
                relief.save_jpg(img, files[key], 86)
        files["heights"] = work / f"disc{i}_heights.png"
        relief.heights_png(dem[::4, ::4], files["heights"], offset=style.get("height_offset", 20000),
                           flag=None if hole is None else hole[::4, ::4] * np.uint8(255))
        base.append(files)

        smooth = np.ma.masked_array(ndimage.gaussian_filter(dem, 3.0), rho > 1 - 2 / n)
        parts, labels = relief.trace(smooth, size / n, style["levels"], 30, 80, 60, 480)
        feats = []
        for r, where in zip(records, nearest):
            if where != i or disc.angle(r["lon"], r["lat"]) > 89 or r["kind"] == "Satellite Feature" or r["kind"].startswith(("Albedo", "Landing site")):
                continue
            px, py = disc.point(r["lon"], r["lat"])
            name = style.get("rename", {}).get(r["name"], r["name"])  # where the gazetteer's plain spelling drops a mark
            feats.append(dict(name=name, kind=r["kind"], d=round(r["diameter"], 1), x=px, y=py,
                              r=disc.radius_on_page(r["lon"], r["lat"], r["diameter"])))
        sites = []
        for s in style.get("sites", []):
            if onto(s["lon"], s["lat"]) == i:
                px, py = disc.point(s["lon"], s["lat"])
                sites.append(dict(name=s["name"], note=s.get("note", ""), mark=s.get("mark", "site"), x=px, y=py))
        marks = {}
        for key, (h, lon_, lat_) in ends.items():
            if key in style.get("extremes", ["low", "high"]) and onto(lon_, lat_) == i:
                px, py = disc.point(lon_, lat_)
                marks[key] = dict(h=math.floor(h + .5), x=px, y=py)
        lon0 = stereo.lon0
        graticule = (disc.graticule(range(-60, 90, 30), [lon0 + v for v in (-60, -30, 0, 30, 60)]) if stereo.lat0 == 0
                     else disc.graticule_oblique())
        discs.append(dict(coast=coast, lat0=stereo.lat0, lon0=lon0, label=spec.get("label", ""),
                          contours="".join(d for level, d in parts if level != 0),
                          zero="".join(d for level, d in parts if level == 0),
                          clabels=labels, graticule=graticule, features=feats, sites=sites, extremes=marks))

    data = dict(size=size, radius=radius, breaks=style["breaks"], palettes=palettes, discs=discs,
                offset=style.get("height_offset", 20000), title=style["title"], subtitle=style.get("subtitle", ""),
                datum=style.get("datum", f"Heights in metres from a sphere of radius {radius} km"),
                credit=style["credit"], rays=world.get("rays", {}).get("label", ""),
                texture=world.get("texture", {}), gaps=style.get("gap_label", "Not measured") if gap.any() else "",
                lettering=style.get("lettering", {}),
                seas=style.get("sea_label", "Mare (dark, smooth lava)" if seas == "lava" else "Below sea level") if seas else "")
    write_sheet(work, data)
    variants = {name: "" if k == 0 else f"-{name}" for k, name in enumerate(palettes)}
    return dict(script="disc", style="disc", constants=dict(SHEET=data, BASE=base), variants=variants)
