"""Map pseudonym codes back to names: .venv/bin/python -I src/pipeline/reveal.py P0042 [P0107 ...]

Claude may run this only when the owner's question needs the name (CLAUDE.md, privacy rules).
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import common as C  # noqa: E402

t = pd.read_csv(C.PRIVATE / "code_table.csv", dtype=str, keep_default_na=False)
names = dict(zip(t["code"], t["name"]))
for code in sys.argv[1:]:
    print(f"{code}\t{names.get(code, '(unknown code)')}")
