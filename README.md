# planet-maps

Maps of other worlds in the style of a hill map: height tints, Imhof shading (blue-violet shadow, warm
light), contours, and names set in Lato and EB Garamond. Each sheet comes as a PNG, a PDF and a
self-contained interactive page drawn with D3.

| Sheet | What it is |
| --- | --- |
| `moon` | The whole Moon in two hemispheres, near side and far side, with the dark lava plains tinted as seas |
| `moon-hemispheres-seas` | Both hemispheres with water lying level with the Moon's own gravity |
| `moon-apennines` | Montes Apenninus and the Apollo 15 country, at full resolution |
| `moon-near-side` | The near side, with the dark lava plains tinted as seas |
| `moon-seas` | "The Moon with seas": water lying level with the Moon's own gravity, with a level slider |
| `moon-mountains` | Summits marked by their drop (topographic prominence) |
| `mars` | Mars in two hemispheres, in rust and in hill-map colours |
| `mercury` | Mercury in two hemispheres, with its bright rays, in stone and hill-map colours |
| `venus` | Venus in two hemispheres, with radar grain, the gaps in Magellan's coverage and the landers |
| `pluto` | Pluto and Charon, saying plainly where New Horizons did not measure heights |

## Making them

```sh
pip install -e ".[all]"        # ".": without the gravity and mountain sheets' extras
playwright install chromium    # or set PLANETMAPS_CHROMIUM to a Chrome you have
planetmaps list
planetmaps build pluto -o out
```

Nothing large is committed. Data, fonts and d3 are downloaded the first time they are needed, into
`~/.cache/planetmaps` (or `PLANETMAPS_CACHE`); intermediate grids are kept there too, and remade when the
settings they came from change. `planetmaps fetch <sheet>` downloads in advance. The mosaics are large:

| World | Download |
| --- | --- |
| Moon hemispheres, near side, seas, mountains | 14.6 GB (`moon-apennines` alone reads only the window it needs) |
| Mars | 2.9 GB |
| Mercury | 1.3 GB |
| Pluto and Charon | 1.2 GB |
| Venus | 0.25 GB |

See [THIRD_PARTY.md](THIRD_PARTY.md) for where everything comes from.

## How it fits together

```
src/planetmaps/
  worlds/*.toml       each world's settings: data, radius, colours, levels, names, sheets
  sheets/             one module per kind of sheet (disc.py needs settings only)
  projection.py  relief.py  grids.py  gazetteer.py       the shared core
  web/common.js  web/base.css                            the shared page furniture and type
  web/<sheet>.js                                         what each sheet letters, and in what order
```

## Adding a world

Copy [docs/new-world.toml](docs/new-world.toml), point it at a global height model (GeoTIFF, equirectangular,
+90 at the top) and the IAU gazetteer's zip, choose colours and contour levels, then:

```sh
planetmaps build --world my-world.toml new-world -o out   # or whatever id you give its sheet
```

That gives hemispheres with relief, contours and names placed by size. It is a first pass: tune the colours,
levels and `smallest_named_km` by eye, and check a few heights against published ones. Put the file in
`src/planetmaps/worlds/` to ship it. `worlds/mercury.toml` shows what else settings alone can do: more palettes, bright
ground from an image mosaic, marked places and chosen names, and `worlds/venus.toml` shows surface texture and
holes in the height model (`[grid] gaps = true`). A sheet that needs its own choices (as Mars and Pluto do) gets a module in
`sheets/` and a script in `web/`.

## Style rules

- Flat paper ground `#fbf8f0`; relief lit mostly from the upper left.
- Names are placed in order of importance, and one that would collide is left out, never overlapped.
- Official IAU names only; say on the sheet what the heights are measured from, and what is not known.

## Licence

The code is MIT (`LICENSE`).
