"""The whole near side of the Moon.

Stereographic projection centred on the mean sub-Earth point (0 N, 0 E), so it
is conformal: round craters stay round out to the limb.  Scale at the limb is
twice that at the centre.  A sheet with `gravity` measures every height from the
equipotential of selenoid.py; with `level` as well, the sea is everything below
that height in place of the dark-and-smooth mask.
"""
import math

import numpy as np
from PIL import Image
from scipy import ndimage

from .. import gazetteer, relief
from ..projection import Disc, Stereographic
from . import write_sheet
from .apennines import HYPSO
from .moon import PPD, near_dem, near_selenoid, near_wac

N = 4800  # raster pixels across the disc
DISC = 2400  # disc diameter in page (CSS) pixels
STOPS = [(-9000, "#93a68c")] + HYPSO + [(5500, "#664731"), (9000, "#4c3326")]
SEA = [(-6000, "#94aec0"), (-3000, "#a9c3d1"), (-1000, "#bfd3dc"), (1000, "#ccdbe0")]


def resample(grid, stereo, size=N):
    """Sample a near-side lat/lon grid (1/PPD degree) onto the projected raster."""
    xs = stereo.centres(size, np.float64)
    out = np.empty((size, size), np.float32)
    for i in range(0, size, 400):
        x, y = np.meshgrid(xs, -xs[i:i + 400])
        lon, lat = stereo.inverse(x, y)
        lon = np.clip(lon, -90, 90)
        out[i:i + 400] = ndimage.map_coordinates(
            grid, [(90 - lat) * PPD - .5, (lon + 90) * PPD - .5], order=1, mode="nearest")
    return out


def sea_mask(dem, wac):
    """Mare = dark and smooth.  Returns a field on the input grid, mare where > 0.5."""
    return ndimage.zoom(mare_mask(dem[::2, ::2], wac[::2, ::2]), 2, order=1)


def mare_mask(d, w):
    """The mask itself, on grids of PPD / 2 pixels per degree (about 1.9 km) running from +90 to -90."""
    rough = ndimage.uniform_filter(np.abs(d - ndimage.uniform_filter(d, 7)), 9)
    rough = ndimage.gaussian_filter(rough, 4)
    albedo = ndimage.gaussian_filter(w, 3)
    score = np.minimum((50 - albedo) / 8, (80 - rough) / 40)
    mask = ndimage.binary_opening(score > 0, iterations=2)
    # Drop specks, and fill small pale holes (rays, small fresh craters).
    for target, limit in ((mask, 250), (~mask, 500)):
        lab, n = ndimage.label(target)
        small = np.flatnonzero(np.bincount(lab.ravel()) < limit)
        flip = np.isin(lab, small[small > 0])
        mask ^= flip
    # Near the poles the low Sun makes shadowed ground look as dark as lava.
    lat = 90 - (np.arange(mask.shape[0]) + .5) * 2 / PPD
    mask[np.abs(lat) > 68] = False
    return ndimage.gaussian_filter(mask.astype(np.float32), 1.5)


