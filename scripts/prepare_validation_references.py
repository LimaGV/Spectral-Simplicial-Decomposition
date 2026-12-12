"""Prepare pinned external audit references locally; never install system software."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile

from dse.environment import ROOT

CACHE = ROOT / ".cache/maf-validation"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-paper", action="store_true",
                        help="Also verify the recorded HTML snapshot; live publisher HTML can change")
    args = parser.parse_args()
    sources = json.loads((ROOT / "reports/validation/reference_sources.json").read_text())
    CACHE.mkdir(parents=True, exist_ok=True)
    for item in sources["downloads"]:
        if item["file"] == "cheng2017.html" and not args.include_paper:
            continue
        if item["file"].startswith("jdk") and os.name != "nt":
            continue  # Linux uses an explicitly supplied JDK on PATH.
        path = CACHE / item["file"]
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            request = urllib.request.Request(item["url"], headers={"User-Agent": "DSE-scientific-audit/1.0"})
            temporary = path.with_name(path.name + ".partial")
            with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            if digest(temporary) != item["sha256"]:
                raise ArithmeticError(f"Pinned SHA-256 mismatch: {item['file']}; keep the original manifest")
            temporary.replace(path)
        if digest(path) != item["sha256"]:
            raise ArithmeticError(f"Cached SHA-256 mismatch: {item['file']}")
    if os.name == "nt":
        if not (CACHE / "jdk").exists():
            with zipfile.ZipFile(CACHE / "jdk.zip") as archive:
                destination = (CACHE / "jdk").resolve()
                if any(not (destination / member.filename).resolve().is_relative_to(destination)
                       for member in archive.infolist()):
                    raise ValueError("Unsafe archive path")
                archive.extractall(destination)
        javac = next((CACHE / "jdk").rglob("javac.exe"))
    else:
        javac = shutil.which("javac")
        if not javac:
            raise RuntimeError("Provide JDK 21+ on PATH; no global installation is performed")
    if not (CACHE / "MOEAFramework-5.1").exists():
        with tarfile.open(CACHE / "moea-binary.tar.gz") as archive:
            archive.extractall(CACHE, filter="data")
    classes = CACHE / "classes"
    classes.mkdir(exist_ok=True)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    subprocess.run([str(javac), "-cp", str(CACHE / "MOEAFramework-5.1/lib/*"),
                    "-d", str(classes), str(ROOT / "validation/reference/MaFOracle.java")],
                   check=True, **flags)
    print("Verified pinned references and compiled the local adapter; no campaign was run")


if __name__ == "__main__":
    main()
