"""The shared look: height tints, Imhof-style hill shading, contour lines."""
import math

import contourpy
import numpy as np
from PIL import Image
from scipy import ndimage
from shapely.geometry import LineString

# The Imhof gradient of the hill map: blue-violet shadow, warm cream light.
IMHOF = [(0, "#3e4880"), (70, "#7480ac"), (130, "#c6c8d0"), (180, "#ece6d0"),
         (225, "#faf3d6"), (255, "#fff9e0")]
PAPER = np.array([251, 248, 240], np.float32)


def rgb(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def ramp(values, stops):
    """Colours (float32, shape + (3,)) for `values` from (value, "#rrggbb") stops."""
    v = [s[0] for s in stops]
    c = np.array([rgb(s[1]) for s in stops], np.float32)
    return np.stack([np.interp(values, v, c[:, k]).astype(np.float32) for k in range(3)], -1)


def hillshade(gx, gy, azimuth, altitude=45.0):
    """Brightness 0..255 of slopes (east, north) lit from `azimuth`."""
    az, alt = math.radians(azimuth), math.radians(altitude)
    s = math.sin(alt) - math.cos(alt) * (gx * math.sin(az) + gy * math.cos(az))
    return np.clip(s / np.sqrt(1 + gx * gx + gy * gy), 0, 1) * 255


def shade(gx, gy):
    """Mostly north-west light, softened with three more directions."""
    multi = sum(w * hillshade(gx, gy, a) for a, w in ((225, .15), (270, .2), (315, .45), (360, .2)))
    return .45 * hillshade(gx, gy, 315) + .55 * multi


def light(shading, strength):
    """What to multiply the height tint by: 1 on flat ground."""
    flat = ramp(np.array([math.sin(math.radians(45)) * 255]), IMHOF)[0]
    return 1 + (ramp(shading, IMHOF) / flat - 1) * strength


def disc_light(dem, metres_per_pixel, factors, strength, smooth):
    """Lighting of a stereographic disc: the shading and the light.

    `factors` multiply the slopes in turn: the projection's scale factor and the vertical exaggeration.
    """
    gy, gx = np.gradient(ndimage.gaussian_filter(dem, smooth), metres_per_pixel)
    for factor in factors:
        gx, gy = gx * factor, gy * factor
    shading = shade(gx, -gy)  # east, north on the page
    return shading, light(shading, strength)


def save_jpg(image, path, quality):
    Image.fromarray(image.astype(np.uint8)).save(path, quality=quality)


def heights_png(z, path, offset=10000, flag=None):
    """Heights packed into red and green (and a flag in blue) for the hover read-out."""
    v = np.clip(z + offset, 0, 65535).astype(np.uint16)
    blue = v * 0 if flag is None else flag
    Image.fromarray(np.dstack([v >> 8, v & 255, blue]).astype(np.uint8)).save(path)


def path_d(points):
    return "M" + "L".join(f"{a:.1f},{b:.1f}" for a, b in points)


def trace(z, px, levels, min_length, label_start, label_end, label_step, simplify=.4):
    """Contour lines of a (possibly masked) raster in page pixels, `px` per raster pixel.

    Returns [(level, path)] and candidate places [x, y, angle, level] for height figures,
    on reasonably straight stretches, never upside down.
    """
    gen = contourpy.contour_generator(z=z)
    parts, labels = [], []
    for level in levels:
        for line in gen.lines(level):
            if len(line) < 3:
                continue
            g = LineString((line + .5) * px)
            if g.length < min_length:
                continue
            g = g.simplify(simplify)
            parts.append((level, path_d(g.coords)))
            s = label_start
            while s < g.length - label_end:
                a, b, m = g.interpolate(s - 20), g.interpolate(s + 20), g.interpolate(s)
                if math.hypot(b.x - a.x, b.y - a.y) > 37:
                    ang = (math.degrees(math.atan2(b.y - a.y, b.x - a.x)) + 90) % 180 - 90
                    labels.append([round(m.x, 1), round(m.y, 1), round(ang), level])
                    s += label_step
                else:
                    s += 30
    return parts, labels


def outlines(z, px, level, min_length, simplify):
    """Plain contour paths at one level, such as a shore or the limit of the data."""
    gen = contourpy.contour_generator(z=z)
    out = []
    for line in gen.lines(level):
        if len(line) < 3:
            continue
        g = LineString((line + .5) * px)
        if g.length > min_length:
            out.append(path_d(g.simplify(simplify).coords))
    return "".join(out)
