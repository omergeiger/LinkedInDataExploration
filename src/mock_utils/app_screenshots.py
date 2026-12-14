"""Screenshots of the app on the invented mock account, for the README and posts.

Starts the app on data_mock/derived/ (port PORT, 127.0.0.1 only), drives headless
Chrome through its debugging pipe (no network port, standard library only), clicks
each tab and the "Show real names" toggle, and saves the shots listed in SHOTS as
PNG files in docs/images/app/ (or --out).

Mock only, never on real data:
- the output folder is always data_mock/derived/ (LINKEDIN_DERIVED is ignored);
- it refuses to run while data/ holds anything but data/raw/.gitkeep, or can't be
  checked. Move your own data/ out of the repo first.

Neither the app nor Chrome can open what they need inside Claude Code's sandbox, so
this script runs only as a sandbox exception, with your data out of the repo:
1. move data/ out of the repo (not into a cloud-synced folder);
2. add this command to "sandbox.excludedCommands" in .claude/settings.local.json:
   ".venv/bin/python -I src/mock_utils/app_screenshots.py*";
3. run it (./run.sh --mock first, if the mock output is missing);
4. remove the exclusion and move data/ back.

Run: .venv/bin/python -I src/mock_utils/app_screenshots.py [--out DIR] [--only NAME ...] [--debug]
"""
from __future__ import annotations

import argparse
import base64
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "src/app/app.py"
DERIVED = REPO / "data_mock/derived"
OUT = REPO / "docs/images/app"
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
PORT = 8599                 # not 8501, so it never meets an app you have open
WIDTH, HEIGHT = 1600, 3000  # browser window, CSS pixels: tall enough for any section, so a
                            # shot never resizes the page (Streamlit then folds the sidebar)
SCALE = 2                   # device pixel ratio: sharp images
APP_START_TIMEOUT = 60      # seconds for Streamlit to say it is ready
RENDER_TIMEOUT = 60         # seconds for a rerun to finish
TOGGLE_TIMEOUT = 10         # seconds for the names toggle to show its new state
SETTLE = 1.5                # seconds to let charts draw after a rerun
PAD = 16                    # CSS pixels around a section

# (file name, tab, first heading, heading the shot stops before or None for the
# next one, real names on). A first heading of None shoots the whole window,
# sidebar included, from the top down to the stop heading (or the window's height).
SHOTS = [
    ("01_overview_names_off", "Overview", None, "Network and activity per month", False),
    ("02_overview_names_on", "Overview", None, "Network and activity per month", True),
    ("03_network_growth_companies", "Network", "New connections per year",
     "Most common words in titles", False),
    ("07_jobs_who_i_know", "Job search", "Target companies and who I know there",
     "Saved jobs and applications per year", False),
    ("09_privacy_name_removal", "Data & privacy", "How well names were removed", None, False),
]

# Chrome stays quiet: no sync, updates, metrics or other background traffic.
CHROME_FLAGS = [
    "--headless=new", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
    "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--disable-default-apps", "--disable-extensions", "--disable-crash-reporter", "--disable-breakpad",
    "--metrics-recording-only", "--no-pings", "--hide-scrollbars", "--mute-audio",
]


class Refused(Exception):
    pass


def data_is_out() -> None:
    """Refuse unless data/ is gone or holds only data/raw/.gitkeep."""
    data = REPO / "data"
    if not data.exists():
        return
    extra = []

    def fail(err: OSError) -> None:
        raise Refused(f"can't check data/ ({err.strerror}). Move your data/ out of the repo first.")

    for root, dirs, files in os.walk(data, onerror=fail):
        for f in files:
            p = Path(root, f).relative_to(data)
            if p != Path("raw/.gitkeep"):
                extra.append(p)
    if extra:
        raise Refused("data/ still holds your files. Move data/ out of the repo first; "
                      "this script runs on the mock only.")


# --- Chrome over its debugging pipe: JSON messages ending in a NUL byte, fd 3 in, fd 4 out.

