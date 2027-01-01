"""Drive the TESRACT window like a user: click every screen, dialog and control by its label, and record each step.

usage: python -m tools.validate.gui_walk [--exe PATH] [--out DIR] [--list] [--only NAME ...] [--runs] [--unanswered]

Runs on a hidden desktop of its own (the user never sees a window), where it starts `python gui.py` (or the
built TESRACT.exe), finds labels through UI Automation and clicks them with window messages, captures the
window after every step to `<out>/<nn>_<step>.png`, and fails a step whose expected labels do not appear,
that shows an error, or after which the app has exited. The report is printed here when the walk ends, and
the app is closed. `--list` prints every label of every screen instead. `--runs` also starts real
conversions from the window (they write output). `--unanswered` starts with no game's questions answered, as a new
user. The settings file is restored afterwards, and the conversion records are a copy (not with `--exe` or `--runs`).
See: docs/commentary/core_gui.md#ui-walk
"""

import argparse
import ctypes
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from _ctypes import COMError
from ctypes import wintypes
from pathlib import Path

from PIL import Image
from pywinauto import Desktop

from core.gui import install, install_mods as mods
from core.gui.install import is_settings
from core.gui.destinations import SKYRIM, installs_into
from core.gui.play_in import PLAY_KEY
from core.gui.session import UPDATE_CHECK_CONFIG_KEY
from core.gui.morrowind import MODE_ASKED_KEY
from core.redguard_options import MODELS_KEY
from core.user_files import DOCUMENTS_ENV
from asset_convert.remaster.install import ITEMS_KEY
from version import STATE_FILE
from output_layout import DATA_ROOT, configured_output
from tools.live import hidden_launch

REPO = Path(__file__).resolve().parents[2]
TITLE = "T.E.SR.A.C.T"
#: A label only the finished main window has (the splash has none).
MAIN_LABEL = "Install & play"
#: The hidden desktop the walk and the app run on.
DESKTOP = "tesract_gui_walk"
#: Held by the walk running now; another waits for it (pid inside, so a dead holder is noticed).
WALK_LOCK = REPO / "temp" / "gui_walk.lock"
#: GetExitCodeProcess for a process still running.
STILL_ACTIVE = 259
#: Seconds the whole walk may take before it is stopped.
WALK_LIMIT = 900
#: Labels that mean something went wrong, wherever they appear.
ERROR_LABELS = ("Something went wrong", "Traceback", "WinError", "invalid handle")
#: Seconds a step waits for its expected labels.
STEP_WAIT = 8.0
#: Seconds a page may take that lists every source archive again after one changed.
PAGE_LIMIT = 180.0
#: Pixels from a dropdown's caption down to the dropdown itself.
DROPDOWN_BELOW = 30
#: Control ids of a common open-file dialog's file-name box (cmb13) and its Open button (IDOK).
PICKER_NAME_ID, PICKER_OK_ID = 0x47C, 1
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEWHEEL = 0x200, 0x201, 0x202, 0x20A
WM_CLOSE, WM_DROPFILES = 0x10, 0x233
WM_KEYDOWN, WM_KEYUP, VK_ESCAPE = 0x100, 0x101, 0x1B
USER, GDI, K32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32


# ---------------------------------------------------------------------------
#  The window
# ---------------------------------------------------------------------------

