"""A world described wholly by its settings: stereographic hemispheres with tinted, shaded relief,
contours and graded names.  This is the quick way to add a world; see README.md and docs/new-world.toml.
"""
import numpy as np
from scipy import ndimage

from .. import assets, gazetteer, relief
from ..cache import cached
from ..grids import block_average, sample
from ..projection import Disc, Stereographic
from . import write_sheet


def grid(world):
    """Heights in metres on a global grid, rows +90 to -90, first column at `west` degrees."""
    spec, s = world["data"]["dem"], world["grid"]
    ppd, gain = s.get("pixels_per_degree", 16), s.get("gain", 1.0)

    def make(path):
        np.save(path, block_average(assets.data(spec), 180 * ppd, 360 * ppd, gain=gain))

    return np.load(cached(world["id"], "dem.npy", [spec["url"], ppd, gain], make))


def build(world, sheet, work):
    radius, style = world["radius_km"], world["disc"]
    west = world["grid"].get("west", -180)
    n, size = style.get("raster", 3400), style.get("size", 1700)
    stops = list(zip(style["breaks"], style["colours"]))
    heights = grid(world)
    records = gazetteer.records(world["data"]["names"])
    centres = [Stereographic(d.get("lat", 0), d["lon"], radius) for d in style["discs"]]
    # each feature goes on the disc it is nearest the middle of
    nearest = [int(np.argmax([c.forward(r["lon"], r["lat"])[2] for c in centres])) for r in records]

    discs, base = [], []
    for i, (stereo, spec) in enumerate(zip(centres, style["discs"])):
        disc = Disc(stereo, size)
        xs = stereo.centres(n)
        x, y = np.meshgrid(xs, -xs)
        lon, lat = stereo.inverse(x, y)
        rho = np.hypot(x, y) / stereo.limb
        dem = sample(heights, lon, lat, west)
        del x, y, lon, lat
        res = 2 * stereo.limb / n
        _, light = relief.disc_light(dem, res * 1000, (1 + rho ** 2, style.get("exaggeration", 3.0)), .8, .8)
        img = np.clip(relief.ramp(dem, stops) * light, 0, 255)
        img[rho > 1] = relief.PAPER
        files = dict(image=work / f"disc{i}.jpg", heights=work / f"disc{i}_heights.png")
        relief.save_jpg(img, files["image"], 86)
        relief.heights_png(dem[::4, ::4], files["heights"], offset=style.get("height_offset", 20000))
        base.append(files)
        smooth = np.ma.masked_array(ndimage.gaussian_filter(dem, 3.0), rho > 1 - 2 / n)
        parts, labels = relief.trace(smooth, size / n, style["levels"], 30, 80, 60, 480)
        feats = []
        for r, where in zip(records, nearest):
            if where != i or disc.angle(r["lon"], r["lat"]) > 89 or r["kind"] == "Satellite Feature" or r["kind"].startswith("Albedo"):
                continue
            px, py = disc.point(r["lon"], r["lat"])
            feats.append(dict(name=r["name"], kind=r["kind"], d=round(r["diameter"], 1), x=px, y=py,
                              r=disc.radius_on_page(r["lon"], r["lat"], r["diameter"] / radius)))
        discs.append(dict(lat0=stereo.lat0, lon0=stereo.lon0, label=spec.get("label", ""),
                          contours="".join(d for _, d in parts), clabels=labels,
                          graticule=disc.graticule_oblique(), features=feats))

    data = dict(size=size, radius=radius, breaks=style["breaks"], colours=style["colours"], discs=discs,
                offset=style.get("height_offset", 20000), title=style["title"], subtitle=style.get("subtitle", ""),
                datum=style.get("datum", f"Heights in metres from a sphere of radius {radius} km"),
                credit=style["credit"], minimum=style.get("smallest_named_km", 0))
    write_sheet(work, data)
    return dict(script="disc", style="pluto", constants=dict(SHEET=data, BASE=base))
