"""Pluto and Charon: oblique stereographic discs from the New Horizons mosaics.

The height models cover only part of each body, so every disc carries two sorts of
blank: photographed but with no trustworthy height, and never seen.
"""
import math

import numpy as np
import rasterio
from PIL import Image, ImageDraw
from rasterio.windows import Window
from scipy import ndimage

from .. import assets, gazetteer, relief
from ..cache import cached
from ..grids import sample
from ..projection import Disc, Stereographic
from . import write_sheet

F = 3  # block size: the 300 m mosaics are averaged to about 900 m


def blocks(path):
    """Yield the block grid's size, then (row, F x F blocks) in strips."""
    with rasterio.open(path) as d:
        h, w = d.height // F, d.width // F
        yield h, w
        for i in range(0, h, 200):
            n = min(200, h - i)
            a = d.read(1, window=Window(0, i * F, w * F, n * F))
            yield i, a.reshape(n, F, w, F)


def reduce(dem_path, image_path, doubtful, lon0, out):
    g = blocks(dem_path)
    h, w = next(g)
    heights = np.empty((h, w), np.float32)
    for i, a in g:
        ok = a != -32768
        n = ok.sum((1, 3))
        s = np.where(ok, a, 0).sum((1, 3), dtype=np.float64)
        heights[i:i + len(n)] = np.where(n > F * F / 2, s / np.maximum(n, 1), np.nan)
    g = blocks(image_path)
    next(g)
    img = np.empty((h, w), np.uint8)
    for i, a in g:
        n = (a > 0).sum((1, 3))
        img[i:i + len(n)] = np.where(n > F * F / 2, a.sum((1, 3), dtype=np.uint32) / np.maximum(n, 1), 0)
    pw = doubtful["width"]
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    for p in doubtful["outlines"]:
        draw.polygon([(x * w / pw, y * w / pw) for x, y in p], fill=1)
    heights[np.asarray(mask) == 1] = np.nan
    np.savez(out, h=heights, img=img, lon0=lon0)


def grids(world, body):
    """`h`: metres above the sphere, NaN where not trusted.  `img`: the photographs, 0 = never seen."""
    spec, b = world["data"], world["bodies"][body]
    key = [spec[f"{body}_dem"]["url"], spec[f"{body}_image"]["url"], b["doubtful"], b["west"], F]

    def make(path):
        reduce(assets.data(spec[f"{body}_dem"]), assets.data(spec[f"{body}_image"]), b["doubtful"], b["west"], path)

    return dict(np.load(cached("pluto", f"{body}.npz", key, make)))


def nearest_fill(a, ok):
    idx = ndimage.distance_transform_edt(~ok, return_distances=False, return_indices=True)
    return a[tuple(idx)]


