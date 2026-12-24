"""Grids of the Moon that several sheets need (kept in the cache)."""
import numpy as np

from .. import assets
from ..cache import cached
from ..grids import block_average

PPD = 32  # pixels per degree of the near-side grids
ROWS, COLS = 180 * PPD, 180 * PPD  # lat +90..-90, lon -90..+90


def _near(world, key, gain):
    spec = world["data"][key]

    def make(path):
        central = lambda width: (width // 4, width // 2)  # the middle 180 degrees of longitude
        np.save(path, block_average(assets.data(spec), ROWS, COLS, window=central, gain=gain))

    return cached("moon", f"near_{key}.npy", [spec["url"], PPD, gain], make)


def near_dem(world):
    return np.load(_near(world, "dem", 0.5))  # DN to metres


def near_wac(world):
    return np.load(_near(world, "wac", 1.0))


def near_selenoid(world, lmax=360):
    def make(path):
        from .selenoid import selenoid

        np.save(path, selenoid(assets.data(world["data"]["gravity"]), lmax))

    return np.load(cached("moon", "selenoid.npy", [world["data"]["gravity"]["url"], lmax, PPD], make))
