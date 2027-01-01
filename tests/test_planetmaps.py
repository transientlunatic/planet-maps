import json
import tomllib
import zipfile
from pathlib import Path

import numpy as np
import pytest
import rasterio
import shapefile

from planetmaps import assets, cli, worlds
from planetmaps.grids import block_average, extremes, fill_gaps, west_edge
from planetmaps.projection import Disc, Stereographic, TransverseMercator
from planetmaps.sheets import disc as disc_sheet
from planetmaps.sheets import recipe, summits

ROOT = Path(__file__).parent.parent


def test_every_sheet_has_a_recipe_and_its_data():
    known = worlds.sheets()
    assert set(known) == {"moon", "moon-hemispheres-seas", "moon-apennines", "moon-near-side", "moon-seas", "moon-mountains", "mars", "mercury", "pluto", "venus"}
    for world, sheet in known.values():
        assert hasattr(recipe(sheet["recipe"]), "build")
        assert all(spec["url"].startswith("https://") for spec in world["data"].values())


def test_example_world_reads():
    world = tomllib.loads((ROOT / "docs/new-world.toml").read_text(encoding="utf-8"))
    assert world["sheet"][0]["recipe"] == "disc"
    assert len(world["disc"]["breaks"]) == len(world["disc"]["colours"])


@pytest.mark.parametrize("projection", [Stereographic(), Stereographic(25, 180, 1188.3), TransverseMercator(1737.4)])
def test_projections_invert(projection):
    lon0 = getattr(projection, "lon0", 0)
    lon, lat = np.array([lon0 - 40.0, lon0 + 3, lon0 + 55]), np.array([-35.0, 12, 60])
    x, y = projection.forward(lon, lat)[:2]
    back_lon, back_lat = projection.inverse(x, y)
    np.testing.assert_allclose(back_lon % 360, lon % 360)
    np.testing.assert_allclose(back_lat, lat)


def test_disc_centre_and_limb():
    disc = Disc(Stereographic(radius=10), 1000)
    assert disc.point(0, 0) == [500.0, 500.0]
    assert disc.point(90, 0) == [1000.0, 500.0]
    assert disc.point(0, 90) == [500.0, 0.0]


def test_pluto_outlines_join_across_longitude_zero():
    # a mismatch here shows as a step in the edge of the coloured area near the north pole
    world = worlds.load(worlds.HERE / "pluto.toml")
    doubtful = world["bodies"]["pluto"]["doubtful"]
    west, east = doubtful["outlines"][:2]
    assert west[0][0] == 0 and east[-2][0] == doubtful["width"]
    assert west[0][1] == east[-2][1]


def test_prominence_of_two_hills():
    h = np.zeros((5, 12), np.float32)
    h[2, 1:8] = [2, 9, 4, 3, 5, 7, 1]
    order = np.argsort(-h.ravel(), kind="stable").astype(np.int32)
    drop = summits.prominence(h.ravel(), order, *h.shape).reshape(h.shape)
    assert drop[2, 2] == 9  # the highest summit: down to the lowest ground
    assert drop[2, 6] == 4  # the second: 7, less the col at 3


@pytest.mark.parametrize("lon_0, west", [(180, 0), (0, -180)])
def test_where_a_mosaic_starts_is_read_from_the_file(tmp_path, lon_0, west):
    # MESSENGER's heights are centred on 180 and its images on 0: assuming one turned Mercury half way round
    radius = 2439400
    half = np.pi * radius
    path = tmp_path / "mosaic.tif"
    z = np.zeros((4, 8), np.int16)
    z[1, 1] = -7
    with rasterio.open(path, "w", driver="GTiff", width=8, height=4, count=1, dtype="int16",
                       crs=f"+proj=eqc +lon_0={lon_0} +R={radius} +units=m +no_defs",
                       transform=rasterio.transform.from_bounds(-half, -half / 2, half, half / 2, 8, 4)) as d:
        d.write(z, 1)
    assert west_edge(path) == west
    assert extremes(path, gain=0.5)["low"] == [-3.5, west + 67.5, 22.5]