class Chrome:
    def __init__(self, profile: Path):
        to_r, to_w = os.pipe()
        from_r, from_w = os.pipe()
        # Keep the child's ends clear of 3 and 4 before moving them there.
        to_r, from_w = (fcntl.fcntl(fd, fcntl.F_DUPFD, 10) for fd in (to_r, from_w))

        def child_fds() -> None:
            os.dup2(to_r, 3)
            os.dup2(from_w, 4)

        self.proc = subprocess.Popen(
            [str(CHROME), *CHROME_FLAGS, f"--user-data-dir={profile}", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            preexec_fn=child_fds, pass_fds=(3, 4))
        os.close(to_r)
        os.close(from_w)
        self.out = os.fdopen(to_w, "wb", buffering=0)
        self.inp = os.fdopen(from_r, "rb", buffering=0)
        self.buf = b""
        self.next_id = 0
        self.session = None

    def _read(self) -> dict:
        while b"\0" not in self.buf:
            chunk = self.inp.read(65536)
            if not chunk:
                raise RuntimeError("Chrome closed its debugging pipe (did it start?)")
            self.buf += chunk
        msg, self.buf = self.buf.split(b"\0", 1)
        return json.loads(msg)

    def call(self, method: str, **params) -> dict:
        self.next_id += 1
        msg = {"id": self.next_id, "method": method, "params": params}
        if self.session and not method.startswith("Target."):
            msg["sessionId"] = self.session
        self.out.write(json.dumps(msg).encode() + b"\0")
        while True:
            reply = self._read()
            if reply.get("id") == self.next_id:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error']}")
                return reply.get("result", {})

    def open(self, url: str) -> None:
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        self.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT,
                  deviceScaleFactor=SCALE, mobile=False)
        self.call("Page.navigate", url=url)

    def js(self, expr: str):
        r = self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"page script failed: {r['exceptionDetails'].get('text')}")
        return r.get("result", {}).get("value")

    def click(self, x: float, y: float) -> None:
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

    def shot(self, clip: dict | None) -> bytes:
        params = {"format": "png", "captureBeyondViewport": False}
        if clip:
            params["clip"] = {**clip, "scale": 1}
        return base64.b64decode(self.call("Page.captureScreenshot", **params)["data"])

    def close(self) -> None:
        try:
            self.call("Browser.close")
        except Exception:
            pass
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


# --- The page: Streamlit's own test ids and roles.

JS_IDLE = """(() => {
  const app = document.querySelector('[data-testid="stApp"]');
  if (!app) return false;
  if (app.getAttribute('data-test-script-state') === 'running') return false;
  const status = document.querySelector('[data-testid="stStatusWidget"]');
  if (status && /running/i.test(status.innerText)) return false;
  if (!document.querySelector('[role="tab"]')) return false;
  return !document.querySelector('[data-testid="stSkeleton"]');
})()"""

JS_STATE = """(() => {
  const app = document.querySelector('[data-testid="stApp"]');
  const status = document.querySelector('[data-testid="stStatusWidget"]');
  return {url: location.href, title: document.title, app: !!app,
          scriptState: app && app.getAttribute('data-test-script-state'),
          status: status && status.innerText, skeleton: !!document.querySelector('[data-testid="stSkeleton"]'),
          tabs: document.querySelectorAll('[role="tab"]').length};
})()"""

# Where to click: the centre of a tab, or the switch at the left of the names toggle.
JS_FIND_TAB = """((name) => {
  const tab = [...document.querySelectorAll('[role="tab"]')]
    .find(b => b.innerText.trim() === name);
  if (!tab) return null;
  const r = tab.getBoundingClientRect();
  return {x: r.left + r.width / 2, y: r.top + r.height / 2};
})(%s)"""

