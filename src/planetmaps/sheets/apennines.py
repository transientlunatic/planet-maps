"""Moon sheet 1: Montes Apenninus and Apollo 15, transverse Mercator at full resolution.

Reads windows of the LOLA 118 m model and the LROC WAC 100 m mosaic (by range request
if the whole files are not in the cache).
"""
import math

import contourpy
import numpy as np
import rasterio
from PIL import Image
from rasterio.windows import from_bounds
from scipy import ndimage
from shapely.geometry import LineString

from .. import assets, gazetteer, relief
from ..cache import cached
from ..projection import TransverseMercator
from . import write_sheet

# The hill map's height tints, stretched over the Moon's relief.
HYPSO = [(-4800, "#aebfa2"), (-3000, "#c3d0b0"), (-2200, "#d3d9c0"), (-1600, "#e6e2d0"),
         (-900, "#e4dbce"), (-100, "#d6c9bb"), (700, "#c2ae9b"), (1500, "#ab9178"),
         (2400, "#93745a"), (3500, "#7b5b42")]
SEA = [(-4800, "#96aebd"), (-2500, "#b4c8d2"), (-1500, "#c8d7dc"), (500, "#d6dfe0")]


class Frame:
    """The sheet's extent, raster and page coordinates."""

    def __init__(self, world):
        s = world["apennines"]
        (self.x0, self.x1), (self.y0, self.y1) = s["x_km"], s["y_km"]
        self.res, self.map_w = s["km_per_pixel"], s["map_width"]
        self.window = s["window"]
        self.radius = world["radius_km"]
        self.projection = TransverseMercator(self.radius)
        self.w = round((self.x1 - self.x0) / self.res)
        self.h = round((self.y1 - self.y0) / self.res)
        self.scale = self.map_w / (self.x1 - self.x0)  # CSS px per km

    def page(self, x, y):
        return (x - self.x0) * self.scale, (self.y1 - y) * self.scale

    def point(self, lon, lat):
        return [round(float(v), 1) for v in self.page(*self.projection.forward(lon, lat))]

    def centres(self):
        return (self.x0 + (np.arange(self.w) + .5) * self.res,
                self.y1 - (np.arange(self.h) + .5) * self.res)


def window(world, frame, key):
    """The part of a mosaic under the sheet, as (array, affine transform)."""
    spec = world["data"][key]

    def make(path):
        local = assets.path_of(spec)
        if not local.exists() and assets.offline():
            raise assets.Missing(f"{local} is not there and PLANETMAPS_OFFLINE is set")
        source = local if local.exists() else "/vsicurl/" + spec["url"]
        km = frame.radius * 1000 * math.pi / 180  # source metres per degree
        west, south, east, north = frame.window
        print(f"reading a window of {spec['url'].rsplit('/', 1)[1]}")
        with rasterio.open(source) as d:
            w = from_bounds(west * km, south * km, east * km, north * km, d.transform).round_offsets().round_lengths()
            a = d.read(1, window=w)
            tr = d.window_transform(w)
        with open(path, "wb") as f:
            np.savez(f, a=a, tr=np.array(tr)[:6])

    return np.load(cached("moon", f"sheet1_{key}.npz", [spec["url"], frame.window], make))


def resample(z, frame, gain=1.0):
    a, (dx, _, ox, _, dy, oy) = z["a"].astype(np.float32) * gain, z["tr"]
    xs, ys = frame.centres()
    out = np.empty((frame.h, frame.w), np.float32)
    k = frame.radius * 1000 * math.pi / 180  # source metres per degree
    for i in range(0, frame.h, 500):
        x, y = np.meshgrid(xs, ys[i:i + 500])
        lon, lat = frame.projection.inverse(x, y)
        col = (lon * k - ox) / dx - 0.5
        row = (lat * k - oy) / dy - 0.5
        out[i:i + 500] = ndimage.map_coordinates(a, [row, col], order=1, mode="nearest")
    return out


def base_images(dem, wac, frame, work):
    soft = ndimage.gaussian_filter(dem, 0.6)
    gy, gx = np.gradient(soft, frame.res * 1000)
    gx, gy = gx * 2.0, -gy * 2.0  # east, north
    light = relief.light(relief.shade(gx, gy), 0.85)
    del gx, gy

    tint = relief.ramp(dem, HYPSO)
    # Mare: dark AND smooth, so shadowed highland and fresh crater floors stay out.
    # Worked at quarter size, since the mask has no fine detail.
    d4, w4 = dem[::4, ::4], wac[::4, ::4]
    rough = ndimage.uniform_filter(np.abs(d4 - ndimage.uniform_filter(d4, 4)), 10)
    rough = ndimage.gaussian_filter(rough, 6)
    albedo = ndimage.gaussian_filter(w4, 4)
    mare = np.clip((49 - albedo) / 6, 0, 1) * np.clip((48 - rough) / 20, 0, 1)
    mare = ndimage.gaussian_filter(mare, 2)
    mare = np.asarray(Image.fromarray(mare).resize((frame.w, frame.h), Image.BILINEAR))[..., None]
    sea = relief.ramp(dem, SEA)

    files = {}
    for key, name, ground in (("mare", "base", tint * (1 - mare) + sea * mare), ("plain", "base_nomare", tint)):
        files[key] = work / f"{name}.jpg"
        relief.save_jpg(np.clip(ground * light, 0, 255), files[key], 90)
    return files


