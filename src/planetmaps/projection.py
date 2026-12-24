"""The map projections.  x is east and y north, in the units of the radius given."""
import math

import numpy as np


class Stereographic:
    """Oblique stereographic about (lat0, lon0): conformal, so round craters stay round.

    A disc of one hemisphere has its limb at 2R, where the scale is twice that at the centre.
    """

    def __init__(self, lat0=0.0, lon0=0.0, radius=1.0):
        self.lat0, self.lon0, self.radius = lat0, lon0, radius
        self.limb = 2 * radius

    def forward(self, lon, lat):
        """x, y and the cosine of the angle from the centre."""
        lam, phi, p0 = np.radians(lon - self.lon0), np.radians(lat), math.radians(self.lat0)
        cosc = math.sin(p0) * np.sin(phi) + math.cos(p0) * np.cos(phi) * np.cos(lam)
        k = 2 * self.radius / (1 + np.maximum(cosc, -.9))
        x = k * np.cos(phi) * np.sin(lam)
        y = k * (math.cos(p0) * np.sin(phi) - math.sin(p0) * np.cos(phi) * np.cos(lam))
        return x, y, cosc

    def inverse(self, x, y):
        """Longitude and latitude in degrees."""
        rho = np.maximum(np.hypot(x, y), 1e-6 * self.radius)
        c = 2 * np.arctan(rho / self.limb)
        p0 = math.radians(self.lat0)
        lat = np.arcsin(np.clip(np.cos(c) * math.sin(p0) + y * np.sin(c) * math.cos(p0) / rho, -1, 1))
        lon = np.arctan2(x * np.sin(c), rho * math.cos(p0) * np.cos(c) - y * math.sin(p0) * np.sin(c))
        return self.lon0 + np.degrees(lon), np.degrees(lat)

    def centres(self, n, dtype=np.float32):
        """Projected x of the n pixel centres across the disc (y is its negative)."""
        return (-self.limb + (np.arange(n) + .5) * (2 * self.limb / n)).astype(dtype)

    def rho(self, n, dtype=np.float32):
        """Distance of every raster pixel from the centre, in projected units."""
        xs = self.centres(n, dtype)
        return np.hypot(*np.meshgrid(xs, xs))


class Disc:
    """A stereographic hemisphere drawn `size` CSS pixels across."""

    def __init__(self, projection, size):
        self.projection, self.size = projection, size
        self.scale = size / (2 * projection.limb)  # CSS pixels per projected unit

    def point(self, lon, lat):
        x, y, _ = self.projection.forward(lon, lat)
        limb = self.projection.limb
        return [round(float((x + limb) * self.scale), 1), round(float((limb - y) * self.scale), 1)]

    def angle(self, lon, lat):
        """Degrees from the centre of the disc."""
        return np.degrees(np.arccos(np.clip(self.projection.forward(lon, lat)[2], -1, 1)))

    def radius_on_page(self, lon, lat, diameter):
        """Half a feature's diameter (same units as the radius) as drawn at that place."""
        cosc = float(self.projection.forward(lon, lat)[2])
        return round(diameter / 2 * (2 / (1 + cosc)) * self.scale, 1)

    def graticule(self, lats, lons, points=121):
        """Parallels and meridians of a disc centred on the equator."""
        lon0 = self.projection.lon0
        out = [dict(kind="lat", v=la, pts=[self.point(lo, la) for lo in np.linspace(lon0 - 90, lon0 + 90, points)])
               for la in lats]
        out += [dict(kind="lon", v=lo, pts=[self.point(lo, la) for la in np.linspace(-90, 90, points)]) for lo in lons]
        return out

    def graticule_oblique(self, step=30):
        """Parallels and meridians of a tilted disc, cut where they leave it."""
        lines = [("lat", la, np.linspace(0, 360, 721), np.full(721, la)) for la in range(-90 + step, 90, step)]
        lines += [("lon", lo, np.full(361, lo), np.linspace(-90, 90, 361)) for lo in range(0, 360, step)]
        out = []
        limb = self.projection.limb
        for kind, v, lon, lat in lines:
            x, y, _ = self.projection.forward(lon, lat)
            segs, cur = [], []
            for a, b, c in zip((x + limb) * self.scale, (limb - y) * self.scale, self.angle(lon, lat)):
                if c <= 91:
                    cur.append([round(float(a), 1), round(float(b), 1)])
                elif cur:
                    segs.append(cur)
                    cur = []
            segs.append(cur)
            out += [dict(kind=kind, v=v, pts=s) for s in segs if len(s) > 1]
        return out


class TransverseMercator:
    """Spherical transverse Mercator with central meridian 0."""

    def __init__(self, radius):
        self.radius = radius

    def forward(self, lon, lat):
        lam, phi = np.radians(lon), np.radians(lat)
        x = self.radius * np.arctanh(np.cos(phi) * np.sin(lam))
        y = self.radius * np.arctan2(np.tan(phi), np.cos(lam))
        return x, y

    def inverse(self, x, y):
        d = y / self.radius
        lam = np.arctan2(np.sinh(x / self.radius), np.cos(d))
        phi = np.arcsin(np.sin(d) / np.cosh(x / self.radius))
        return np.degrees(lam), np.degrees(phi)
