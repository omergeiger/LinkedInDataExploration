"""PreToolUse guard for Bash: catches what permission patterns can't see.

1. Python run on a file: the file is read. Outside src/, a file that reaches raw data
   or the name table is denied. A src/ file changed since the last commit asks first
   if it reaches them (and any changed src/pipeline/ file asks). A path written as
   src/pipeline/... that resolves elsewhere (`..`, a symlink) is denied: the sandbox
   exclusion for pipeline scripts matches the command text only.
2. Commands that would write a protected file (settings, this hook, the backup approval
   record, backup.py) are denied: the actual targets of redirects and of writing commands
   are checked, not every word of the command. Copy commands write only their destination.
3. Approving or revoking a backup setup is the owner's alone.

Standard library only. Fails closed: if the guard itself errors, the user is asked.
See CLAUDE.md, "Privacy rules".
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2]).resolve()

# code that reaches raw data, the name registry or the private folder
TOKENS = ["import pseudonymize", "from pseudonymize", "build_registry", "C.RAW", "common.RAW",
          "C.read(", "C.PRIVATE", "common.PRIVATE", "code_table"]
PROTECTED = [".claude/settings.json", ".claude/settings.local.json", ".claude/hooks",
             "backup_approval", "src/pipeline/backup.py"]
# commands that write, change or remove every operand
WRITE_CMDS = {"rm", "mv", "tee", "truncate", "chmod", "chown", "ln", "touch", "unlink"}
# commands that write only their destination: the last operand, or the -t / --target-directory one
COPY_CMDS = {"cp", "install", "rsync"}
GIT_WRITES = {"checkout", "restore", "reset", "rm", "mv", "stash", "apply", "clean"}
INLINE_WRITE = re.compile(r"open\(|write_text|write_bytes|unlink|rename|replace\(|shutil|os\.remove")
PY_FILE = re.compile(r"\bpython[\d.]*\b(?:\s+-[A-Za-z]+)*\s+(\"[^\"]+\.py\"|'[^']+\.py'|[^\s;|&]+\.py)\b")
SEGMENT = re.compile(r"&&|\|\||;|(?<!>)\||\n")   # `>|` is a redirect, not a pipe


def is_op(w: str) -> bool:
    return bool(w) and set(w) <= set("<>|&")


def is_redirect(w: str) -> bool:
    """>, >>, >|, &>, &>>, >&, <> : every operator that opens a file for writing."""
    return is_op(w) and ">" in w


def decide(decision: str, reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": decision,
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def protected(word: str) -> bool:
    return any(p in word for p in PROTECTED)


def changed_since_commit(path: Path) -> bool:
    """True if git shows a change, or if git can't tell (fail safe)."""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", str(path)],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return True
    return r.returncode != 0 or bool(r.stdout.strip())


def split_words(segment: str) -> list[str] | None:
    """Shell words with redirect operators split off, also when written without spaces
    (`echo x>file`). None when the quoting can't be parsed."""
    try:
        lex = shlex.shlex(segment, posix=True, punctuation_chars="<>|&")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return None


def copy_destination(args: list[str], words: list[str]) -> list[str]:
    for i, w in enumerate(words):
        if w in ("-t", "--target-directory") and i + 1 < len(words):
            return [words[i + 1]]
        if w.startswith("--target-directory="):
            return [w.split("=", 1)[1]]
    return args[-1:]


def into_dir(sources: list[str], dests: list[str]) -> list[str]:
    """Where sources land if a destination is a directory (`cp x/settings.json .claude/`)."""
    return [os.path.join(d, os.path.basename(s.rstrip("/"))) for d in dests for s in sources]


def write_targets(segment: str) -> list[str]:
    """Paths a shell segment writes: redirect targets and operands of writing commands."""
    words = split_words(segment)
    if words is None:            # unbalanced quotes: judge by the raw text
        return [segment] if ">" in segment else []
    out = []
    for i, w in enumerate(words):
        if is_redirect(w) and i + 1 < len(words):
            out.append(words[i + 1])
    # the command itself: the words before the first operator
    cmd_words = []
    for w in words:
        if is_op(w):
            break
        cmd_words.append(w)
    if not cmd_words:
        return out
    cmd = os.path.basename(cmd_words[0])
    args = [w for w in cmd_words[1:] if not w.startswith("-")]
    if cmd in WRITE_CMDS:
        out += args
        if cmd in ("mv", "ln") and len(args) > 1:   # into a directory: dir/<source name>
            out += into_dir(args[:-1], args[-1:])
    elif cmd in COPY_CMDS:
        dests = copy_destination(args, cmd_words)
        out += dests + into_dir([a for a in args if a not in dests], dests)
    elif cmd == "sed" and any(w.startswith("-i") for w in cmd_words[1:]):
        out += args
    elif cmd == "perl" and any(re.match(r"-\w*i", w) for w in cmd_words[1:]):
        out += args
    elif cmd == "dd":
        out += [w[3:] for w in cmd_words if w.startswith("of=")]
    elif cmd == "git" and len(cmd_words) > 1 and cmd_words[1] in GIT_WRITES:
        out += args[1:]
    return out


def check(cmd: str, cwd: Path) -> None:
    # 3. backup approval is the owner's
    # any --a... or --r... flag: argparse used to accept abbreviations like --appr (review round 2)
    if "backup.py" in cmd and re.search(r"(?<![\w-])--[ar]", cmd):
        decide("deny", "Only the owner approves or revokes a backup setup (run it yourself with !).")
    # 2. writes to protected files
    for seg in SEGMENT.split(cmd):
        if any(protected(t) for t in write_targets(seg)):
            decide("deny", "This command would change a protected file (settings, guard hook, "
                           "backup approval or backup.py). The owner changes those.")
    if protected(cmd) and re.search(r"\b(python[\d.]*|perl|ruby|node)\b", cmd) and INLINE_WRITE.search(cmd):
        decide("deny", "Inline code next to a protected path may write it. The owner changes those files.")
    # 1. python run on a file
    pipeline = ROOT / "src" / "pipeline"
    for m in PY_FILE.finditer(cmd):
        written = m.group(1).strip("\"'")
        f = Path(os.path.expanduser(written))
        f = (cwd / f if not f.is_absolute() else f).resolve()
        if "src/pipeline/" in written and pipeline not in f.parents:
            decide("deny", f"{written} is written as a pipeline script but resolves outside src/pipeline/ "
                           "(.. or a symlink). Run pipeline scripts by their plain path.")
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        hits = [t for t in TOKENS if t in text]
        src = ROOT / "src"
        if src in f.parents:
            if changed_since_commit(f) and (hits or pipeline in f.parents):
                decide("ask", f"{f.relative_to(ROOT)} changed since the last commit and reads raw data "
                              f"or names ({', '.join(hits) or 'pipeline script'}). Review the change before it runs.")
        elif hits:
            decide("deny", f"{f.name} reaches raw data or names ({', '.join(hits)}). Throwaway code must "
                           "read the pseudonymized copies only; put anything else in src/ for review.")


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            return
        cmd = data.get("tool_input", {}).get("command", "") or ""
        cwd = Path(data.get("cwd") or os.getcwd())
        check(cmd, cwd)
    except SystemExit:
        raise
    except Exception as e:  # fail closed: the user decides
        decide("ask", f"The guard hook could not check this command ({type(e).__name__}); approve only if it is safe.")


if __name__ == "__main__":
    main()
