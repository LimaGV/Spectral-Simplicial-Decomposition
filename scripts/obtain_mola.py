"""Obtain exact author files for local use; do not commit or redistribute them."""

import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

from dse.environment import ROOT
from dse.mola import FIGURE_SHA256, SOURCE_SHA256, UPSTREAM_COMMIT

FILES = {"mola.py": SOURCE_SHA256, "LFND.mat": FIGURE_SHA256,
         "examples/main.py": "a5d7391d22776fbe6f7ad96a8745b4f6a8d0f97d5a73c10be0243040dabeb2c0"}


def obtain(destination):
    for name, digest in FILES.items():
        target = destination / name
        if target.is_file() and hashlib.sha256(target.read_bytes().replace(b"\r\n", b"\n") if name.endswith(".py") else target.read_bytes()).hexdigest() == digest:
            continue
        url = f"https://raw.githubusercontent.com/PEREIRAJLJ/lichtenberg-algorithms/{UPSTREAM_COMMIT}/lichtenberg/{name}"
        with urlopen(url, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Author download hash mismatch: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print(f"Obtained pinned local author file: {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=ROOT / "tmp/mola-upstream/lichtenberg")
    obtain(parser.parse_args().destination)
