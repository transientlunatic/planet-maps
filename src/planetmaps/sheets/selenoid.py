"""Height of a lunar equipotential above the 1737.4 km sphere, from GRAIL GRGM1200A.

W = gravity of the Moon (spherical harmonics) + rotation + the permanent Earth tide,
    in the body-fixed frame.  N = (W - <W>) / g, evaluated on the reference sphere,
so N averages to zero over the whole Moon.  The model is in principal-axis
coordinates and the LOLA heights in mean-Earth coordinates; the offset (under 1 km
on the ground) is ignored.
"""
import numpy as np
from scipy import ndimage

from .moon import PPD

R0 = 1737.4e3  # m, datum of the LOLA heights
OMEGA = 2 * np.pi / (27.321661 * 86400)  # synchronous rotation, rad/s
GM_EARTH = 3.986004418e14  # m^3/s^2
A = 384399e3  # mean Earth-Moon distance, m
STEP = 1 / 8  # degrees


def coefficients(path, lmax):
    with open(path) as f:
        head = f.readline().split(",")
        rref, gm = float(head[0]) * 1e3, float(head[1]) * 1e9
        c = np.zeros((2, lmax + 1, lmax + 1))
        for line in f:
            n, m, cnm, snm = line.split(",")[:4]
            n, m = int(n), int(m)
            if n > lmax:
                break
            c[0, n, m], c[1, n, m] = float(cnm), float(snm)
    return rref, gm, c


def selenoid(path, lmax=360, globe=False):
    """N on the near-side grid (lat +90..-90, lon -90..+90, 1/PPD degree), or the whole `globe`."""
    try:
        import pyshtools as pysh
    except ImportError as error:
        raise RuntimeError("the gravity sheets need pyshtools: pip install 'planetmaps[gravity]'") from error
    rref, gm, c = coefficients(path, lmax)
    c *= ((rref / R0) ** np.arange(lmax + 1))[None, :, None]
    c[0, 0, 0] = 0  # the point-mass term is constant on the sphere
    nlat = int(180 / STEP)
    grid = pysh.SHCoeffs.from_array(c, normalization="4pi", csphase=1).expand(
        grid="DH2", lmax=nlat // 2 - 1, extend=False)
    lat = np.radians(grid.lats())[:, None]
    lon = np.radians(grid.lons())[None, :]
    mass = gm / R0 * grid.data
    spin = 0.5 * (OMEGA * R0 * np.cos(lat)) ** 2 * np.ones_like(lon)
    tide = GM_EARTH * R0**2 / (2 * A**3) * (3 * (np.cos(lat) * np.cos(lon)) ** 2 - 1)
    g = gm / R0**2
    weight = np.cos(lat) * np.ones_like(lon)
    out = []
    for w in (mass, spin, tide):
        out.append((w - np.average(w, weights=weight)) / g)
    total = sum(out)

    # Onto the near-side grid: lat +90..-90, lon -90..+90, 1/PPD degree.
    y = 90 - (np.arange(180 * PPD) + .5) / PPD
    west, span = (-180, 360) if globe else (-90, 180)
    x = west + (np.arange(span * PPD) + .5) / PPD
    rows = (90 - y) / STEP
    cols = np.mod(x, 360) / STEP
    pick = lambda a: ndimage.map_coordinates(
        a, np.meshgrid(rows, cols, indexing="ij"), order=1, mode="grid-wrap").astype(np.float32)
    return pick(total)


