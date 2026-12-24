"""Everything the maps are built from that is not in this repository (see THIRD_PARTY.md for the terms).

Files are downloaded the first time they are needed into $PLANETMAPS_CACHE (default ~/.cache/planetmaps).
`planetmaps fetch` gets them in advance; PLANETMAPS_OFFLINE=1 stops any download. npm packages are pinned
to a version and checked against the registry's hash; data files are checked against their size, since
the mosaics run to gigabytes.
"""
import base64
import hashlib
import io
import os
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

# npm package: (version, sha512 from the registry, files wanted as path prefixes)
NPM = {
    "d3": ("7.9.2", "ZKb/mONPVKzaO5UlcWcwN8bS4ezvQaYu+bsou+XgNABdGC800kwH651ADTbbTxMPHW13UlvbQafdmJQDk1w7Mg==",
           ("dist/d3.min.js",)),
    "@fontsource/lato": ("5.3.1", "3fCexcl0jgsXaKforqhq4OW8R+Fumi0hJMwQGFfbr6yOBWpKhv8HF5DeLnNMB2LKGbTnh8Mv2jvXIXSsEeZHGg==",
                         ("files/lato-latin-",)),
    "@fontsource/eb-garamond": ("5.3.1", "rKimc2/mIGE1pYiEr9AlORAUh53rpw1xFcbE98BDNnFo8b8J6mofOwxO+fdtTxmCQEX2Kj6JI5vRCMAhLZjdog==",
                                ("files/eb-garamond-latin-",)),
}


class Missing(RuntimeError):
    pass


def cache():
    default = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "planetmaps"
    return Path(os.environ.get("PLANETMAPS_CACHE", default))


def offline():
    return os.environ.get("PLANETMAPS_OFFLINE", "") not in ("", "0")


def _missing(path):
    return Missing(f"{path} is not there and PLANETMAPS_OFFLINE is set: run `planetmaps fetch` while online")


def _request(url):
    return urllib.request.Request(url, headers={"User-Agent": "planetmaps"})


def node(relative):
    """A file from an npm package, e.g. node("d3/dist/d3.min.js"), fetching the package if need be."""
    path = cache() / "node_modules" / relative
    if not path.exists():
        if offline():
            raise _missing(path)
        name = "/".join(relative.split("/")[:2 if relative.startswith("@") else 1])
        _fetch_npm(name, *NPM[name])
    return path


def _fetch_npm(name, version, digest, wanted):
    target = cache() / "node_modules" / name
    stamp = target / ".version"
    if stamp.exists() and stamp.read_text() == version:
        return
    print(f"fetching {name} {version}", file=sys.stderr)
    url = f"https://registry.npmjs.org/{name}/-/{name.split('/')[-1]}-{version}.tgz"
    with urllib.request.urlopen(_request(url)) as response:
        blob = response.read()
    if base64.b64encode(hashlib.sha512(blob).digest()).decode() != digest:
        raise RuntimeError(f"{name}: the download does not match its pinned hash")
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        for member in tar.getmembers():
            relative = member.name.partition("/")[2]
            if member.isfile() and relative.startswith(wanted) and ".." not in relative.split("/"):
                path = target / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(tar.extractfile(member).read())
    stamp.write_text(version)


def fetch_npm():
    """The drawing library and fonts."""
    for name, spec in NPM.items():
        _fetch_npm(name, *spec)


def path_of(spec):
    """Where a data file named in a world's settings is kept."""
    return cache() / "data" / spec["url"].rsplit("/", 1)[1]


def data(spec):
    """A data file, `spec` being {url, bytes} from a world's settings."""
    path = path_of(spec)
    if path.exists():
        return path
    if offline():
        raise _missing(path)
    size = spec.get("bytes")
    print(f"fetching {path.name}" + (f" ({size / 1e9:.2f} GB)" if size and size > 1e8 else ""), file=sys.stderr)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    try:
        with urllib.request.urlopen(_request(spec["url"])) as response, open(partial, "wb") as f:
            while block := response.read(1 << 20):
                f.write(block)
    except OSError as error:
        raise Missing(f"could not download {spec['url']}: {error}") from error
    if size and partial.stat().st_size != size:
        raise Missing(f"{path.name}: got {partial.stat().st_size} bytes, expected {size}")
    partial.replace(path)
    return path


def names(spec):
    """The IAU gazetteer shapefile (path without extension) from its zip."""
    archive = data(spec)
    stem = archive.stem
    folder = archive.parent / "names"
    if not (folder / f"{stem}.shp").exists():
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)
    return folder / stem
