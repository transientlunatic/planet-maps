"""Every summit on the Moon with its drop (topographic prominence).

Heights are above the selenoid (selenoid.py).  Drop is found on a 1/32 degree
(950 m) whole-Moon grid: cells are added from the highest down, and when two
islands meet, the lower island's summit has just found its key col.  Summit
heights are then re-read from the 118 m model.
"""
import json

import numpy as np
import rasterio
from rasterio.windows import Window

from .. import assets, gazetteer
from ..cache import cached
from ..grids import block_average
from .moon import PPD
from .selenoid import selenoid

ROWS, COLS = 180 * PPD, 360 * PPD
MIN_DROP = 500  # m


def find(parent, i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def prominence(h, order, rows, cols):
    """The drop at each cell of the flattened grid `h`; positive only at summits.  Compiled by numba."""
    parent = np.full(h.size, -1, np.int32)  # -1: still under water
    drop = np.zeros(h.size, np.float32)
    roots = np.empty(10, np.int32)
    for k in range(order.size):
        c = order[k]
        r, q = c // cols, c % cols
        n = 0
        for dr in range(-1, 2):
            for dq in range(-1, 2):
                rr, qq = r + dr, (q + dq) % cols
                if dr == 0 and dq == 0:
                    continue
                if rr < 0 or rr >= rows:  # over the pole
                    rr, qq = r, (q + dq + cols // 2) % cols
                nb = rr * cols + qq
                if parent[nb] >= 0:
                    root = find(parent, nb)
                    new = True
                    for j in range(n):
                        if roots[j] == root:
                            new = False
                    if new:
                        roots[n] = root
                        n += 1
        if n == 0:
            parent[c] = c  # a new summit
            continue
        best = roots[0]
        for j in range(1, n):
            if h[roots[j]] > h[best]:
                best = roots[j]
        parent[c] = best
        for j in range(n):
            if roots[j] != best:
                drop[roots[j]] = h[roots[j]] - h[c]
                parent[roots[j]] = best
    top = order[0]
    drop[top] = h[top] - h[order[order.size - 1]]
    return drop


def compiled():
    try:
        from numba import njit
    except ImportError as error:
        raise RuntimeError("the mountain sheet needs numba: pip install 'planetmaps[mountains]'") from error
    global find
    if not hasattr(find, "py_func"):
        find = njit(find)
    return njit(prominence)


def km(lat1, lon1, lat2, lon2):
    a, b = np.radians(lat1), np.radians(lat2)
    s = np.sin((b - a) / 2) ** 2 + np.cos(a) * np.cos(b) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * 1737.4 * np.arcsin(np.sqrt(s))


def fine_height(d, N, lat, lon):
    """Highest 118 m cell within about 1.5 km, above the selenoid; also where it is."""
    ppd = d.width / 360
    ry, rx = int(1.5 / 30.32 * ppd) + 1, int(1.5 / 30.32 * ppd / max(np.cos(np.radians(lat)), .05)) + 1
    ci, cj = int((90 - lat) * ppd), int((lon + 180) * ppd)
    a = d.read(1, window=Window(max(cj - rx, 0), max(ci - ry, 0), 2 * rx + 1, 2 * ry + 1))
    i, j = np.unravel_index(np.argmax(a), a.shape)
    y = 90 - (max(ci - ry, 0) + i + .5) / ppd
    x = -180 + (max(cj - rx, 0) + j + .5) / ppd
    n = N[min(int((90 - y) * PPD), ROWS - 1), min(int((x + 180) * PPD), COLS - 1)]
    return float(a[i, j]) * .5 - float(n), float(y), float(x)


def find_summits(world, out_path):
    N = selenoid(assets.data(world["data"]["gravity"]), 360, globe=True)
    tif = assets.data(world["data"]["dem"])
    h = block_average(tif, ROWS, COLS, gain=.5) - N  # DN to metres
    flat = h.ravel()
    order = np.argsort(-flat, kind="stable").astype(np.int32)
    drop = compiled()(flat, order, ROWS, COLS)
    cells = np.flatnonzero(drop >= MIN_DROP)
    lat = 90 - (cells // COLS + .5) / PPD
    lon = -180 + (cells % COLS + .5) / PPD
    near = np.abs(lon) <= 89.5
    print("summits with drop >=", MIN_DROP, ":", cells.size, "whole Moon,", near.sum(), "near side")

    feats = gazetteer.records(world["data"]["names"])
    craters = [r for r in feats if r["kind"] in ("Crater", "Satellite Feature") and r["diameter"] >= 25]
    c_lat = np.array([r["lat"] for r in craters])
    c_lon = np.array([r["lon"] for r in craters])
    c_rad = np.array([r["diameter"] / 2 for r in craters])

    out = []
    with rasterio.open(tif) as d:
        for c, la, lo in zip(cells[near], lat[near], lon[near]):
            hh, y, x = fine_height(d, N, la, lo)
            s = dict(lat=round(y, 3), lon=round(x, 3), h=round(hh), drop=round(float(drop[c])))
            ratio = km(la, lo, c_lat, c_lon) / c_rad
            rim = np.flatnonzero((ratio > .75) & (ratio < 1.25))
            centre = np.flatnonzero(ratio < .3)
            if rim.size:
                best = rim[np.argmax(c_rad[rim])]
                s["rim"] = craters[best]["name"]
            elif centre.size:
                s["central"] = craters[centre[np.argmin(c_rad[centre])]]["name"]
            out.append(s)

        # Named mountains take the highest summit inside their listed circle.
        for r in feats:
            if r["kind"] != "Mons" or not r["name"].startswith("Mons ") or abs(r["lon"]) > 89.5 or r["diameter"] < 5:
                continue
            inside = [s for s in out if "name" not in s and km(r["lat"], r["lon"], s["lat"], s["lon"]) < r["diameter"] / 2]
            if inside:
                max(inside, key=lambda s: s["h"])["name"] = r["name"]
                continue
            # No summit of its own at this threshold: take the highest ground, without a drop.
            i, j = int((90 - r["lat"]) * PPD), int((r["lon"] + 180) * PPD)
            ry = int(r["diameter"] / 2 / .948) + 1
            rx = int(ry / np.cos(np.radians(r["lat"]))) + 1
            yy, xx = np.mgrid[i - ry : i + ry + 1, j - rx : j + rx + 1]
            la_, lo_ = 90 - (yy + .5) / PPD, -180 + (xx + .5) / PPD
            v = np.where(km(r["lat"], r["lon"], la_, lo_) < r["diameter"] / 2, h[yy, xx], -1e9)
            a, b = np.unravel_index(np.argmax(v), v.shape)
            hh, y, x = fine_height(d, N, la_[a, b], lo_[a, b])
            out.append(dict(lat=round(y, 3), lon=round(x, 3), h=round(hh), drop=None, name=r["name"]))

    out_path.write_text(json.dumps(out))
    for t in (500, 1000, 1500, 2000, 3000):
        print("summits with drop >=", t, ":", sum((s["drop"] or 0) >= t for s in out))


def summits(world):
    key = [world["data"][k]["url"] for k in ("dem", "gravity", "names")] + [MIN_DROP, PPD]
    return json.loads(cached("moon", "summits.json", key, lambda path: find_summits(world, path)).read_text())
