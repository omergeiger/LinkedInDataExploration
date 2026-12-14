"""Build the mock zip that ships with the repo: data_mock/raw/Complete_LinkedInDataExport_<date>.zip.

Runs mock_export.py with its default seed and date, so the zip is the same byte for byte on
every build; check_mock.py fails when the committed zip differs from a fresh build. Every
value in it is invented. Run the pipeline on it with ./run.sh --mock.

Run: .venv/bin/python -I src/mock_utils/make_mock_zip.py [--out data_mock/raw]
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def build(out: Path) -> Path:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        subprocess.run([sys.executable, "-I", str(REPO / "src/mock_utils/mock_export.py"), "--out", str(tmp)],
                       check=True, capture_output=True, text=True)
        made = next(tmp.glob("*.zip"))
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("*.zip"):   # one mock zip only
            old.unlink()
        dest = out / made.name
        shutil.copyfile(made, dest)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=REPO / "data_mock/raw")
    a = ap.parse_args()
    dest = build(a.out)
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