JS_FIND_NAMES = """(() => {
  const side = document.querySelector('[data-testid="stSidebar"]');
  if (!side) return null;
  const box = [...side.querySelectorAll('input[type="checkbox"]')]
    .find(b => (b.closest('label') || b.parentElement).innerText.includes('Show real names'));
  if (!box) return null;
  // Click the visible words of the label: the input itself is hidden off-screen.
  const words = [...(box.closest('label') || side).querySelectorAll('*')]
    .filter(e => e.children.length === 0 && e.innerText && e.innerText.trim() === 'Show real names')
    .map(e => e.getBoundingClientRect()).find(r => r.width > 0 && r.left >= 0);
  if (!words) return null;
  return {x: words.left + words.width / 2, y: words.top + words.height / 2, checked: box.checked};
})()"""

JS_WINDOW_TO = """((last, pad) => {
  const h = [...document.querySelectorAll('[data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3')]
    .find(e => e.offsetParent !== null && e.innerText.trim().startsWith(last));
  if (!h) return null;
  return {x: 0, y: 0, width: window.innerWidth, height: h.getBoundingClientRect().top + window.scrollY - pad};
})(%s, %d)"""

JS_AT = """((x, y) => {
  const e = document.elementFromPoint(x, y);
  return e ? `${e.tagName}.${e.className}`.slice(0, 80) + ' / ' + (e.innerText || '').slice(0, 30) : null;
})(%f, %f)"""

JS_HEADINGS = """(() => [...document.querySelectorAll('h1, h2, h3')]
  .filter(e => e.offsetParent !== null && e.getBoundingClientRect().height > 0)
  .map(e => `${e.tagName} ${Math.round(e.getBoundingClientRect().top + window.scrollY)} ${e.innerText.trim()}`))()"""

JS_CLIP = """((first, last, pad) => {
  const visible = e => e.offsetParent !== null && e.getBoundingClientRect().height > 0;
  const main = document.querySelector('[data-testid="stMain"] [data-testid="stMainBlockContainer"]')
    || document.querySelector('[data-testid="stMain"]');
  const heads = [...main.querySelectorAll('h1, h2, h3')].filter(visible);
  const text = e => e.innerText.trim();
  const i = heads.findIndex(h => text(h).startsWith(first));
  if (i < 0) return null;
  const y = window.scrollY;
  const top = heads[i].getBoundingClientRect().top + y - pad;
  let stop = null;
  if (last) stop = heads.slice(i + 1).find(h => text(h).startsWith(last));
  else stop = heads[i + 1];
  const bottom = stop ? stop.getBoundingClientRect().top + y - pad
                      : main.getBoundingClientRect().bottom + y;
  const box = main.getBoundingClientRect();
  return {x: Math.max(0, box.left), y: top, width: box.width, height: bottom - top};
})(%s, %s, %d)"""


def wait_idle(chrome: Chrome) -> None:
    end = time.time() + RENDER_TIMEOUT
    while time.time() < end:
        if chrome.js(JS_IDLE):
            time.sleep(SETTLE)
            if chrome.js(JS_IDLE):
                return
        time.sleep(0.3)
    state = chrome.js(JS_STATE)
    (OUT / "_timeout.png").parent.mkdir(parents=True, exist_ok=True)
    (OUT / "_timeout.png").write_bytes(chrome.shot(None))
    raise RuntimeError(f"the app didn't finish rendering in time; page state: {state} "
                       f"(window saved as {(OUT / '_timeout.png').relative_to(REPO)})")