def base_images(dem, mare, stereo, work, slider=False):
    rho = stereo.rho(N, np.float64)
    res = 2 * stereo.limb / N  # km per raster pixel at the centre
    shading, _ = relief.disc_light(dem, res * 1000, (1 + (rho / stereo.limb) ** 2, 3.0), .8, .7)
    tint = relief.ramp(dem, STOPS)
    sea = relief.ramp(dem, SEA)
    off = rho > stereo.limb
    lit = relief.light(shading, .8)
    files = {}
    for key, name, ground in (("mare", "base", tint + (sea - tint) * mare[..., None]), ("plain", "base_nomare", tint)):
        img = np.clip(ground * lit, 0, 255)
        img[off] = relief.PAPER
        files[key] = work / f"{name}.jpg"
        relief.save_jpg(img, files[key], 86)
    extra = {}
    if slider:
        # What the page needs to redraw the sea at any level: the light on each
        # pixel, and heights in 25 m steps from -5000 m.
        half = (N // 2, N // 2)
        light = np.clip(lit * 200, 0, 255).astype(np.uint8)
        Image.fromarray(light).resize(half, Image.BOX).save(work / "light.jpg", quality=86)
        small = np.asarray(Image.fromarray(dem).resize(half, Image.BOX))
        code = np.clip(np.round((small + 5000) / 25), 0, 255).astype(np.uint8)
        Image.fromarray(code).save(work / "level.png")
        extra = dict(LIGHT=work / "light.jpg", LEVELS=work / "level.png")
    return files, extra


def contours(dem, mare, stereo):
    res = 2 * stereo.limb / N
    rho = stereo.rho(N, np.float64)
    z = ndimage.gaussian_filter(dem, 3.0)
    z = np.where(rho > stereo.limb - 2 * res, np.nan, z)
    px = DISC / N
    parts, labels = relief.trace(np.ma.masked_invalid(z), px, range(-8000, 9000, 1000), 34, 90, 60, 420)
    coast = relief.outlines(np.where(rho > stereo.limb - res, 0, mare), px, .5, 12, .35)
    return "".join(d for _, d in parts), labels, coast


def features(records, disc, famous, ranges):
    feats = []
    for r in records:
        lon, lat = r["lon"], r["lat"]
        kind, name, dia = r["kind"], r["name"], r["diameter"]
        if abs(lon) > 89 or kind == "Satellite Feature":
            continue
        tier = None
        if kind in ("Mare", "Oceanus"):
            tier = 1 if dia >= 200 else 2
        elif kind in ("Mons", "Sinus", "Lacus", "Palus", "Vallis"):
            tier = 1 if name in ranges or (kind != "Mons" and dia >= 250) else 2 if dia >= 100 else None
        elif kind == "Crater":
            tier = 1 if dia >= 190 or name in famous else 2 if dia >= 60 else None
        if tier is None:
            continue
        x, y = disc.point(lon, lat)
        k = 2 / (1 + math.cos(math.radians(lat)) * math.cos(math.radians(lon)))
        feats.append(dict(name=name, kind=kind, d=round(dia, 1), x=x, y=y, tier=tier,
                          famous=name in famous,
                          r=round(dia / 2 * k * disc.scale, 1)))
    return feats


def range_arcs(records, names, dem, mare, disc):
    """A gentle curve through the high ground of each named range, for its name."""
    lats = 90 - (np.arange(dem.shape[0]) + .5) / PPD
    lons = -90 + (np.arange(dem.shape[1]) + .5) / PPD
    out = []
    for r in records:
        name = r["name"]
        if name not in names:
            continue
        lo0, lo1 = ((r[k] + 180) % 360 - 180 for k in ("min_lon", "max_lon"))
        i = np.flatnonzero((lats >= r["min_lat"]) & (lats <= r["max_lat"]))
        j = np.flatnonzero((lons >= lo0) & (lons <= lo1))
        if i.size < 4 or j.size < 4:
            continue
        box = np.ix_(i, j)
        z, land = dem[box], ~mare[box]
        if land.sum() < 30:
            continue
        floor = np.percentile(z[land], 75)
        a, b = np.nonzero(land & (z > floor))
        x, y, _ = disc.projection.forward(lons[j][b], lats[i][a])
        x, y = (x + disc.projection.limb) * disc.scale, (disc.projection.limb - y) * disc.scale
        w = z[a, b] - floor
        pts = np.c_[x, y]
        mid = np.average(pts, axis=0, weights=w)
        _, vec = np.linalg.eigh(np.cov((pts - mid).T, aweights=w))
        axis = vec[:, 1] * (1 if vec[0, 1] >= 0 else -1)  # reads left to right
        side = np.array([-axis[1], axis[0]])
        u, v = (pts - mid) @ axis, (pts - mid) @ side
        fit = np.polyfit(u, v, 2, w=np.sqrt(w))
        fit[0] = np.clip(fit[0], -.0012, .0012)
        lat0, lon0 = math.radians(r["center_lat"]), math.radians(r["center_lon"])
        k = 2 / (1 + math.cos(lat0) * math.cos(lon0))
        length = r["diameter"] * k * disc.scale  # listed length of the range, on the page
        half = max(.6 * length, 170)
        t = np.linspace(-half, half, 24)
        curve = mid + t[:, None] * axis + np.polyval(fit, t)[:, None] * side
        out.append(dict(name=name, d=round(r["diameter"]), length=round(length), pts=np.round(curve, 1).tolist()))
    return sorted(out, key=lambda r: -r["d"])


def build(world, sheet, work):
    settings = world["near_side"]
    gravity, level, mountains = sheet.get("gravity", False), sheet.get("level"), sheet.get("mountains", False)
    stereo = Stereographic(radius=world["radius_km"])
    disc = Disc(stereo, DISC)

    grid_dem = near_dem(world)
    grid_wac = near_wac(world)
    if gravity:
        grid_dem = grid_dem - near_selenoid(world)
    dem = resample(grid_dem, stereo)
    if level is None:
        mare = resample(sea_mask(grid_dem, grid_wac), stereo)
        mare = np.clip((mare - .5) * 2.5 + .5, 0, 1)  # crisp, but antialiased, shore
    else:
        mare = ndimage.gaussian_filter((dem < level).astype(np.float32), .8)

    base, extra = base_images(dem, mare, stereo, work, slider=level is not None)
    lines, labels, coast = contours(dem, mare, stereo)
    relief.heights_png(dem[::4, ::4], work / "heights.png")

    sites = []
    for name, lat, lon in settings["sites"]:
        x, y = disc.point(lon, lat)
        h = float(grid_dem[int((90 - lat) * PPD), int((lon + 90) * PPD)])
        sites.append(dict(name=name, x=x, y=y, h=round(h)))

    records = gazetteer.records(world["data"]["names"])
    apenninus = [disc.point(lo, la) for lo, la in settings["apennine_arc"]]
    data = dict(disc=DISC, contours=lines, clabels=labels, coast=coast,
                features=features(records, disc, set(settings["famous"]), set(settings["ranges"])),
                sites=sites, graticule=disc.graticule(range(-75, 90, 15), range(-75, 90, 15)),
                ramp=STOPS, apenninus=apenninus, level=level, gravity=gravity, lettering=settings["lettering"])
    if mountains:
        from .summits import summits

        data["summits"] = summits(world)
        for s in data["summits"]:
            s["x"], s["y"] = disc.point(s["lon"], s["lat"])
        data["ranges"] = range_arcs(records, settings["range_names"], grid_dem, sea_mask(grid_dem, grid_wac) > .5, disc)
    write_sheet(work, data)
    print("height range", float(dem.min()), float(dem.max()), "labels", len(labels))

    return dict(script="nearside", style="moon",
                constants=dict(SHEET=data, BASE=base, HEIGHTS=work / "heights.png", **extra))
