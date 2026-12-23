"""Runs inside the private session: starts a headless display, Chrome and Orca, then presses keys."""
import ctypes
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

OUT, BASE = Path(os.environ["OUT"]), os.environ["BASE_URL"]
RUN = Path(os.environ["XDG_RUNTIME_DIR"])
started = []


def start(name, *cmd, **env):
    log = open(OUT / f"{name}.log", "w")
    p = subprocess.Popen(cmd, stdout=log, stderr=log, env={**os.environ, **env}, start_new_session=True)
    started.append(p)
    return p


def wait(test, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        if got := test():
            return got
        time.sleep(0.25)
    raise SystemExit(f"NOT RUN: {what}")


class Keys:
    """Real key events, sent only to the private display."""
    NAMED = {"Tab": 0xFF09, "Return": 0xFF0D, "Down": 0xFF54, "Shift": 0xFFE1, "Insert": 0xFF63, "Control": 0xFFE3, "space": 0x20}

    def __init__(self, display):
        self.x, self.t = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.d = ctypes.c_void_p(self.x.XOpenDisplay(display.encode()))
        self.x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]

    def focused(self):
        w, r = ctypes.c_ulong(), ctypes.c_int()
        self.x.XGetInputFocus(self.d, ctypes.byref(w), ctypes.byref(r))
        return w.value

    def press(self, combo):
        codes = [self.x.XKeysymToKeycode(self.d, self.NAMED.get(k) or ord(k)) for k in combo.split("+")]
        for down, order in ((1, codes), (0, codes[::-1])):
            for c in order:
                self.t.XTestFakeKeyEvent(self.d, c, down, 0)
                self.x.XFlush(self.d)
                time.sleep(0.03)


def spoken():
    f = OUT / "spoken.jsonl"
    return [json.loads(line)["text"].replace("\xa0", " ") for line in f.read_text("utf-8").splitlines()] if f.exists() else []


def main():
    assert "DISPLAY" not in os.environ and "WAYLAND_DISPLAY" not in os.environ
    start("systemd", "/usr/bin/python3", str(Path(__file__).with_name("fake_systemd.py")))
    time.sleep(1)
    start("shell", "gnome-shell", "--headless", "--virtual-monitor", "1280x900", "--mode=user", "--sm-disable")
    wait(lambda: any(RUN.glob("wayland-*")), 30, "the headless display did not start")
    said = wait(lambda: re.search(r"public X11 display (:\d+)", (OUT / "shell.log").read_text("utf-8", "replace")), 20,
                "no private X display appeared")
    display = said[1]
    auth = wait(lambda: sorted(RUN.glob(".mutter-Xwaylandauth*")), 20, "no display key")[0]
    os.environ["XAUTHORITY"] = str(auth)
    print("private display", display, flush=True)
    env = {"DISPLAY": display, "XAUTHORITY": str(auth)}
    start("chrome", "google-chrome", "--ozone-platform=x11", "--force-renderer-accessibility", "--no-first-run", "--no-default-browser-check",
          "--disable-gpu", "--mute-audio", "--password-store=basic", "--window-size=1280,860", f"--user-data-dir={os.environ['HOME']}/chrome",
          "--remote-debugging-port=0", "--disable-background-networking", "--disable-features=OutdatedBuildDetector", f"--app={BASE}/#/{'examples' if exec_plan is audit else 'challenge'}", **env)
    keys = Keys(display)
    port = wait(lambda: (p := Path(os.environ["HOME"]) / "chrome/DevToolsActivePort").exists() and p.read_text().split()[0], 30, "Chrome did not start")
    time.sleep(3)
    subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
                    "--method", "org.freedesktop.DBus.Properties.Set", "org.gnome.Shell", "OverviewActive", "<false>"],
                   check=False, capture_output=True)
    wait(lambda: keys.focused() > 1, 15, "no window took the keyboard focus")
    orca = start("orca", "orca", "--debug-file", str(OUT / "orca-debug.log"), **env)  # needs a focused window
    time.sleep(6)
    if orca.poll() is not None:
        raise SystemExit("NOT RUN: Orca stopped. See orca.log.")
    pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list"))
    print("page", [p["title"] for p in pages if p["type"] == "page"], flush=True)
    steps = []

    def step(name, combo, times=1, until=None, pause=0.4):
        """Press a key up to `times` times, stopping when the last speech contains `until`."""
        start_at = len(spoken())
        for _ in range(times):
            mark = len(spoken())
            if combo:
                keys.press(combo)
            time.sleep(pause)
            if until and any(until.lower() in s.lower() for s in spoken()[mark:]):
                break
        said = spoken()[start_at:]
        hit = until is None or any(until.lower() in s.lower() for s in said)
        steps.append({"step": name, "keys": combo, "expected": until, "heard_expected": hit, "spoken": said})
        print(("ok   " if hit else "MISS ") + name, "|", " / ".join(said)[-300:], flush=True)

    exec_plan(step)
    (OUT / "steps.json").write_text(json.dumps(steps, indent=1, ensure_ascii=False) + "\n", "utf-8")


def audit(step):
    step("Window title (Orca+T)", "Insert+t", until="ParityProof", pause=1.5)
    step("First Tab reaches the skip link", "Tab", until="Skip to main content", pause=1)
    step("Tab on to the menu", "Tab", until="Audit", pause=1)
    step("Shift+Tab back to the skip link", "Shift+Tab", until="Skip to main content", pause=1)
    step("Tab to the first example", "Tab", 25, until="Open The missing maximum")
    step("Open the example", "Return", until="Does the accessible version", pause=2)
    step("Tab to Check answers", "Tab", 60, until="Check answers")
    step("Run the check; the result is announced", "Return", until="1 ambiguous", pause=4)
    step("Next heading shortcut (H) gives the question and verdict", "h", 2, until="highest value? Ambiguous", pause=1)
    step("Read on to the answer from the source data", "Down", 6, until="Center A.")
    step("Next image shortcut (G) reads the chart", "g", 3, until="chart", pause=1)
    step("Next table shortcut (T)", "t", until="Values side by side", pause=1.5)
    step("Read a table cell", "Down", 12, until="Center A")
    step("Tab to Suggest a repair", "Tab", 25, until="Suggest a repair")
    step("The repair panel is announced", "Return", until="Suggested repair", pause=4)
    step("Read on to the proposed sentence", "Down", 12, until="exceeds")


def challenge(step):
    step("Window title (Orca+T)", "Insert+t", until="ParityProof", pause=1.5)
    step("First Tab reaches the skip link", "Tab", until="Skip to main content", pause=1)
    step("Tab on to the menu", "Tab", until="Audit", pause=1)
    step("Shift+Tab back to the skip link", "Shift+Tab", until="Skip to main content", pause=1)
    step("Tab to Compare interpretations", "Tab", 90, until="Compare interpretations", pause=0.25)
    step("Run it; the result is announced", "Return", until="combination", pause=5)
    step("Next table shortcut (T)", "t", until="table", pause=1.5)
    step("Read on to a finding", "Down", 15, until="under every reading")


def control(step):
    """The first Tab on a bare static page served at BASE_URL, to tell app faults from test-setup faults."""
    step("Window title (Orca+T)", "Insert+t", pause=1.5)
    step("First Tab", "Tab", until="Skip to main content", pause=1)
    step("Second Tab", "Tab", pause=1)


exec_plan = {"audit": audit, "challenge": challenge, "control": control}[os.environ.get("PLAN", "audit")]

try:
    main()
finally:
    for p in reversed(started):
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    time.sleep(1)
    sys.stdout.flush()
