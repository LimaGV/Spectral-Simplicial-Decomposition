"""Port a preserved snapshot; never modify or import the original project in place."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "archive/legacy/recovered/simplexo_espectral"
MODULES = ["spectral", "desc", "problems", "turning", "experiment", "desc_experiment",
           "analysis", "desc_analysis", "minimize_overlap"]


def main():
    target = ROOT / "src/dse/_legacy"
    target.mkdir(parents=True, exist_ok=True)
    (target / "__init__.py").write_text('"""Namespaced historical implementation; not the new campaign runner."""\n')
    records = []
    for name in MODULES:
        original = SOURCE / f"{name}.py"
        text = original.read_text(encoding="utf-8")
        for module in MODULES:
            text = text.replace(f"from {module} import ", f"from .{module} import ")
        if name == "turning":
            text = text.replace('DATA = Path(__file__).resolve().parent / "data" / "turning_ccd.csv"',
                                'import os\nDATA = Path(os.environ.get("DSE_TURNING_DATA", '
                                'Path(__file__).resolve().parents[3] / "data/raw/turning_ccd.csv"))')
        if name == "experiment":
            text = text.replace('CONFIG = HERE / "experiment_config.yaml"',
                                'CONFIG = HERE / "experiment_config.yaml"')
        destination = target / original.name
        destination.write_text(text, encoding="utf-8", newline="\n")
        records.append({"source": f"simplexo_espectral/{original.name}",
                        "source_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
                        "port": destination.relative_to(ROOT).as_posix(),
                        "port_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
                        "changes": "relative imports; local-only turning data path"})
    (target / "experiment_config.yaml").write_bytes((SOURCE / "experiment_config.yaml").read_bytes())
    raw = ROOT / "data/raw"
    raw.mkdir(parents=True, exist_ok=True)
    (raw / "turning_ccd.csv").write_bytes((SOURCE / "data/turning_ccd.csv").read_bytes())
    tests = ROOT / "tests/recovered"
    tests.mkdir(parents=True, exist_ok=True)
    (tests / "experiment_config.yaml").write_bytes((SOURCE / "experiment_config.yaml").read_bytes())
    for original in SOURCE.glob("test_*.py"):
        text = original.read_text(encoding="utf-8")
        for module in MODULES:
            text = text.replace(f"from {module} import ", f"from dse._legacy.{module} import ")
        if original.name == "test_desc.py":
            # This complete test module needs the original industrial CCD.
            text = ('import pytest\nfrom dse._legacy.turning import DATA\n'
                    'pytestmark = pytest.mark.skipif(not DATA.exists(), '
                    'reason="local recovered industrial CCD unavailable")\n' + text)
        (tests / original.name).write_text(text, encoding="utf-8")
    (ROOT / "docs/legacy_port_manifest.json").write_text(
        json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(f"Ported {len(records)} modules and two historical test modules")


if __name__ == "__main__":
    main()