def contours(dem, frame, interval=200):
    z = ndimage.gaussian_filter(dem, 2.0)
    gen = contourpy.contour_generator(z=z)
    lo = math.ceil(z.min() / interval) * interval
    out = {"minor": [], "index": []}
    px = frame.res * frame.scale  # page px per raster px
    for level in range(lo, int(z.max()) + 1, interval):
        parts = []
        for line in gen.lines(level):
            if len(line) < 3:
                continue
            g = LineString((line + 0.5) * px)
            if g.length < 14:
                continue
            parts.append(relief.path_d(g.simplify(0.35).coords))
        out["index" if level % 1000 == 0 else "minor"].append("".join(parts))
    return {k: "".join(v) for k, v in out.items()}


def features(records, dem, frame):
    res = frame.res
    feats = []
    for r in records:
        lon, lat = r["lon"], r["lat"]
        if abs(lon) > 20 or not 5 < lat < 40:
            continue
        x, y = frame.projection.forward(lon, lat)
        if not (frame.x0 < x < frame.x1 and frame.y0 < y < frame.y1):
            continue
        px, py = frame.page(x, y)
        f = dict(name=r["name"], kind=r["kind"], d=round(r["diameter"], 1),
                 x=round(float(px), 1), y=round(float(py), 1))
        if f["kind"] == "Mons" and f["name"].startswith("Mons ") and f["d"] >= 5:
            # Spot height: highest DEM cell within half the listed diameter.
            ci, cj = int((frame.y1 - y) / res), int((x - frame.x0) / res)
            n = max(int(r["diameter"] / 2 / res), 2)
            i0, j0 = max(ci - n, 0), max(cj - n, 0)
            win = dem[i0: ci + n, j0: cj + n]
            yy, xx = np.ogrid[: win.shape[0], : win.shape[1]]
            win = np.where((yy + i0 - ci) ** 2 + (xx + j0 - cj) ** 2 <= n * n, win, -1e9)
            i, j = np.unravel_index(np.argmax(win), win.shape)
            f["spot"] = [round((j0 + j + .5) * res * frame.scale, 1), round((i0 + i + .5) * res * frame.scale, 1),
                         int(round(float(win[i, j])))]
        feats.append(f)
    return feats


def build(world, sheet, work):
    frame = Frame(world)
    settings = world["apennines"]
    dem = resample(window(world, frame, "dem"), frame, 0.5)  # DN to metres
    wac = resample(window(world, frame, "wac"), frame)
    base = base_images(dem, wac, frame, work)
    relief.heights_png(dem[::4, ::4], work / "heights.png")  # coarse heights for the read-out

    xs, ys = frame.centres()
    top = np.unravel_index(np.argmax(dem), dem.shape)
    low = np.unravel_index(np.argmin(dem), dem.shape)

    def extreme(ij):
        x, y = frame.page(xs[ij[1]], ys[ij[0]])
        return dict(x=float(x), y=float(y), h=int(round(float(dem[ij]))))

    def line(pts):
        a = np.array(pts, float)
        t = np.linspace(0, 1, 60)
        s = np.linspace(0, 1, len(a))
        return [frame.point(np.interp(u, s, a[:, 0]), np.interp(u, s, a[:, 1])) for u in t]

    graticule = [dict(kind="lat", v=la, pts=[frame.point(lo, la) for lo in np.linspace(-16, 16, 129)])
                 for la in range(15, 35, 5)]
    graticule += [dict(kind="lon", v=lo, pts=[frame.point(lo, la) for la in np.linspace(10, 36, 105)])
                  for lo in range(-10, 11, 5)]

    sites = [dict(s) for s in settings["sites"]]
    for s in sites:
        s["x"], s["y"] = frame.point(s["lon"], s["lat"])
        x, y = frame.projection.forward(s["lon"], s["lat"])
        s["east"], s["north"] = float(x - frame.x0), float(y - frame.y0)
        s["h"] = int(round(float(dem[int((frame.y1 - y) / frame.res), int((x - frame.x0) / frame.res)])))

    data = dict(
        width=frame.map_w, height=round((frame.y1 - frame.y0) * frame.scale, 1), scale=frame.scale,
        ekm=frame.x1 - frame.x0, nkm=frame.y1 - frame.y0,
        contours=contours(dem, frame), features=features(gazetteer.records(world["data"]["names"]), dem, frame),
        sites=sites, graticule=graticule, high=extreme(top), low=extreme(low), ramp=HYPSO,
        curves=[dict(text=c["text"], cls=c["cls"], pts=line(c["pts"])) for c in settings["curves"]],
    )
    write_sheet(work, data)
    return dict(script="apennines", style="moon",
                constants=dict(SHEET=data, BASE=base, HEIGHTS=work / "heights.png"))