def test_holes_in_a_height_model_are_left_out_of_averages_and_filled(tmp_path):
    z = np.full((4, 8), 10, np.int16)
    z[0:2, 0:2] = -32768  # a whole cell missing
    z[0, 2] = -32768      # one pixel of a cell missing
    path = tmp_path / "holes.tif"
    with rasterio.open(path, "w", driver="GTiff", width=8, height=4, count=1, dtype="int16", nodata=-32768) as d:
        d.write(z, 1)
    grid = block_average(path, 2, 4, gaps=True)
    assert np.isnan(grid[0, 0]) and np.all(grid.ravel()[1:] == 10)
    filled, gap = fill_gaps(grid)
    assert gap.sum() == 1 and np.allclose(filled, 10)


def test_features_listed_twice_are_kept_once():
    record = dict(name="Lange", kind="Crater", lat=6.3, lon=179.5)
    again = dict(record, lat=6.4, lon=-179.9)  # the same place, the other side of 180
    elsewhere = dict(record, lat=-40.0)
    assert disc_sheet.unique([record, again, elsewhere]) == [record, elsewhere]


@pytest.fixture
def small_world(tmp_path, monkeypatch):
    """A made-up world with its data already in the cache, so that nothing large is downloaded."""
    monkeypatch.setenv("PLANETMAPS_CACHE", str(tmp_path / "cache"))
    data = assets.cache() / "data"
    data.mkdir(parents=True)
    lon = np.radians(np.arange(720) / 2 - 180)
    lat = np.radians(90 - np.arange(360) / 2)[:, None]
    z = (3000 * np.sin(3 * lon) * np.cos(lat)).astype(np.int16)
    with rasterio.open(data / "test_dem.tif", "w", driver="GTiff", width=720, height=360, count=1, dtype="int16") as d:
        d.write(z, 1)
    stem = tmp_path / "test_names"
    with shapefile.Writer(str(stem)) as w:
        for field in ("clean_name", "type"):
            w.field(field, "C")
        for field in ("diameter", "center_lon", "center_lat"):
            w.field(field, "N", decimal=3)
        for name, kind, d, x, y in (("Big Plain", "Planitia, planitiae", 800, 40, 10), ("Deep Hole", "Crater, craters", 200, -60, -20)):
            w.point(x, y)
            w.record(name, kind, d, x, y)
    with zipfile.ZipFile(data / "test_names.zip", "w") as z_:
        for suffix in (".shp", ".shx", ".dbf"):
            z_.write(stem.with_suffix(suffix), stem.name + suffix)
    settings = (ROOT / "docs/new-world.toml").read_text(encoding="utf-8")
    start, end = settings.index("[data.dem]"), settings.index("[grid]")
    settings = (settings[:start] + '[data.dem]\nurl = "https://example.invalid/test_dem.tif"\n'
                '[data.names]\nurl = "https://example.invalid/test_names.zip"\n\n' + settings[end:])
    for old, new in (("pixels_per_degree = 16", "pixels_per_degree = 2"), ("gain = 0.5", "gain = 1.0"),
                     ("size = 1700", "size = 500"), ("raster = 3400", "raster = 600")):
        settings = settings.replace(old, new)
    path = tmp_path / "test.toml"
    path.write_text(settings, encoding="utf-8")
    return path


def test_a_new_world_from_settings_alone(small_world, tmp_path):
    """Draw it, print it and open the interactive page (needs the network for d3 and the fonts)."""
    out = tmp_path / "out"
    cli.build(cli.parser().parse_args(["build", "--world", str(small_world), "new-world", "-o", str(out)]))
    for suffix in ("html", "png", "pdf"):
        assert (out / f"new-world-two-hemispheres.{suffix}").stat().st_size > 10_000
    sheet = json.loads((out / "work/new-world/sheet.json").read_text())
    assert [f["name"] for disc in sheet["discs"] for f in disc["features"]] == ["Deep Hole", "Big Plain"]
