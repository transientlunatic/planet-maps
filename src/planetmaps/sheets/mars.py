"""Mars in two hemispheres.

Each is stereographic, centred on the equator, so it is conformal: round craters
stay round.  Scale at the edge is twice that at the centre.
"""
import json
import math

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.windows import Window
from scipy import ndimage

from .. import assets, gazetteer, relief
from ..cache import cached
from ..grids import sample
from ..projection import Disc, Stereographic
from . import write_sheet

N = 3400  # raster pixels across a disc
DISC = 1700  # disc diameter in page (CSS) pixels
PPD = 32
PPD_IN, F = 128, 4  # the MOLA mosaic, and the block it is averaged in


def ice_cover(viking):
    """The polar caps as the Viking cameras saw them: the only ground near a
    pole that is bright in blue light.  (TES albedo has holes at both poles and
    seasonal frost in the south, so it is no use for this.)"""
    with rasterio.open(viking) as d:
        blue = d.read(d.count, out_shape=(2880, 5760), resampling=Resampling.average).astype(np.float32)
    lat = 90 - (np.arange(2880) + .5) / 16
    return (np.clip((blue - 115) / 40, 0, 1) * ((lat > 65) | (lat < -75))[:, None]).astype(np.float32)


def read_heights(dem, summits):
    """The 1/32 degree grid, and the extremes and summit heights from the full one."""
    with rasterio.open(dem) as d:
        assert (d.width, d.height) == (360 * PPD_IN, 180 * PPD_IN)
        out = np.empty((d.height // F, d.width // F), np.float32)
        low, high = (1e9, 0, 0), (-1e9, 0, 0)
        for i in range(0, d.height, 512):
            a = d.read(1, window=Window(0, i, d.width, 512))
            for best, pick in ((0, np.argmin), (1, np.argmax)):
                r, c = np.unravel_index(pick(a), a.shape)
                here = (int(a[r, c]), 90 - (i + r + .5) / PPD_IN, -180 + (c + .5) / PPD_IN)
                if best == 0 and here[0] < low[0]:
                    low = here
                if best == 1 and here[0] > high[0]:
                    high = here
            out[i // F:(i + 512) // F] = a.reshape(512 // F, F, d.width // F, F).mean((1, 3), dtype=np.float32)
        peaks = {}
        for name, (lat, lon) in summits.items():
            n = int(2.5 * PPD_IN)
            r, c = int((90 - lat) * PPD_IN), int((lon + 180) * PPD_IN)
            a = d.read(1, window=Window(c - n, r - n, 2 * n, 2 * n))
            i, j = np.unravel_index(np.argmax(a), a.shape)
            peaks[name] = dict(h=int(a[i, j]), lat=90 - (r - n + i + .5) / PPD_IN, lon=-180 + (c - n + j + .5) / PPD_IN)
    return out, dict(low=low, high=high, peaks=peaks)


def grids(world):
    """Heights, extremes, TES albedo and polar ice, from the cache."""
    spec = world["data"]
    key = [spec["dem"]["url"], world["summits"]]

    def heights(path):
        out, extremes = read_heights(assets.data(spec["dem"]), world["summits"])
        path.with_name("extremes.json").write_text(json.dumps(extremes, indent=1))
        np.save(path, out)

    def albedo(path):
        with rasterio.open(assets.data(spec["albedo"])) as d:
            a = d.read(1)
        a[a < 0] = np.nan
        np.save(path, a)

    dem = cached("mars", "dem32.npy", key, heights)
    return (np.load(dem), json.loads(dem.with_name("extremes.json").read_text()),
            np.load(cached("mars", "albedo.npy", [spec["albedo"]["url"]], albedo)),
            np.load(cached("mars", "ice.npy", [spec["colour"]["url"]],
                           lambda path: np.save(path, ice_cover(assets.data(spec["colour"]))))))


def resample(grid, stereo):
    """Sample a global lat/lon grid onto one projected hemisphere."""
    xs = stereo.centres(N)
    out = np.empty((N, N), np.float32)
    for i in range(0, N, 400):
        x, y = np.meshgrid(xs, -xs[i:i + 400])
        lon, lat = stereo.inverse(x, y)
        out[i:i + 400] = sample(grid, lon, lat)
    return out


def rasters(side, stereo, dem, albedo, ice, palettes, breaks, work):
    rho = stereo.rho(N)
    res = 2 * stereo.limb / N
    _, light = relief.disc_light(dem, res * 1000, (1 + (rho / stereo.limb) ** 2, 4.0), .8, .8)
    off = rho > stereo.limb
    cap = resample(ice, stereo)[..., None]
    snow = np.array([246, 248, 250], np.float32)
    files = {}
    for name, colours in palettes.items():
        tint = relief.ramp(dem, list(zip(breaks, colours)))
        for suffix, ground in (("", tint), ("_ice", tint + (snow - tint) * cap * .92)):
            img = np.clip(ground * light, 0, 255)
            img[off] = relief.PAPER
            files[name + suffix] = work / f"{side}_{name}{suffix}.jpg"
            relief.save_jpg(img, files[name + suffix], 86)
    # Dark markings, to multiply over the relief: white where the ground is bright.
    a = ndimage.gaussian_filter(resample(albedo, stereo), 3)
    # South of 70 S the TES map is streaked with frost and gaps, so fade it out.
    fade = resample(np.clip((np.linspace(90, -90, 1440, dtype=np.float32) + 76) / 8, 0, 1)[:, None].repeat(2880, 1), stereo)
    dark = (np.clip((.215 - a) / .09, 0, 1) * fade)[..., None] * (1 - cap)
    img = 255 + (np.array([120, 126, 140], np.float32) - 255) * dark
    img[off] = 255
    files["marks"] = work / f"{side}_marks.jpg"
    Image.fromarray(img.astype(np.uint8)).resize((N // 2, N // 2), Image.BOX).save(files["marks"], quality=86)
    return files


def contours(dem, stereo, levels):
    res = 2 * stereo.limb / N
    z = ndimage.gaussian_filter(dem, 3.0)
    z = np.ma.masked_array(z, stereo.rho(N) > stereo.limb - 2 * res)
    parts, labels = relief.trace(z, DISC / N, levels, 30, 80, 60, 480)
    return ("".join(d for level, d in parts if level != 0), "".join(d for level, d in parts if level == 0),
            labels)


def build(world, sheet, work):
    radius = world["radius_km"]
    dem32, ext, albedo, ice = grids(world)
    # No data within a few degrees of either pole: repeat the nearest value.
    hole = (albedo <= .061) & (np.abs(90 - (np.arange(albedo.shape[0]) + .5) / 8) > 80)[:, None]
    idx = ndimage.distance_transform_edt(hole, return_distances=False, return_indices=True)
    albedo = albedo[tuple(idx)]
    records = gazetteer.records(world["data"]["names"])
    breaks, palettes = world["tints"]["breaks"], world["tints"]["palettes"]
    side_of = lambda lon: "west" if lon < 0 else "east"

    data = dict(disc=DISC, R=radius, breaks=breaks, palettes=palettes, sides={}, lettering=world["lettering"])
    base = {}
    for side, lon0 in world["hemispheres"].items():
        stereo = Stereographic(lon0=lon0, radius=radius)
        disc = Disc(stereo, DISC)
        dem = resample(dem32, stereo)
        base[side] = rasters(side, stereo, dem, albedo, ice, palettes, breaks, work)
        lines, zero, labels = contours(dem, stereo, world["contours"]["levels"])
        base[side]["heights"] = work / f"{side}_heights.png"
        relief.heights_png(dem[::4, ::4], base[side]["heights"])
        feats = []
        for r in records:
            if side_of(r["lon"]) != side:
                continue
            x, y = disc.point(r["lon"], r["lat"])
            k = 2 / (1 + math.cos(math.radians(r["lat"])) * math.cos(math.radians(r["lon"] - lon0)))
            d = round(r["diameter"], 1)
            feats.append(dict(name=r["name"], kind=r["kind"], d=d, lon=r["lon"], lat=r["lat"],
                              x=x, y=y, r=round(d / 2 * k * disc.scale, 1)))
        sites = []
        for name, year, lat, lon in world["features"]["sites"]:
            if side_of(lon) != side:
                continue
            x, y = disc.point(lon, lat)
            row, col = int((90 - lat) * PPD), int((lon + 180) * PPD)
            sites.append(dict(name=name, year=year, x=x, y=y, h=round(float(dem32[row, col]))))
        peaks, extremes = [], {}
        for name, p in ext["peaks"].items():
            if side_of(p["lon"]) == side:
                x, y = disc.point(p["lon"], p["lat"])
                peaks.append(dict(name=name, h=p["h"], x=x, y=y))
        for key in ("low", "high"):
            h, lat, lon = ext[key]
            if side_of(lon) == side:
                x, y = disc.point(lon, lat)
                extremes[key] = dict(h=h, x=x, y=y)
        curves = [dict(text=c["text"], cls=c["cls"], pts=[disc.point(lo, la) for lo, la in c["pts"]])
                  for c in world["features"]["curves"] if c["side"] == side]
        data["sides"][side] = dict(
            lon0=lon0, contours=lines, zero=zero, clabels=labels,
            graticule=disc.graticule(range(-60, 90, 30), [lon0 + lo for lo in (-60, -30, 0, 30, 60)]),
            features=feats, sites=sites, peaks=peaks, extremes=extremes, curves=curves)
        print(side, float(dem.min()), float(dem.max()), len(labels))
    write_sheet(work, data)
    return dict(script="mars", style="mars", constants=dict(SHEET=data, BASE=base),
                variants={"rust": "", "hill": "-hill"})
