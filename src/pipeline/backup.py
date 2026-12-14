"""Back up data/ to a folder the owner configured and approved.

Config: data/owner/backup.toml (gitignored with data/; example: data_mock/owner/backup.toml).
  [backup]
  enabled = true
  destination = "~/path/to/backup/folder/"   # ~ and * are expanded; * must match one folder
  source = "data/"                           # relative to the repo
  mirror = false                             # true: also delete at the destination what's gone locally
  exclude = []                               # rsync patterns

Approval: the owner approves one exact setup (source, resolved destination,
mirror, exclude). Claude may then run backups to that setup only; any change
needs a new approval. Approvals are stored in .claude/backup_approval.json,
which Claude is denied from writing, and --approve is denied to Claude.

  backup.py            sync, if the current setup is approved
  backup.py --check    show the setup, its fingerprint and whether it is approved
  backup.py --dry-run  what a sync would transfer (counts), if approved
  backup.py --approve  approve the current setup (the owner, with ! in Claude Code)
  backup.py --revoke   remove the approval

A sync or dry run prints counts only, never file names or contents. --check
and --approve show the source and destination paths, for the owner to check.
The source and destination may not overlap (either inside the other), so a
mirror can never delete the source.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONFIG = Path(os.environ.get("LINKEDIN_BACKUP_CONFIG", REPO / "data" / "owner" / "backup.toml"))
APPROVAL = REPO / ".claude" / "backup_approval.json"   # fixed on purpose: no override


class Stop(Exception):
    """A reason not to back up, shown to the user as is."""


def load_config() -> dict | None:
    if not CONFIG.exists():
        return None
    with CONFIG.open("rb") as f:
        cfg = tomllib.load(f).get("backup", {})
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "destination": str(cfg.get("destination", "")).strip(),
        "source": str(cfg.get("source", "data/")).strip(),
        "mirror": bool(cfg.get("mirror", False)),
        "exclude": sorted(str(x) for x in cfg.get("exclude", [])),
    }


def resolve_destination(raw: str) -> Path:
    """Expand ~ and a * in the folders above the last one. The parent must exist and be unique;
    only the last folder may be created."""
    if not raw:
        raise Stop("No destination in the config.")
    p = Path(os.path.expanduser(raw.rstrip("/")))
    parent, last = str(p.parent), p.name
    if glob.has_magic(last):
        raise Stop("A wildcard is allowed only above the last folder of the destination.")
    matches = sorted(glob.glob(parent)) if glob.has_magic(parent) else ([parent] if Path(parent).is_dir() else [])
    matches = [m for m in matches if Path(m).is_dir()]
    if not matches:
        raise Stop("The destination's parent folder does not exist (is the sync folder mounted?).")
    if len(matches) > 1:
        raise Stop(f"The destination pattern matches {len(matches)} folders; make it specific.")
    return (Path(matches[0]) / last).resolve()


def resolve(cfg: dict) -> dict:
    src = (REPO / cfg["source"]).resolve()
    if not src.is_dir() or not any(src.iterdir()):
        raise Stop("The source folder is missing or empty (see --check).")
    dest = resolve_destination(cfg["destination"])
    if dest == REPO or REPO in dest.parents:
        raise Stop("The destination is inside the repo; choose a folder outside it.")
    if dest == src or src in dest.parents:
        raise Stop("The destination is inside the source folder.")
    if dest in src.parents or dest in REPO.parents:
        raise Stop("The destination contains the source folder; choose a folder outside it.")
    setup = {"source": str(src), "destination": str(dest), "mirror": cfg["mirror"], "exclude": cfg["exclude"]}
    setup["fingerprint"] = hashlib.sha256(json.dumps(setup, sort_keys=True).encode()).hexdigest()[:12]
    return setup


def approved(setup: dict) -> bool:
    if not APPROVAL.exists():
        return False
    try:
        rec = json.loads(APPROVAL.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    return rec.get("fingerprint") == setup["fingerprint"]


def describe(setup: dict) -> list[str]:
    return [f"  source:      {setup['source']}",
            f"  destination: {setup['destination']}",
            f"  mirror:      {'ON - files gone locally are deleted at the destination' if setup['mirror'] else 'off'}",
            f"  exclude:     {', '.join(setup['exclude']) or '(none)'}",
            f"  fingerprint: {setup['fingerprint']}"]


STAT_LINES = {  # rsync and openrsync label variants -> our label
    r"Number of (regular )?files transferred": "files sent",
    r"Number of deleted files": "files deleted",
    r"Total transferred file size": "bytes sent",
    r"Total file size": "bytes in source",
}


def rsync(setup: dict, dry: bool) -> None:
    if not shutil.which("rsync"):
        raise Stop("rsync is not installed.")
    if not dry:
        Path(setup["destination"]).mkdir(exist_ok=True)   # only the last folder; the parent exists
    cmd = ["rsync", "-a", "--stats"] + (["--delete"] if setup["mirror"] else []) + (["--dry-run"] if dry else [])
    cmd += [f"--exclude={x}" for x in setup["exclude"]]
    cmd += [setup["source"].rstrip("/") + "/", setup["destination"].rstrip("/") + "/"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    stats = {}
    for line in r.stdout.splitlines():
        for rx, label in STAT_LINES.items():
            m = re.match(rx + r":\s*([\d,.]+\s*\w*)", line.strip())
            if m:
                stats[label] = m.group(m.lastindex).strip()
    if r.returncode != 0:
        raise Stop(f"rsync failed (exit {r.returncode}); {len(r.stderr.splitlines())} error lines, not shown "
                   "because they name files. Run the same command yourself to see them.")
    what = "Dry run" if dry else "Backup done"
    print(f"{what}: " + ("; ".join(f"{k} {v}" for k, v in stats.items()) or "rsync finished (no stats parsed)")
          + (" (mirror on)" if setup["mirror"] else ""))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.allow_abbrev = False   # "--appr" must not pass for --approve (review round 2)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--approve", action="store_true")
    g.add_argument("--revoke", action="store_true")
    a = ap.parse_args()

    if a.revoke:
        APPROVAL.unlink(missing_ok=True)
        print("Backup approval removed.")
        return 0
    try:
        cfg = load_config()
    except tomllib.TOMLDecodeError:
        print(f"Backup stopped: {CONFIG.name} is not valid TOML.")
        return 1
    if cfg is None:
        print(f"Backup disabled: no {CONFIG.name}. Copy data_mock/owner/backup.toml to "
              "data/owner/backup.toml and edit it.")
        return 0
    if not cfg["enabled"]:
        print(f"Backup disabled in {CONFIG.name} (enabled = false).")
        return 0
    try:
        setup = resolve(cfg)
        if a.check:
            print("Backup setup:", *describe(setup), sep="\n")
            print("Approved." if approved(setup) else
                  "NOT approved. The owner approves it with: .venv/bin/python -I src/pipeline/backup.py --approve")
            return 0
        if a.approve:
            APPROVAL.parent.mkdir(exist_ok=True)
            rec = dict(setup, approved_at=dt.datetime.now().isoformat(timespec="seconds"))
            APPROVAL.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
            print("Approved this backup setup:", *describe(setup), sep="\n")
            if setup["mirror"]:
                print("WARNING: mirror is on; files deleted locally will be deleted from the backup too.")
            print("Any change to it (config, or where the wildcard resolves) needs a new approval.")
            return 0
        if not approved(setup):
            raise Stop(f"This backup setup is not approved (fingerprint {setup['fingerprint']}). "
                       "Ask the owner to run --check, then --approve.")
        rsync(setup, dry=a.dry_run)
        return 0
    except Stop as e:
        print(f"Backup stopped: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
