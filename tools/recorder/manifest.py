"""Generate manifest.json for convert.py output; print the SHA-256 to pin in clients."""

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def generate(root, release=None):
    destination = release or root
    destination.mkdir(parents=True, exist_ok=True)
    parts = {}
    for path in sorted(root.glob("*/*.parquet")):
        key = path.relative_to(root).as_posix()
        if not re.fullmatch(r"[a-z0-9_-]+/\d{4}-(?:0[1-9]|1[0-2])\.parquet", key):
            raise ValueError(f"invalid monthly partition {key}")
        asset = key
        if release:
            asset = key.replace("/", "-")
            shutil.copyfile(path, release / asset)
        parts[key] = {"asset": asset, "sha256": digest(destination / asset)}
    if not parts:
        raise ValueError("no monthly Parquet partitions")
    manifest = destination / "manifest.json"
    manifest.write_bytes((json.dumps({"version": 1, "partitions": parts}, indent=2) + "\n").encode())
    return digest(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--release-dir", type=Path, help="stage flat GitHub Release assets")
    args = parser.parse_args()
    print(generate(args.root, args.release_dir))
