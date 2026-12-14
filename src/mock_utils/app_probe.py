"""Render the app headless on a mock output folder and print what it shows, as JSON.

Used by check_mock.py. Runs the app twice: with real names off (the default) and on.
Prints {"off": {...}, "on": {...}}, each with the exceptions raised and all the text
shown (titles, captions, metrics, tables, select options). Refuses to run unless
LINKEDIN_DERIVED points at a folder other than data/derived/: never on real data.

Run: LINKEDIN_DERIVED=<mock output> .venv/bin/python -I src/mock_utils/app_probe.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "src/app/app.py"
TIMEOUT = 120   # seconds per run (the first one loads and caches the data)
KINDS = ["title", "header", "subheader", "markdown", "caption", "text", "metric", "dataframe", "table",
         "info", "warning", "error", "success", "selectbox", "multiselect", "toggle", "expander", "tabs"]
ATTRS = ["label", "value", "delta", "options", "help"]


def shown(at) -> str:
    out = []
    for kind in KINDS:
        for el in getattr(at, kind, []):
            for attr in ATTRS:
                try:
                    v = getattr(el, attr)
                except Exception:   # not every element has every attribute
                    continue
                if hasattr(v, "to_csv"):
                    v = v.to_csv()
                if v is not None:
                    out.append(str(v))
    return "\n".join(out)


def render(names_on: bool) -> dict:
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP), default_timeout=TIMEOUT)
    at.run()
    if names_on and not at.exception:
        at.toggle(key="show_real_names").set_value(True).run()
    return {"exceptions": [str(e.value) for e in at.exception], "text": shown(at),
            "tabs": len(at.tabs)}


def main() -> int:
    derived = os.environ.get("LINKEDIN_DERIVED", "")
    if not derived or Path(derived).resolve() == (REPO / "data/derived").resolve():
        print("app_probe: set LINKEDIN_DERIVED to a mock output folder (never data/derived/).", file=sys.stderr)
        return 2
    print(json.dumps({"off": render(False), "on": render(True)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