def take(chrome: Chrome, name: str, tab: str, first: str | None, last: str | None,
         names_on: bool, out: Path, debug: bool = False) -> str:
    chrome.js("window.scrollTo(0, 0)")
    toggle = chrome.js(JS_FIND_NAMES)
    if not toggle:
        return f"{name}: no 'Show real names' toggle found, skipped"
    if toggle["checked"] != names_on:
        if debug:
            hit = chrome.js(JS_AT % (toggle["x"], toggle["y"]))
            print(f"{name}: toggle at {toggle['x']:.0f},{toggle['y']:.0f}; under the click: {hit}; "
                  f"window {chrome.js('[innerWidth, innerHeight, scrollY]')}")
        chrome.click(toggle["x"], toggle["y"])
        end = time.time() + TOGGLE_TIMEOUT
        while time.time() < end:
            time.sleep(0.3)
            toggle = chrome.js(JS_FIND_NAMES)
            if toggle and toggle["checked"] == names_on:
                break
        wait_idle(chrome)
        if not toggle or toggle["checked"] != names_on:
            return f"{name}: couldn't switch real names {'on' if names_on else 'off'}, skipped"
    spot = chrome.js(JS_FIND_TAB % json.dumps(tab))
    if not spot:
        return f"{name}: no tab '{tab}', skipped"
    chrome.click(spot["x"], spot["y"])
    wait_idle(chrome)
    chrome.js("window.scrollTo(0, 0)")
    if debug:
        print(f"{name}: visible headings (tag, page y, text):")
        for h in chrome.js(JS_HEADINGS):
            print(f"  {h}")
    clip = None
    if first:
        clip = chrome.js(JS_CLIP % (json.dumps(first), json.dumps(last), PAD))
    elif last:
        clip = chrome.js(JS_WINDOW_TO % (json.dumps(last), PAD))
        if not clip:
            return f"{name}: no heading '{last}' in tab '{tab}', skipped"
        if not clip:
            return f"{name}: no heading '{first}' in tab '{tab}', skipped"
    (out / f"{name}.png").write_bytes(chrome.shot(clip))
    return f"{name}: saved"


def start_app() -> subprocess.Popen:
    env = {**os.environ, "LINKEDIN_DERIVED": str(DERIVED)}
    proc = subprocess.Popen(
        [sys.executable, "-I", "-B", "-u", "-m", "streamlit", "run", str(APP),
         "--server.address", "127.0.0.1", "--server.port", str(PORT), "--server.headless", "true",
         "--browser.gatherUsageStats", "false", "--theme.base", "light"],
        cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ready = threading.Event()
    lines: list[str] = []

    def watch() -> None:
        for line in proc.stdout:
            lines.append(line.rstrip())
            if "You can now view your Streamlit app" in line:
                ready.set()

    threading.Thread(target=watch, daemon=True).start()
    if not ready.wait(APP_START_TIMEOUT):
        proc.kill()
        raise RuntimeError("the app didn't start:\n" + "\n".join(lines[-15:]))
    return proc


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT, help="folder for the PNG files")
    ap.add_argument("--only", nargs="*", help="file names (without .png) to take; default all")
    ap.add_argument("--debug", action="store_true", help="print the visible headings for each shot")
    args = ap.parse_args()
    try:
        data_is_out()
    except Refused as e:
        print(f"app_screenshots: refused: {e}", file=sys.stderr)
        return 2
    if not (DERIVED / "pseudo").is_dir():
        print("app_screenshots: no mock output yet. Run ./run.sh --mock first.", file=sys.stderr)
        return 2
    if not CHROME.exists():
        print(f"app_screenshots: Google Chrome not found at {CHROME}.", file=sys.stderr)
        return 2
    shots = [s for s in SHOTS if not args.only or s[0] in args.only]
    args.out.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix="app_screenshots_"))
    app = chrome = None
    try:
        app = start_app()
        chrome = Chrome(profile)
        chrome.open(f"http://127.0.0.1:{PORT}/")
        wait_idle(chrome)
        for s in shots:
            print(take(chrome, *s, out=args.out, debug=args.debug))
    finally:
        if chrome:
            chrome.close()
        if app:
            app.terminate()
            try:
                app.wait(10)
            except subprocess.TimeoutExpired:
                app.kill()
        shutil.rmtree(profile, ignore_errors=True)
    print(f"Done: {len(shots)} shot(s) in {args.out.relative_to(REPO) if args.out.is_relative_to(REPO) else args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