def rasters(path, size, n, palette, radius_km, z, ok, img, seen, rho):
    res = 4 * radius_km / n * 1000  # metres per raster pixel at the centre
    _, light = relief.disc_light(z, res, ((1 + rho ** 2) * 2.2,), .75, 1.1)
    tint = relief.ramp(z, list(zip(palette["breaks"], palette["colours"])))
    out = np.clip(tint * light, 0, 255)
    # Seen, but no trustworthy height: the photograph, in plain grey and held pale.
    grey = 92 + ndimage.gaussian_filter(img, .7) * .56
    only = seen & ~ok
    out[only] = grey[only][:, None]
    # Never seen: flat, with a fine diagonal hatch.
    yy, xx = np.indices((n, n))
    step = max(int(round(9 * n / size)), 6)
    hatch = ((xx + yy) % step) < max(step // 7, 1)
    night = ~seen & ~ok
    out[night] = np.array([226, 224, 220], np.float32)
    out[night & hatch] = np.array([178, 176, 176], np.float32)
    out[rho > 1] = relief.PAPER
    relief.save_jpg(out, path, 88)


def edge_path(mask, px, rho):
    z = np.ma.masked_array(ndimage.gaussian_filter(mask.astype(np.float32), 2), rho > .998)
    return relief.outlines(z, px, .5, 40, .5)


def contours(size, n, levels, z, ok, rho):
    sigma = 5.0
    w = ndimage.gaussian_filter(ok.astype(np.float32), sigma)
    smooth = ndimage.gaussian_filter(np.where(ok, z, 0), sigma) / np.maximum(w, 1e-3)
    inner = ndimage.binary_erosion(ok, iterations=8) & (rho < .997)
    parts, labels = relief.trace(np.ma.masked_array(smooth, ~inner), size / n, levels, 45, 90, 70, 450)
    return ("".join(d for level, d in parts if level != 0), "".join(d for level, d in parts if level == 0),
            labels)


def summit(grid, glon0, f, radius_km):
    """Highest point of the trusted model within a feature, after a 2.7 km median
    filter so that a single bad stereo match cannot set it."""
    h, w = grid.shape
    lat = np.radians(90 - (np.arange(h) + .5) * 180 / h)[:, None]
    lon = np.radians(glon0 + (np.arange(w) + .5) * 360 / w)[None, :]
    p, l = math.radians(f["lat"]), math.radians(f["lon"])
    cosd = math.sin(p) * np.sin(lat) + math.cos(p) * np.cos(lat) * np.cos(lon - l)
    near = cosd > math.cos(f["d"] / 2 / radius_km)
    if np.isfinite(grid[near]).mean() < .9:
        return None
    rows = np.flatnonzero(near.any(1))
    band = slice(max(rows[0] - 2, 0), rows[-1] + 3)
    v = ndimage.median_filter(np.nan_to_num(grid[band], nan=-1e5), 3)[near[band]]
    return int(round(float(v.max()) / 100) * 100)


def features(world, body):
    feats = []
    for r in gazetteer.records(world["data"][f"{body}_names"]):
        assert r["approval"].startswith("Adopted"), r["name"]
        lat, lon = world["place"].get(r["name"], (r["center_lat"], r["center_lon"]))
        feats.append(dict(name=r["name"], kind=r["kind"], d=round(r["diameter"], 1), lon=lon % 360, lat=lat))
    return feats


def projection(d):
    return Disc(Stereographic(d["lat0"], d["lon0"]), d["D"])


def build(world, sheet, work):
    bodies, discs = world["bodies"], world["discs"]
    data = {b: grids(world, b) for b in bodies}
    radius = {b: bodies[b]["radius_km"] for b in bodies}
    palettes = {b: dict(breaks=bodies[b]["breaks"], colours=bodies[b]["colours"]) for b in bodies}
    out = dict(palettes=palettes, radius=radius, discs={}, lettering={})
    names = {b: features(world, b) for b in bodies}
    # Pluto's features go on whichever of its two discs shows them.
    where = {f["name"]: "main" if projection(discs["main"]).angle(f["lon"], f["lat"]) < 86 else "far"
             for f in names["pluto"]}
    base = {}
    for name, d in discs.items():
        body, n, size = d["body"], d["N"], d["D"]
        disc = projection(d)
        src = data[body]
        glon0 = int(src["lon0"])
        ok_g = np.isfinite(src["h"])
        xs = disc.projection.centres(n)
        x, y = np.meshgrid(xs, -xs)
        lon, lat = disc.projection.inverse(x, y)
        rho = np.maximum(np.hypot(x, y), 1e-6) / disc.projection.limb
        del x, y
        z = sample(np.where(ok_g, src["h"], 0).astype(np.float32), lon, lat, glon0)
        weight = sample(ok_g.astype(np.float32), lon, lat, glon0)
        ok = weight > .5
        z = np.where(ok, z / np.maximum(weight, .5), 0)
        z = nearest_fill(z, ok)  # for gradients at the edges only; never drawn outside ok
        img = sample(src["img"], lon, lat, glon0, order=0).astype(np.float32)
        seen = img > 0
        del lat, lon
        base[name] = dict(image=work / f"{name}.jpg", heights=work / f"{name}_heights.png")
        rasters(base[name]["image"], size, n, palettes[body], radius[body], z, ok, img, seen, rho)
        lines, zero, clabels = contours(size, n, bodies[body]["levels"], z, ok, rho)
        flag = np.where(ok, 0, np.where(seen, 1, 2))[::2, ::2]
        relief.heights_png(z[::2, ::2], base[name]["heights"], offset=20000, flag=flag)
        feats = []
        for f in names[body]:
            if body == "pluto" and where[f["name"]] != name:
                continue
            angle = disc.angle(f["lon"], f["lat"])
            if angle > 89:
                print("not on any disc:", f["name"], f["lat"], f["lon"], round(float(angle)))
                continue
            x, y = disc.point(f["lon"], f["lat"])
            item = dict(f, x=x, y=y, r=disc.radius_on_page(f["lon"], f["lat"], f["d"] / radius[body]))
            if f["kind"] == "Mons":
                item["top"] = (None if f["name"] in world["summits"]["no_figure"]
                               else summit(src["h"], glon0, f, radius[body]))
            feats.append(item)
        out["discs"][name] = dict(d, contours=lines, zero=zero, clabels=clabels, edge=edge_path(ok, size / n, rho),
                                  graticule=disc.graticule_oblique(), features=feats)
        print(name, "heights %.2f grey %.2f of disc" % (ok[rho <= 1].mean(), (seen & ~ok)[rho <= 1].mean()),
              "names", len(feats))
    write_sheet(work, out)
    return dict(script="pluto", style="pluto", constants=dict(SHEET=out, BASE=base))
