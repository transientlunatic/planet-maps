# Third-party material

The MIT licence in `LICENSE` covers the code in this repository. None of the items below is committed here:
`pip` installs the Python packages, and `planetmaps` downloads the rest into your cache when first needed.

## Downloaded by planetmaps

| What | Used for | Terms |
| --- | --- | --- |
| [d3](https://github.com/d3/d3) 7.9.2 | drawing | ISC, © Mike Bostock |
| Lato, EB Garamond ([fontsource](https://fontsource.org)) | lettering | SIL Open Font License 1.1 |
| LRO LOLA 118 m height model, LROC WAC 100 m mosaic | the Moon | NASA mission data, via [USGS Astrogeology](https://astrogeology.usgs.gov) |
| GRAIL GRGM1200A gravity model (copy in [llnl/SSAPy-Data](https://github.com/llnl/SSAPy-Data)) | the Moon's seas and summits | NASA mission data, from the PDS |
| MGS MOLA height model, MGS TES albedo, Viking colour mosaic | Mars | NASA mission data, via USGS Astrogeology |
| New Horizons height models and mosaics (Schenk et al. 2018) | Pluto and Charon | NASA mission data, via USGS Astrogeology |
| MESSENGER stereo height model and MDIS colour mosaic | Mercury | NASA mission data, via USGS Astrogeology |
| Magellan altimetry and radar (SAR) mosaics | Venus | NASA mission data, via USGS Astrogeology |
| [IAU Gazetteer of Planetary Nomenclature](https://planetarynames.wr.usgs.gov) | names | IAU / USGS |

The terms of the individual data products have not been checked one by one. Credit the sources as each sheet
does.

## Installed by pip

NumPy, SciPy, Shapely, contourpy, rasterio (BSD), Pillow (MIT-CMU), pyshp (MIT), Playwright (Apache-2.0),
and for the gravity and mountain sheets pyshtools (BSD-3-Clause) and Numba (BSD), each under its own licence.

## What you make

The HTML pages are self-contained: they carry copies of d3 and the fonts inside them. Sharing a page therefore
redistributes those, so keep this list with it or credit them alongside.
