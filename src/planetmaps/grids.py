"""Reducing the full mosaics and sampling global latitude/longitude grids."""
import numpy as np
import rasterio
from rasterio.windows import Window
from scipy import ndimage


def block_average(path, rows, cols, window=None, gain=1.0, band=1):
    """Average a raster (or the window (x0, width) of it) down to rows x cols."""
    with rasterio.open(path) as d:
        x0, width = window(d.width) if window else (0, d.width)
        out = np.empty((rows, cols), np.float32)
        ex = np.linspace(0, width, cols + 1).astype(int)
        ey = np.linspace(0, d.height, rows + 1).astype(int)
        for i in range(0, rows, 64):
            top, bottom = ey[i], ey[min(i + 64, rows)]
            a = d.read(band, window=Window(x0, top, width, bottom - top)).astype(np.float32)
            for j in range(min(64, rows - i)):
                strip = a[ey[i + j] - top: ey[i + j + 1] - top].mean(0)
                out[i + j] = np.add.reduceat(strip, ex[:-1]) / np.diff(ex)
    return out * gain


def west_edge(path):
    """Longitude of the first column of a global equirectangular raster, from its georeferencing.

    Mosaics from the same archive differ (MESSENGER's heights start at 0, its images at -180), so it is read
    rather than assumed.  A file with no georeferencing is taken to start at -180.
    """
    with rasterio.open(path) as d:
        if d.crs is None:
            return -180.0
        left = d.bounds.left
        if not d.crs.is_geographic:
            left = d.crs.to_dict().get("lon_0", 0) + 360 * left / (d.bounds.right - d.bounds.left)
        return (round(left, 3) + 180) % 360 - 180


def extremes(path, gain=1.0):
    """The lowest and highest pixels of a global raster: {low: [value, lon, lat], high: [...]}."""
    west = west_edge(path)
    found = {}
    with rasterio.open(path) as d:
        for top in range(0, d.height, 512):
            a = d.read(1, window=Window(0, top, d.width, min(512, d.height - top)), masked=True)
            for key, pick, better in (("low", np.ma.argmin, min), ("high", np.ma.argmax, max)):
                r, c = np.unravel_index(pick(a), a.shape)
                here = [float(a[r, c]) * gain, west + (c + .5) * 360 / d.width, 90 - (top + r + .5) * 180 / d.height]
                found[key] = better(found.get(key, here), here)
    return found


def sample(grid, lon, lat, west=-180, order=1):
    """Sample a global grid (rows +90 to -90, first column starting at `west`), wrapping in longitude."""
    ppd = grid.shape[1] / 360
    padded = np.concatenate([grid[:, -1:], grid, grid[:, :1]], 1)
    col = ((lon - west) % 360) * ppd - .5
    return ndimage.map_coordinates(padded, [(90 - lat) * ppd - .5, col + 1], order=order, mode="nearest",
                                   prefilter=False)
