"""The IAU Gazetteer of Planetary Nomenclature, from its shapefiles."""
import shapefile

from . import assets


def records(spec):
    """Each feature's attributes, plus `lon` (-180..180), `lat`, `name` and `kind`."""
    out = []
    for rec in shapefile.Reader(str(assets.names(spec))).records():
        r = rec.as_dict()
        r["lon"] = (r["center_lon"] + 180) % 360 - 180
        r["lat"] = r["center_lat"]
        r["name"] = r["clean_name"]
        r["kind"] = r["type"].split(",")[0]
        out.append(r)
    return out