def capture_window(hwnd: int, path: Path) -> None:
    """Save a window's client area (PrintWindow: nothing needs to be in front); the desktop's window works too."""
    rect = wintypes.RECT()
    USER.GetClientRect(hwnd, ctypes.byref(rect))
    w, h = rect.right, rect.bottom
    hdc = USER.GetDC(hwnd)
    mem = GDI.CreateCompatibleDC(hdc)
    bmp = GDI.CreateCompatibleBitmap(hdc, w, h)
    GDI.SelectObject(mem, bmp)
    USER.PrintWindow(hwnd, mem, 3)
    buf = ctypes.create_string_buffer(w * h * 4)
    hdr = (ctypes.c_uint32 * 10)(40, w, -h, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    GDI.GetDIBits(mem, bmp, 0, h, buf, hdr, 0)
    Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB").save(path)
    GDI.DeleteObject(bmp)
    GDI.DeleteDC(mem)
    USER.ReleaseDC(hwnd, hdc)


class Window:
    """The running app: its process, its window and what UI Automation sees in it."""

    def __init__(self, cmd: list, errors: Path):
        """Start `cmd` (as itself: no windowless relaunch, its error output to `errors`) and wait for its window."""
        self.errors, self.errors_read = errors, 0
        with open(errors, "wb") as sink:
            self.proc = subprocess.Popen(cmd, cwd=str(REPO), env={**os.environ, "_TES_GUI_RELAUNCHED": "1"},
                                         stdout=sink, stderr=subprocess.STDOUT)
        self.started = time.perf_counter()
        self.win = None
        for _ in range(300):
            wins = [w for w in Desktop(backend="uia").windows() if w.window_text().startswith(TITLE)]
            if wins and any(el.window_text() == MAIN_LABEL for el in wins[0].descendants()):
                self.win = wins[0]
                break
            if self.proc.poll():
                raise RuntimeError(f"the app exited with code {self.proc.returncode} before its window opened")
            time.sleep(0.1)
        if self.win is None:
            self.proc.kill()
            raise RuntimeError("no TESRACT window within 30 s")
        self.shown_after = time.perf_counter() - self.started
        self.hwnd = self.win.handle

    def labels(self) -> list:
        """[(text, (x, y) client center)] for every visible label (one that vanishes while being read is skipped;
        the tree is read again when one vanishes while it is listed, as a running log's rows do)."""
        for _try in range(5):
            try:
                found = self.win.descendants()
                break
            except (COMError, KeyError):
                time.sleep(0.1)
        else:
            return []
        out = []
        for el in found:
            try:
                text, r = el.window_text(), el.rectangle()
            except COMError:
                continue
            if not text or r.width() <= 0 or r.height() <= 0:
                continue
            pt = wintypes.POINT((r.left + r.right) // 2, (r.top + r.bottom) // 2)
            USER.ScreenToClient(self.hwnd, ctypes.byref(pt))
            if pt.y >= 0:
                out.append((text, (pt.x, pt.y)))
        return out

    def box(self, name: str, nth: int = 0):
        """(ticked, (x, y) client center) of the `nth` tick box named `name`, or None."""
        found = []
        for el in self.win.descendants(control_type="CheckBox"):
            try:
                if el.window_text() != name:
                    continue
                ticked = any(c.window_text() == "✓" for c in el.descendants())
                r = el.rectangle()
            except COMError:
                continue
            pt = wintypes.POINT((r.left + r.right) // 2, (r.top + r.bottom) // 2)
            USER.ScreenToClient(self.hwnd, ctypes.byref(pt))
            found.append((ticked, (pt.x, pt.y)))
        return found[nth] if len(found) > nth else None

    def find(self, label: str, nth: int = 0, exact: bool = True):
        """The client center of the `nth` label equal to (or, not `exact`, containing) `label`, or None."""
        hits = [pos for text, pos in self.labels() if (text == label if exact else label in text)]
        return hits[nth] if -len(hits) <= nth < len(hits) else None

    def post(self, msg: int, wparam: int, x: int, y: int) -> None:
        """Post one mouse message at client (x, y)."""
        USER.PostMessageW(self.hwnd, msg, wparam, (y << 16) | (x & 0xFFFF))

    def drop(self, path) -> None:
        """Drop one file or folder on the window, as Explorer does (an HDROP in shared global memory)."""
        data = struct.pack("<IiiII", 20, 0, 0, 0, 1) + (str(path) + "\0\0").encode("utf-16-le")
        K32.GlobalAlloc.restype = K32.GlobalLock.restype = ctypes.c_void_p
        K32.GlobalLock.argtypes = K32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        handle = K32.GlobalAlloc(0x2042, len(data))
        ctypes.memmove(K32.GlobalLock(handle), data, len(data))
        K32.GlobalUnlock(handle)
        USER.PostMessageW(wintypes.HWND(self.hwnd), WM_DROPFILES, wintypes.WPARAM(handle), 0)

    def click_at(self, x: int, y: int) -> None:
        """A left click at client (x, y), releasing first a button a `point` step left held."""
        self.post(WM_LBUTTONUP, 0, x, y)
        self.post(WM_MOUSEMOVE, 0, x, y)
        time.sleep(0.03)
        self.post(WM_LBUTTONDOWN, 1, x, y)
        time.sleep(0.03)
        self.post(WM_LBUTTONUP, 0, x, y)

    def click(self, label: str, nth: int = 0, exact: bool = True) -> bool:
        """Click a label; False when it is not on screen."""
        pos = self.into_view(label, nth, exact)
        if pos is None:
            return False
        self.click_at(*pos)
        return True

    def into_view(self, label: str, nth: int = 0, exact: bool = True):
        """The label's client center, wheeling the page down while it is below the window's edge (a label there
        is not listed at all), then back up to its top for one above."""
        rect = wintypes.RECT()
        USER.GetClientRect(self.hwnd, ctypes.byref(rect))
        pos, turned = self.find(label, nth, exact), 0
        while (pos is None or pos[1] >= rect.bottom - 60) and turned < 4:
            self.wheel(rect.right * 2 // 3, rect.bottom // 2, -3)
            turned += 1
            time.sleep(0.3)
            pos = self.find(label, nth, exact)
        if pos is None and turned:
            self.wheel(rect.right * 2 // 3, rect.bottom // 2, 3 * turned + 12)
            time.sleep(0.3)
            pos = self.find(label, nth, exact)
        return pos

    def wheel(self, x: int, y: int, notches: int) -> None:
        """Turn the wheel at client (x, y): positive scrolls up."""
        pt = wintypes.POINT(x, y)
        USER.ClientToScreen(self.hwnd, ctypes.byref(pt))
        for _ in range(abs(notches)):
            self.post(WM_MOUSEMOVE, 0, x, y)
            delta = (120 if notches > 0 else -120) & 0xFFFF
            USER.PostMessageW(self.hwnd, WM_MOUSEWHEEL, delta << 16, (pt.y << 16) | (pt.x & 0xFFFF))
            time.sleep(0.03)

    def capture(self, path: Path) -> None:
        """Save the window's client area."""
        capture_window(self.hwnd, path)

    def new_errors(self) -> list:
        """The last line of each traceback the app has printed since the last call."""
        text = self.errors.read_bytes()[self.errors_read:].decode("utf-8", "replace")
        self.errors_read += len(text.encode("utf-8"))
        lines = text.splitlines()
        return [lines[i + 1 + next((k for k, line in enumerate(lines[i + 1:]) if not line.startswith(" ")), 0)]
                for i, line in enumerate(lines) if line.startswith("Traceback")]

    def alive(self) -> bool:
        """Whether the window still exists."""
        return bool(USER.IsWindow(self.hwnd))

    def ask_to_close(self) -> None:
        """Press the window's close button."""
        USER.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    def close(self) -> None:
        """Close the window (stopping a run it asks about), then make sure the app's process is gone."""
        pid = wintypes.DWORD()
        USER.GetWindowThreadProcessId(self.hwnd, ctypes.byref(pid))
        if self.alive():
            self.ask_to_close()
        for turn in range(100):
            if not self.alive():
                break
            if turn == 5:
                self.click("Stop and close")
            time.sleep(0.1)
        for left in {pid.value, self.proc.pid} - {0}:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(left)], capture_output=True)


# ---------------------------------------------------------------------------
#  Listing
# ---------------------------------------------------------------------------

#: The rail's five steps, by their labels.
SCREENS = ("Settings", "Choose", "Convert", "Shared mods", "Install & play")


def print_labels(win: Window, heading: str, before=frozenset()) -> None:
    """Print every label on screen now that was not in `before`."""
    print(f"== {heading}")
    for text, (x, y) in win.labels():
        if (text, (x, y)) not in before:
            print(f"   {x:5} {y:5}  {text}")


def click_entry(win: Window, entry: str) -> bool:
    """Click `Label[#n]`; `Label>PATH` then answers the file picker it opens with PATH."""
    label, _, path = entry.partition(">")
    name, _, nth = label.partition("#")
    return win.click(name, int(nth or 0)) and (not path or fill_picker(win, path))


def list_labels(win: Window, clicks: list, out: Path) -> None:
    """Print every label of every screen, or of the screen reached by clicking `clicks` in order (pictured)."""
    if clicks:
        before = frozenset()
        for label in clicks:
            before = frozenset(win.labels())
            print(f"click {label!r}: {'ok' if click_entry(win, label) else 'NOT FOUND'}")
            time.sleep(1.0)
        print_labels(win, " > ".join(clicks) + " (new labels)", before)
        win.capture(out / "clicked.png")
        return
    for screen in SCREENS:
        win.click(screen)
        time.sleep(1.0)
        print_labels(win, screen)


# ---------------------------------------------------------------------------
#  Walking
# ---------------------------------------------------------------------------

def wait_for(win: Window, expect: tuple, limit: float = STEP_WAIT) -> list:
    """Wait until every expected label shows and every `!label` is gone (or `limit` passes); returns the misses."""
    deadline = time.monotonic() + limit
    while True:
        texts = [text for text, _pos in win.labels()]
        missing = [e for e in expect if (any(e[1:] in t for t in texts) if e.startswith("!")
                                         else not any(e in t for t in texts))]
        if not missing or time.monotonic() > deadline:
            return missing
        time.sleep(0.2)


def errors_shown(win: Window) -> list:
    """Error labels on screen."""
    return [text for text, _pos in win.labels() if any(e.lower() in text.lower() for e in ERROR_LABELS)]


def run_step(win: Window, out: Path, index: int, step: tuple) -> bool:
    """Do one (name, action, expected labels) step, capture the window, and print its verdict and time."""
    name, action, expect = step
    problems = []
    started = time.perf_counter()
    if action(win) is False:
        problems.append("its action failed (a control missing, or a check false)")
    missing = wait_for(win, expect) if win.alive() else list(expect)
    took = time.perf_counter() - started
    if missing:
        problems.append(f"missing {missing}")
    if not win.alive():
        problems.append("the app exited")
    else:
        problems += [f"error shown: {e!r}" for e in errors_shown(win)]
        problems += [f"app error: {e}" for e in win.new_errors()]
        win.capture(out / f"{index:02}_{name.replace(' ', '_')}.png")
    print(f"{'FAIL' if problems else 'ok  '} {index:02} {name} ({took:.1f}s)"
          + (f"  -- {'; '.join(problems)}" if problems else ""), flush=True)
    return not problems


def walk(win: Window, out: Path, only: list, runs: bool) -> int:
    """Every step in order (or those matching `only`); 0 when all passed."""
    for old in out.glob("*.png"):
        old.unlink()
    steps = STEPS + (RUN_STEPS if runs else [])
    chosen = [s for s in steps if not only or any(o.lower() in s[0].lower() for o in only)]
    failed = [s[0] for i, s in enumerate(chosen, 1) if win.alive() and not run_step(win, out, i, s)]
    print(f"{len(chosen) - len(failed)}/{len(chosen)} steps passed; pictures in {out}")
    return 1 if failed or not win.alive() else 0


# ---------------------------------------------------------------------------
#  Actions
# ---------------------------------------------------------------------------

def tap(label: str, nth: int = 0, exact: bool = True):
    """An action clicking one label."""
    return lambda win: win.click(label, nth, exact)


def taps(*labels):
    """An action clicking labels in turn (`Label#n` picks the nth match)."""
    def _do(win):
        """Click each, pausing between; False if one is missing."""
        for label in labels:
            name, _, nth = label.partition("#")
            if not win.click(name, int(nth or 0)):
                return False
            time.sleep(0.6)
        return True
    return _do


def tap_read(label: str, shown: str):
    """An action opening a page that reads the sources first (PAGE_LIMIT), until `shown` is on it."""
    def _do(win):
        """Click it and wait; False when the page never showed."""
        return win.click(label) and not wait_for(win, (shown,), PAGE_LIMIT)
    return _do


def app_windows(win: Window) -> list:
    """Every top-level window of the app's process."""
    pid = wintypes.DWORD()
    USER.GetWindowThreadProcessId(win.hwnd, ctypes.byref(pid))
    return Desktop(backend="win32").windows(process=pid.value)


def owned_window(win: Window, title: str):
    """A top-level window titled `title` that belongs to the app's process, or 0."""
    return next((w.handle for w in app_windows(win) if w.window_text() == title), 0)


def fill_picker(win: Window, path: str) -> bool:
    """Type `path` into the app's open file picker (a common dialog) and accept it; False when none opens."""
    for _ in range(50):
        dialogs = [w.handle for w in app_windows(win) if w.class_name() == "#32770"]
        if dialogs:
            dialog = Desktop(backend="win32").window(handle=dialogs[0])
            dialog.child_window(control_id=PICKER_NAME_ID, class_name="Edit").set_edit_text(path)
            dialog.child_window(control_id=PICKER_OK_ID, class_name="Button").click()
            return True
        time.sleep(0.1)
    return False


def dropdown(label: str, option: str, nth: int = -1):
    """An action opening the dropdown under the `nth` label `label` (the last: a dialog's, over the screen's own)
    and clicking `option` in its list."""
    def _do(win):
        """False when the label or the option is missing."""
        pos = win.find(label, nth)
        if pos is None:
            return False
        before = set(win.labels())
        win.click_at(pos[0], pos[1] + DROPDOWN_BELOW)
        time.sleep(0.8)
        shown = [p for text, p in win.labels() if text == option and (text, p) not in before]
        if not shown:
            return False
        win.click_at(*shown[0])
        return True
    return _do


def point(label: str, dx: int, dy: int, nth: int = -1):
    """An action holding the pointer at (`dx`, `dy`) from the `nth` label `label` until the next step's click: the
    button stays down, so the window keeps the mouse while the real cursor is elsewhere.

    See: docs/commentary/core_gui.md#menu-preview
    """
    def _do(win):
        """False when the label is missing."""
        pos = win.find(label, nth)
        if pos is None:
            return False
        x, y = pos[0] + dx, pos[1] + dy
        win.post(WM_LBUTTONUP, 0, x, y)
        win.post(WM_LBUTTONDOWN, 1, x, y)
        win.post(WM_MOUSEMOVE, 1, x, y)
        time.sleep(0.5)
        return True
    return _do


def press(label: str, dx: int, dy: int):
    """An action clicking at (`dx`, `dy`) from the last label `label`."""
    def _do(win):
        """False when the label is missing."""
        pos = win.find(label, -1)
        if pos is None:
            return False
        win.click_at(pos[0] + dx, pos[1] + dy)
        time.sleep(0.5)
        return True
    return _do


def picker(label: str, title: str):
    """An action clicking `label`, waiting for the file or folder picker `title`, then cancelling it."""
    def _do(win):
        """True when the picker opened and closed."""
        if not win.click(label):
            return False
        for _ in range(50):
            hwnd = owned_window(win, title)
            if hwnd:
                USER.PostMessageW(hwnd, 0x0010, 0, 0)
                time.sleep(0.8)
                return True
            time.sleep(0.1)
        return False
    return _do


def search(text: str):
    """An action setting the plugin search to `text` (through UI Automation, as typing would)."""
    def _do(win):
        """Set the search field's text."""
        edits = win.win.descendants(control_type="Edit")
        if not edits:
            return False
        edits[0].iface_value.SetValue(text)
        return True
    return _do


def toggle(name: str, nth: int = 0, by_text: bool = False):
    """An action clicking the tick box `name` (or, `by_text`, the label on its row); True once it flipped."""
    def _do(win):
        """Click, then wait for the box to show the other state."""
        before = win.box(name, nth)
        if before is None:
            return False
        ticked, (x, y) = before
        rows = [pos for text, pos in win.labels() if text == name and abs(pos[1] - y) < 12]
        win.click_at(*(rows[0] if by_text and rows else (x, y)))
        deadline = time.monotonic() + STEP_WAIT
        while time.monotonic() < deadline:
            now = win.box(name, nth)
            if now is not None and now[0] != ticked:
                return True
            time.sleep(0.2)
        return False
    return _do


def ticked_count(win: Window):
    """The number on the "Ticked" filter chip, or None."""
    chip = next((text for text, _pos in win.labels() if text.startswith("Ticked ·")), None)
    return int(chip.rsplit(" ", 1)[1]) if chip else None


def toggle_counted(plugin: str):
    """An action ticking or unticking `plugin` by its name; True once the Ticked count moved by one with it."""
    def _do(win):
        """Toggle, then wait for the chip to follow."""
        before, box = ticked_count(win), win.box(plugin)
        if before is None or box is None or not toggle(plugin, by_text=True)(win):
            return False
        want = before - 1 if box[0] else before + 1
        deadline = time.monotonic() + STEP_WAIT
        while ticked_count(win) != want and time.monotonic() < deadline:
            time.sleep(0.2)
        return ticked_count(win) == want
    return _do


#: Stand-ins for the mod managers, beside the output so hardlinks work: never a real manager or its settings.
FAKES = REPO / "temp" / "gui_walk_fakes"
#: The user's settings, and where they wait while a walk runs on its own.
CONFIG = DATA_ROOT / "conversion_config.json"
SAVED = CONFIG.with_name("conversion_config.walk_saved.json")
#: The app from source, reading and writing the copy of the conversion records named by its first argument.
APP = ("import runpy, sys, version; from pathlib import Path; version.STATE_FILE = Path(sys.argv.pop(1)); "
       "sys.argv[0] = 'gui.py'; runpy.run_path('gui.py', run_name='__main__')")
#: The settings holding a game's first-time answers.
ANSWERS = (ITEMS_KEY, MODE_ASKED_KEY, MODELS_KEY)
#: The folder standing in for Vortex's staging.
INSTALL_TARGET = FAKES / "vortex_staging"
#: A portable MO2 instance of our own (its ModOrganizer.exe is an empty file that is never started).
FAKE_MO2 = FAKES / "mo2"
#: Install rows on screen before the list scrolls (its box is 380 px of 54 px rows).
VISIBLE_ROWS = 6
#: The app's %APPDATA% during the walk, so Vortex's real state is never read and never claims our staging.
FAKE_APPDATA = FAKES / "appdata"
#: The app's Documents during the walk, so the report window never reads the user's game logs.
FAKE_DOCUMENTS = FAKES / "documents"


def make_fakes() -> dict:
    """Create the stand-in folders; returns the settings pointing the app at them."""
    shutil.rmtree(FAKES, ignore_errors=True)
    for folder in (INSTALL_TARGET, FAKE_MO2 / "profiles" / "Default", FAKE_APPDATA, FAKE_DOCUMENTS):
        folder.mkdir(parents=True, exist_ok=True)
    (FAKE_MO2 / "ModOrganizer.exe").write_bytes(b"")
    (FAKE_MO2 / "ModOrganizer.ini").write_text(
        "[General]\ngameName=Skyrim Special Edition\nselected_profile=@ByteArray(Default)\n", encoding="utf-8")
    (FAKE_MO2 / "profiles" / "Default" / "modlist.txt").write_text("+SkyUI\n", encoding="utf-8")
    return {"vortex.staging": str(INSTALL_TARGET), "mo2Path": str(FAKE_MO2), "installGame": SKYRIM.key,
            PLAY_KEY: {}}


def walk_output() -> Path:
    """The output folder the app under walk uses."""
    saved = json.loads((DATA_ROOT / "conversion_config.json").read_text(encoding="utf-8")).get("outputDir", "")
    return configured_output(saved)


def walk_mods() -> list:
    """Two mods of the rows shown unscrolled to install: a load-order one if shown, then the fewest files."""
    shown = [m for m in mods.list_mods(walk_output()) if installs_into(m.name, SKYRIM)][:VISIBLE_ROWS]
    return sorted(shown, key=lambda m: (m.name not in mods.ROLES, len(mods.files(m))))[:2]


def beside(win, label: str, anchor: str):
    """The client center of `label` on the same line as `anchor`, or None."""
    at = win.find(anchor)
    hits = [pos for text, pos in win.labels() if text == label and at and abs(pos[1] - at[1]) < 12]
    return hits[0] if hits else None


def pick_game(label: str):
    """An action choosing the game to install into; nothing to do when the switch is not shown (no Enderal here)."""
    def _pick(win):
        """Click the game on the switch's own row: the sidebar may name it too."""
        row = win.find("Install into")
        hits = [pos for text, pos in win.labels() if row and text.startswith(label) and abs(pos[1] - row[1]) < 12]
        if hits:
            win.click_at(*hits[0])
        return bool(hits) or not row
    return _pick


def switch_stays_put(win) -> bool:
    """Pick each way of installing in turn: the switch's segments and the buttons under it never move."""
    ways = ("Mod Organizer 2", "Vortex", "Manual install")
    seen = []
    for way in ways + ways[:1]:
        pos = beside(win, way, "Install with")
        if pos is None:
            return False
        win.click_at(*pos)
        time.sleep(1.0)
        places = {w: beside(win, w, "Install with") for w in ("Install with", *ways)}
        places.update({b: win.find(b) for b in ("Select all", "Select none")})
        print(f"     {way}: {places}")
        seen.append(places)
    return all(s == seen[0] and None not in s.values() for s in seen)


def installed_here(folder: Path) -> list:
    """The walk's mods installed in `folder` (our marker in their folder)."""
    return [m.name for m in walk_mods() if install.marker_path(folder, m.name).is_file()]


def one_uninstalled(folder: Path):
    """An action checking one walk mod was uninstalled from `folder` and the other is still there."""
    def _do(win):
        """Exactly one walk mod left (none when only one mod was walked), and every output file still there."""
        left = installed_here(folder)
        print(f"     still installed in {folder.name}: {left}")
        return len(left) == len(walk_mods()) - 1 and all(e[1].is_file() for m in walk_mods() for e in mods.files(m))
    return _do


def mo2_lists_only_the_rest(win) -> bool:
    """The fake MO2 profile lists the walk mods still installed, not the uninstalled one, and keeps the user's."""
    lines = (FAKE_MO2 / "profiles" / "Default" / "modlist.txt").read_text(encoding="utf-8").splitlines()
    left = installed_here(FAKE_MO2 / "mods")
    gone = [m.name for m in walk_mods() if m.name not in left]
    print(f"     modlist.txt: {lines}")
    return "+SkyUI" in lines and all(f"+{n}" in lines for n in left) and not any(f"+{n}" in lines for n in gone)


def wait_finished(win) -> bool:
    """Wait (RUN_LIMIT) for the Convert screen to say a run finished."""
    deadline = time.monotonic() + RUN_LIMIT
    while time.monotonic() < deadline and win.alive():
        if win.find("Finished in", exact=False):
            return True
        time.sleep(2)
    return False


def wait_task(win) -> bool:
    """Wait (RUN_LIMIT) for a job that runs beside the pages to say done, still on Install & play."""
    deadline = time.monotonic() + RUN_LIMIT
    while time.monotonic() < deadline and win.alive():
        if win.find(": done", exact=False):
            return bool(win.find("Install with")) and not win.find("Next: shared mods")
        time.sleep(0.2)
    return False


def confirm_then_finish(yes: str, beside: str):
    """An action pressing the dialog button `yes` (the one level with `beside`), then waiting for the job to finish."""
    def _do(win):
        """True once the job is done and the window is still on Install & play."""
        anchor = win.find(beside)
        hits = [pos for text, pos in win.labels() if text == yes and anchor and abs(pos[1] - anchor[1]) < 12]
        if not hits:
            return False
        win.click_at(*hits[0])
        return wait_task(win)
    return _do


def run_to_the_end(go_label: str = "", nth: int = 0):
    """An action pressing the `nth` go button (none when `go_label` is empty: the run already started), then
    waiting for the run to finish (RUN_LIMIT)."""
    def _do(win):
        """True once the Convert screen says the run finished."""
        if go_label and not win.click(go_label, nth):
            return False
        return wait_finished(win)
    return _do


def run_started(go_label: str):
    """An action pressing the go button and waiting until a lane runs a sub-step, then a moment more, so the
    picture shows the running bar, its sub-step and the queued lanes."""
    def _do(win):
        """True once a lane says 'Running · <sub-step>'."""
        if not win.click(go_label):
            return False
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and win.alive():
            if win.find("Running · ", exact=False) and win.find("Queued", exact=False):
                time.sleep(1.5)
                return True
            time.sleep(0.25)
        return False
    return _do


def install_ticked_mods(win) -> bool:
    """Tick only the walk's mods (after Select none), install them and wait for the job, which stays on this page."""
    chosen = walk_mods()
    for mod in chosen:
        box = win.box("Include " + mod.name)
        if box is None or (not box[0] and not toggle("Include " + mod.name)(win)):
            return False
    return win.click(f"Install {len(chosen)}") and wait_task(win)


def installed_files_are_hardlinks(win) -> bool:
    """Each installed mod lists its files; a folder mod's are the same file (same index) as the
    output's, but for the settings each game keeps its own copy of."""
    good = True
    if installed_here(INSTALL_TARGET) != [m.name for m in walk_mods()]:
        return False
    for mod in walk_mods():
        dest = INSTALL_TARGET / mod.name
        marker = install.read_marker(INSTALL_TARGET, mod.name)
        wanted = {e[0]: e[1] for e in mods.files(mod)}
        listed = sorted(wanted) == sorted(marker["files"]) and all((dest / r).is_file() for r in wanted)
        linked = all(os.path.samefile(src, dest / rel) != is_settings(rel) for rel, src in wanted.items())
        print(f"     {mod.name}: {len(wanted)} files, mode {marker['mode']}, listed {listed}, hardlinked {linked}")
        good = good and listed and linked and marker["mode"] == "link"
    return good


def answer_vanilla(question: str):
    """An action answering a game's first-time `question` with its own models, when it is asked."""
    def _do(win):
        """Outline the game's own, then select."""
        if win.find(question) is None:
            return True
        return win.click("Original items" if "item" in question else "Vanilla") and win.click("Select")
    return _do


def play_in_both(win) -> bool:
    """Pick Both in the open menu; nothing to do without Enderal, where there is no menu."""
    return win.find("Both") is None or win.click("Both")


def escape(win) -> None:
    """Press Escape in the window."""
    win.post(WM_KEYDOWN, VK_ESCAPE, 0, 0)
    win.post(WM_KEYUP, VK_ESCAPE, 0, 0)


#: (name, action, labels expected afterwards; `!label` must be gone) for every screen, control and dialog.
STEPS = [
    ("start", lambda win: None, ("Settings", "Choose", "Convert", "Shared mods", "Install & play")),
    ("dependencies open", tap("Dependencies"), ("SKYRIM", "CONVERTING", "OUTPUT AND MOD MANAGER")),
    ("dependencies check again", tap("Check again"), ("Skyrim Special Edition", "Bundled tools")),
    ("dependencies versions", tap("Supported versions"), ("Supported Skyrim versions",)),
    ("dependencies versions close", tap("Done"), ("!Supported Skyrim versions",)),
    ("dependencies skyrim folder picker", picker("Change", "Browse For Folder"), ("SKYRIM",)),
    ("settings open", tap("Settings"), ("CAN BE CHANGED IN GAME (MCM)", "Class and birthsign", "CANNOT BE CHANGED IN GAME", "Birthsigns from", "!Drawing the menus")),
    ("settings look oblivion", dropdown("Look", "Oblivion"), ("!Drawing the menus",)),
    ("settings screen sheet", dropdown("Screen", "Character sheet"), ("!Drawing the menus",)),
    ("settings hover attribute", point("Screen", -838, 201), ()),
    ("settings tab standing", press("Screen", -285, 194), ()),
    ("settings look new vegas", dropdown("Look", "New Vegas (amber)"), ("!Drawing the menus",)),
    ("settings icons fallout", dropdown("Icons", "Fallout"), ("!Drawing the menus",)),
    ("settings look automatic", dropdown("Look", "Automatic"), ("Automatic look", "!Drawing the menus")),
    ("settings icons automatic", dropdown("Icons", "Automatic"), ("Automatic:", "!Drawing the menus")),
    ("settings screen birthsign", dropdown("Screen", "Birthsign"), ("!Drawing the menus",)),
    ("settings signs morrowind", tap("Morrowind"), ("!Drawing the menus",)),
    ("settings compare", tap("Compare"), ("The Lady", "The Atronach")),
    ("settings compare close", tap("Close"), ("!The Atronach",)),
    ("settings signs oblivion", tap("Oblivion"), ("!Drawing the menus",)),
    ("settings class question no", tap("No"), ("Class and birthsign",)),
    ("settings class question yes", tap("Yes"), ("Class and birthsign",)),
    ("settings degradation skyrim", tap("Skyrim too"), ("Weapon and armor degradation and repair",)),
    ("settings skill cap no", tap("No", 1), ("Skills can't improve past their governing attributes",)),
    ("settings quest markers yes", tap("Yes", 2), ("Quest markers in Morrowind and Redguard",)),
    ("settings gauntlets split", tap("Left and right"), ("Gauntlets in Oblivion and Nehrim",)),
    ("settings gauntlets pairs", tap("Pairs"), ("Gauntlets in Oblivion and Nehrim",)),
    ("settings skyrim gauntlets split", tap("Left and right", 1), ("Gauntlets in Skyrim and Enderal",)),
    ("settings skyrim gauntlets pairs", tap("Pairs", 1), ("Gauntlets in Skyrim and Enderal",)),
    ("settings continue", tap("Continue"), ("Remove from list",)),
    ("choose open", tap("Choose"), ("Remove from list",)),
    ("choose card oblivion", tap("Oblivion"), ("Remove from list",)),
    ("choose oblivion items", answer_vanilla("Which item models should Oblivion use?"), ("Steps and options", "PLUGIN", "FROM", "STATUS")),
    ("choose item models", tap("Item models"), ("Original items", "Remastered items", "A change takes about six minutes.")),
    ("choose item models folder", picker("Change folder", "Browse For Folder"), ("Remastered items",)),
    ("choose item models click beside", tap("Choose", 1), ("!Change folder",)),
    ("choose card new vegas", tap("Fallout New Vegas"), ("Steps and options",)),
    ("choose card nehrim", tap("Nehrim"), ("Where will you play it?", "Recommended", "!Steps and options")),
    ("choose nehrim in skyrim", taps("Skyrim", "Select"), ("Play in", "Steps and options", "!Where will you play it?")),
    ("choose nehrim play menu", tap("Play in"), ("With Enderal's leveling system.", "You can change this at any time.")),
    ("choose nehrim in both", play_in_both, ("Play in", "!You can change this at any time.")),
    ("choose card fallout 3", tap("Fallout 3"), ("Fallout3.esm",)),
    ("choose card arktwend", tap("Arktwend"), ("Arktwend_English.esm",)),
    ("choose card redguard", tap("Redguard"), ("Redguard",)),
    ("choose redguard models", answer_vanilla("Which models should Redguard use?"), ("Redguard.esm", "Models", "Creatures", "!Thrown weapons")),
    ("choose redguard models menu", tap("Models"), ("Redguard Remastered", "Recommended", "A change converts Redguard's meshes again.")),
    ("choose redguard escape", escape, ("!A change converts Redguard's meshes again.",)),
    ("choose redguard creatures menu", tap("Creatures"), ("Recommended", "A change exports and imports Redguard again.")),
    ("choose redguard click beside", tap("Choose", 1), ("!A change exports and imports Redguard again.",)),
    ("choose add game picker", picker("Add a game", "Browse For Folder"), ("PLUGIN",)),
    ("choose card morrowind", tap("Morrowind"), ("Steps and options",)),
    ("choose filter converted", tap("Converted ·", exact=False), ("Converted",)),
    ("choose filter out of date", tap("Out of date ·", exact=False), ()),
    ("choose filter not converted", tap("Not converted ·", exact=False), ("Not converted",)),
    ("choose filter archives", tap("From archives ·", exact=False), ()),
    ("choose filter ticked", tap("Ticked ·", exact=False), ()),
    ("choose filter all", tap("All ·", exact=False), ("AreaEffectArrows.esp",)),
    ("choose search", search("bloodmoon"), ("Bloodmoon.esm", "!AreaEffectArrows.esp")),
    ("choose search cleared", search(""), ("AreaEffectArrows.esp",)),
    ("choose row name unticks", toggle_counted("Bloodmoon.esm"), ()),
    ("choose row name ticks", toggle_counted("Bloodmoon.esm"), ()),
    ("choose mode menu", tap("Conversion"), ("Vanilla", "Morroblivion", "A change converts every Morrowind plugin again.")),
    ("choose mode menu closed", tap("Choose", 1), ("!A change converts every Morrowind plugin again.",)),
    ("choose thrown weapons menu", tap("Thrown weapons"), ("Morrowind's authored animations.",)),
    ("choose thrown weapons menu closed", tap("Choose", 1), ("!Morrowind's authored animations.",)),
    ("choose remove game asks", tap("Remove from list"), ("Remove Morrowind", "Keep")),
    ("choose remove game kept", tap("Keep"), ("!Remove Morrowind", "Data Files")),
    ("choose clear asks", tap("Clear"), ("Keep",)),
    ("choose clear kept", tap("Keep"), ("!Keep",)),
    ("choose steps dialog", tap("Steps and options"), ("TESRACT", "1. Read the game's files", ". Voices and sounds", "!Pack BSAs", "!Pack Mod Zip")),
    ("choose steps tab meshes", tap("Meshes"), ("Parallax", "Two-sided collision")),
    ("choose steps tab tesract", tap("TESRACT"), ("Download finished navmeshes", "Number of CPU Processes", "Run logs to keep")),
    ("choose steps tab steps", tap("Steps"), ("1. Read the game's files",)),
    ("choose steps done", tap("Done"), ("!1. Read the game's files",)),
    ("choose manage mods", tap("Manage added mods"), ("Added mods", "Tamriel Data (HD)")),
    ("choose manage mods cancel", tap("Cancel"), ("!Added mods",)),
    ("choose add archive picker", picker("Add mod archive", "Add a mod archive"), ("PLUGIN",)),
    ("choose add folder picker", picker("Add mod folder", "Browse For Folder"), ("PLUGIN",)),
    ("convert open", tap("Convert"), ("Log", "Full log")),
    ("convert clear log", tap("Clear"), ()),
    ("convert back to choose", taps("Convert", "Choose a game"), ("Remove from list",)),
    ("load order open", tap_read("Shared mods", "Distant LOD"), ("USED BY EVERY CONVERTED GAME", "Distant LOD")),
    ("load order body plugins", tap("Plugins"), ("Body slot patch", "Skyrim.esm")),
    ("load order body cancel", tap("Cancel"), ("!Body slot patch",)),
    ("load order lod worlds", lambda win: None, ("Worldspaces to build", "WrldMorrowind")),
    ("load order lod world off", toggle("WrldMorrowind", by_text=True), ()),
    ("load order lod world on", toggle("WrldMorrowind"), ()),
    ("load order lod worlds none", tap("None"), ()),
    ("load order lod worlds all", tap("All"), ()),
    ("load order lod dialog", tap("Order & detail"), ("The lower one wins", "Offer worldspaces the games originally left out")),
    ("load order lod move down", tap("↓"), ()),
    ("load order lod move up", tap("↑", 1), ()),
    ("load order lod plugin off", toggle("Morrowind.esm", by_text=True), ()),
    ("load order lod plugin on", toggle("Morrowind.esm", by_text=True), ()),
    ("load order lod force on", toggle("Offer worldspaces the games originally left out"), ()),
    ("load order lod force off", toggle("Offer worldspaces the games originally left out"), ()),
    ("load order lod plugins none", tap("None", 1), ()),
    ("load order lod plugins all", tap("All", 1), ()),
    ("load order lod reset", tap("Reset"), ("The lower one wins",)),
    ("load order lod done", tap("Done"), ("!The lower one wins",)),
    ("load order lod off shows the extras", toggle("Include Distant LOD"), ("!Worldspaces to build", "Oblivion's message boxes and cursor")),
    ("load order lod back on", toggle("Include Distant LOD"), ("Worldspaces to build",)),
    ("load order include runtime off", toggle("Include SKSE runtime"), ()),
    ("load order include runtime on", toggle("Include SKSE runtime"), ()),
    ("load order include off", toggle("Include Body patch"), ()),
    ("load order include on", toggle("Include Body patch"), ()),
    ("install open", tap("Install & play"), ("Install with", "Select all")),
    ("install into enderal", pick_game("Enderal"), ("Install with",)),
    ("install into skyrim", pick_game("Skyrim"), ("Install with",)),
    ("install manual", tap("Manual install"), ("Zips of the ticked mods", "Open Finished Mods", "!Uninstall")),
    ("install vortex", tap("Vortex"), ("hardlinked, same drive", "Open staging folder")),
    ("install mo2", tap("Mod Organizer 2"), ('profile "Default"', "Open mods folder")),
    ("install switch stays put", switch_stays_put, ()),
    ("install vortex again", tap("Vortex"), ("Open staging folder",)),
    ("install select none", tap("Select none"), ("Nothing ticked",)),
    ("install select all", tap("Select all"), ()),
    ("install select none again", tap("Select none"), ("Nothing ticked",)),
    ("install tick the walk mods", install_ticked_mods, ("Install with", "!Next: shared mods", "!Finished in")),
    ("install done dialog", tap("OK"), ("!Start Vortex",)),
    ("install back", tap("Install & play"), ("Installed",)),
    ("install files are hardlinks", installed_files_are_hardlinks, ()),
    ("install row uninstall asks", tap("Uninstall"), ("from Vortex? Your output folder keeps", "Keep")),
    ("install row uninstall keep", tap("Keep"), ("!Your output folder keeps",)),
    ("install row uninstall", tap("Uninstall"), ("Your output folder keeps",)),
    ("install row uninstall confirm", confirm_then_finish("Uninstall", "Keep"), ("Install with", "!Next: shared mods", "!Finished in")),
    ("install back after row uninstall", tap("Install & play"), ("Install with",)),
    ("install row uninstall removed one", one_uninstalled(INSTALL_TARGET), ()),
    ("install mo2 again", tap("Mod Organizer 2"), ("Open mods folder",)),
    ("install mo2 select none", tap("Select none"), ("Nothing ticked",)),
    ("install mo2 tick the walk mods", install_ticked_mods, ("Install with", "!Next: shared mods", "!Finished in")),
    ("install mo2 back", tap("Install & play"), ("Installed",)),
    ("install mo2 row uninstall", tap("Uninstall"), ("from Mod Organizer 2? Your output folder keeps",)),
    ("install mo2 row uninstall confirm", confirm_then_finish("Uninstall", "Keep"), ("Install with", "!Next: shared mods", "!Finished in")),
    ("install mo2 back after row uninstall", tap("Install & play"), ("Install with",)),
    ("install mo2 row uninstall removed one", one_uninstalled(FAKE_MO2 / "mods"), ()),
    ("install mo2 profile lists the rest", mo2_lists_only_the_rest, ()),
    ("install navmesh editor", tap("Open editor"), ("Navmesh editor", "Open in browser")),
    ("install navmesh server stop", tap("Stop"), ()),
    ("install navmesh server start", tap("Start"), ()),
    ("install navmesh close", tap("Close"), ("!Open in browser",)),
    ("footer advanced", tap("Advanced"), ("TESRACT", "1. Read the game's files")),
    ("footer advanced step off", toggle("1. Read the game's files", by_text=True), ()),
    ("footer advanced steps all", tap("All"), ()),
    ("footer advanced steps automatic", tap("Back to automatic"), ("Automatic: only what",)),
    ("footer advanced meshes", tap("Meshes"), ("Parallax",)),
    ("footer advanced parallax on", tap("On"), ()),
    ("footer advanced textures only on", toggle("Textures only, for PGPatcher"), ()),
    ("footer advanced textures only off", toggle("Textures only, for PGPatcher"), ()),
    ("footer advanced parallax off", tap("Off"), ()),
    ("footer advanced two-sided on", tap("Always on"), ()),
    ("footer advanced two-sided automatic", tap("Automatic"), ()),
    ("footer advanced masters", tap("Masters"), ("Mark as master", "Back to automatic")),
    ("footer advanced tesract", tap("TESRACT"), ("Download finished navmeshes", "Number of CPU Processes", "!Back to automatic")),
    ("footer advanced update check on", toggle("Check for updates at startup"), ()),
    ("footer advanced update check off", toggle("Check for updates at startup"), ()),
    ("footer advanced finished navmeshes on", toggle("Download finished navmeshes"), ()),
    ("footer advanced finished navmeshes off", toggle("Download finished navmeshes"), ()),
    ("footer advanced done", tap("Done"), ("!Number of CPU Processes",)),
    ("footer about", tap("About"), ("Released under the MIT License",)),
    ("footer about check updates", tap("Check for updates"), ()),
    ("footer about close", tap("Close"), ("!Released under the MIT License",)),
    ("footer report", tap("Report a problem"), ("What happened?", "Which run?", "In the report", "Create report")),
    ("footer report crash", tap("The game crashed"), ("Which crash?",)),
    ("footer report in the game", tap("Something is wrong in the game"), ("When did you last see it?",)),
    ("footer report window", tap("TESRACT or installing"), ("Window log", "!Which crash?")),
    ("footer report summary", tap("Read it"), ("Converted plugins",)),
    ("footer report back", tap("Back"), ("In the report",)),
    ("footer report cancel", tap("Cancel"), ("!In the report",)),
    ("footer theme dark", tap("Theme"), ()),
    ("footer theme light", tap("Theme"), ()),
    ("footer theme system", tap("Theme"), ()),
    ("footer update available", lambda win: win.click("Update available") or win.find("Update available") is None, ()),
]
def tick_only(plugin: str):
    """An action leaving `plugin` the only ticked plugin of the shown game."""
    def _do(win):
        """Untick every ticked plugin with the header box, then tick `plugin`."""
        search("")(win)
        if not win.click("Ticked ·", exact=False):
            return False
        time.sleep(0.8)
        header = win.box("All shown")
        if header is not None and header[0] and not toggle("All shown")(win):
            return False
        win.click("All ·", exact=False)
        search(plugin)(win)
        time.sleep(0.8)
        mine = win.box(plugin)
        return mine is not None and (mine[0] or toggle(plugin)(win))
    return _do


def clipboard_text() -> str:
    """The clipboard's text (the walk's desktop shares the app's clipboard), or ''."""
    USER.GetClipboardData.restype = ctypes.c_void_p
    K32.GlobalLock.restype, K32.GlobalLock.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    K32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not USER.OpenClipboard(None):
        return ""
    try:
        handle = USER.GetClipboardData(13)
        text = ctypes.wstring_at(K32.GlobalLock(handle)) if handle else ""
        if handle:
            K32.GlobalUnlock(handle)
        return text
    finally:
        USER.CloseClipboard()


def log_copies(needle: str):
    """An action pressing the log's Copy button and checking the clipboard then holds `needle`."""
    def _do(win):
        """True when the copied log holds `needle`."""
        if not win.click("Copy"):
            return False
        time.sleep(0.5)
        return needle in clipboard_text()
    return _do


def newest_run_log_clean(win) -> bool:
    """The newest run log ended OK and holds no failure, printing any it does."""
    log = max((DATA_ROOT / "logs").glob("run-*.log"), key=lambda p: p.stat().st_mtime)
    text = log.read_text(encoding="utf-8", errors="replace")
    bad = [line for line in text.splitlines() if any(m in line for m in RUN_FAILURES)]
    for line in bad[:10]:
        print(f"     {log.name}: {line.strip()}")
    return not bad and "EXIT: OK" in text


#: Seconds a real run may take.
RUN_LIMIT = 1200
#: Run log text that means part of a run failed.
RUN_FAILURES = ("[FAIL]", "WinError", "Traceback", "EXIT: ERRORS", "FAILED for")
#: Steps that start real conversions (`--runs`): one plugin's Creatures and Sounds, as a user runs them.
RUN_STEPS = [
    ("run choose morrowind", taps("Choose", "Morrowind"), ("Steps and options",)),
    ("run tick only tribunal", tick_only("Tribunal.esm"), ()),
    ("run steps creatures and sounds", taps("Steps and options", "Steps", "None"), ("1. Read the game's files",)),
    ("run step creatures", toggle("4. Creatures"), ()),
    ("run step sounds", toggle("6. Voices and sounds"), ()),
    ("run steps chosen", tap("Done"), ("Update 1",)),
    ("run convert running", run_started("Update 1"), ("Running · ", "Queued", "Copy")),
    ("run convert to the end", run_to_the_end(), ("Finished in",)),
    ("run log copies", log_copies("workers"), ()),
    ("run log has no failures", lambda win: newest_run_log_clean(win) or False, ()),
    ("run steps back to automatic", taps("Choose", "Steps and options", "Back to automatic", "Done"), ()),
]


# ---------------------------------------------------------------------------
#  Running
# ---------------------------------------------------------------------------

def put_back() -> None:
    """Give the user their settings back from SAVED, when a walk left it."""
    if SAVED.is_file():
        os.replace(SAVED, CONFIG)


def guard(pid: int) -> int:
    """Wait for walk `pid` to end, however it ends, then `put_back`."""
    handle = K32.OpenProcess(0x00100000, False, pid)
    if handle:
        K32.WaitForSingleObject(handle, 0xFFFFFFFF)
        K32.CloseHandle(handle)
    put_back()
    return 0


def _self(option: str) -> list:
    """The command running this tool with `option` for the walk in this process."""
    return [sys.executable, "-m", "tools.validate.gui_walk", option, str(os.getpid())]


def start_guard(pid: int) -> int:
    """Start the `guard` of walk `pid` and end, so that no process tree holds it and killing the walk's spares it."""
    subprocess.Popen([*_self("--guard")[:-1], str(pid)], cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    return 0


def lend_settings(unanswered: bool) -> None:
    """Point the settings at the fakes, with Distant LOD on, no update check and, when `unanswered`, no first-time
    answers; the real ones wait in SAVED, watched by a `guard` that outlives a killed walk.

    See: docs/commentary/core_gui.md#walk-settings
    """
    put_back()
    settings = {**json.loads(CONFIG.read_bytes()), "include.lod": True, UPDATE_CHECK_CONFIG_KEY: False,
                **make_fakes()}
    settings = {k: v for k, v in settings.items() if not (unanswered and k in ANSWERS)}
    shutil.copy2(CONFIG, SAVED)
    subprocess.run(_self("--start-guard"), cwd=REPO, check=True)
    CONFIG.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def app_command(args) -> list:
    """What starts the app: the exe, or gui.py on a copy of the conversion records (on the real ones for `--runs`)."""
    if args.exe:
        return [args.exe]
    if args.runs:
        return [sys.executable, "gui.py"]
    records = FAKES / STATE_FILE.name
    if STATE_FILE.is_file():
        shutil.copy2(STATE_FILE, records)
    return [sys.executable, "-c", APP, str(records)]


def walk_here(args) -> int:
    """On this desktop: start the app, walk it (or list its labels), close it, put the settings back."""
    lend_settings(args.unanswered)
    os.environ.update({"APPDATA": str(FAKE_APPDATA), DOCUMENTS_ENV: str(FAKE_DOCUMENTS)})
    win = Window(app_command(args), Path(args.out) / "app_output.txt")
    print(f"window after {win.shown_after:.2f}s", flush=True)
    try:
        if args.list:
            list_labels(win, args.click, Path(args.out))
            return 0
        return walk(win, Path(args.out), args.only, args.runs)
    finally:
        win.close()
        put_back()
        shutil.rmtree(FAKES, ignore_errors=True)


def _alive(pid: int) -> bool:
    """Whether process `pid` still runs."""
    handle = K32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    code = wintypes.DWORD(0)
    K32.GetExitCodeProcess(handle, ctypes.byref(code))
    K32.CloseHandle(handle)
    return code.value == STILL_ACTIVE


def _take_turn() -> None:
    """Wait until no other walk runs (they share the hidden desktop and conversion_config.json), then hold WALK_LOCK."""
    told = False
    while True:
        try:
            fd = os.open(WALK_LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return
        except FileExistsError:
            try:
                holder = int(WALK_LOCK.read_text() or 0)
            except (OSError, ValueError):
                holder = 0
            if holder and not _alive(holder):
                WALK_LOCK.unlink(missing_ok=True)
                continue
            if not told:
                print(f"waiting for another walk (pid {holder}) to finish", flush=True)
                told = True
            time.sleep(2)


def walk_hidden(out: Path) -> int:
    """Run this tool again with --here on the hidden desktop, wait for it, and print its report."""
    _take_turn()
    try:
        return _walk_hidden(out)
    finally:
        WALK_LOCK.unlink(missing_ok=True)


def _walk_hidden(out: Path) -> int:
    """The hidden walk itself, once this process holds the walk lock."""
    report = out / "report.txt"
    report.unlink(missing_ok=True)
    argv = " ".join(f'"{a}"' for a in ["-m", "tools.validate.gui_walk", "--here"] + sys.argv[1:])
    pid = hidden_launch.launch(sys.executable, str(REPO), DESKTOP, [], {"PYTHONIOENCODING": "utf-8"}, argv)
    handle = K32.OpenProcess(0x00100000 | 0x1000, False, pid)
    finished = K32.WaitForSingleObject(handle, WALK_LIMIT * 1000) == 0
    code = wintypes.DWORD(1)
    K32.GetExitCodeProcess(handle, ctypes.byref(code))
    K32.CloseHandle(handle)
    if not finished:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    print(report.read_text(encoding="utf-8") if report.is_file() else "no report written")
    if not finished:
        print(f"stopped after {WALK_LIMIT} s")
    return code.value if finished else 1


def main() -> int:
    """Walk the window (or list its labels) on the hidden desktop; exit 1 when any step failed."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--exe", help="the built TESRACT.exe (default: python gui.py)")
    ap.add_argument("--out", default=str(REPO / "temp" / "gui_walk"), help="where the report and pictures go")
    ap.add_argument("--list", action="store_true", help="print every label of every screen")
    ap.add_argument("--click", nargs="+", default=[],
                    help="with --list: click these labels first (Label>PATH answers the file picker it opens), "
                         "then list and picture the screen as clicked.png")
    ap.add_argument("--only", nargs="+", default=[], help="run only the steps whose names contain these")
    ap.add_argument("--runs", action="store_true", help="also start real conversions from the window")
    ap.add_argument("--unanswered", action="store_true", help="start with no game's first-time questions answered")
    ap.add_argument("--here", action="store_true", help="walk on this desktop (what the hidden run does)")
    ap.add_argument("--guard", type=int, help="wait for this walk (a pid) to end, then put the user's settings back")
    ap.add_argument("--start-guard", type=int, help="start --guard for this walk in a process tree of its own")
    args = ap.parse_args()
    if args.guard or args.start_guard:
        return guard(args.guard) if args.guard else start_guard(args.start_guard)
    args.exe = str(Path(args.exe).resolve()) if args.exe else None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if not args.here:
        return walk_hidden(out)
    with open(out / "report.txt", "w", encoding="utf-8") as report:
        sys.stdout = report
        return walk_here(args)


if __name__ == "__main__":
    sys.exit(main())
