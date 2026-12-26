"""Open the TESRACT window on made-up user PCs, damaged or unusual ones, and check that it still starts and explains.

usage: python -m tools.validate.gui_setups [--only NAME ...] [--list] [--out DIR] [--exe PATH | --code DIR]

A few setups run at once (--workers), each on a hidden desktop of its own. Each setup (tools/validate/setup_boxes.py) is a sandbox folder of its own: settings, export, output, a small
game, Mod Organizer 2 and the AppData folders. The real window opens there on a hidden desktop; nothing of this
checkout's settings, export or output is read or written. A setup fails when no window appears, an error is shown
or printed, an expected label is missing, or it opens slower than --limit. One line per setup goes to
`<out>/results.txt` as it finishes, with its picture beside it, and one from before each click.
See: docs/commentary/core_gui.md#odd-setups
"""

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS
from tools.live import hidden_launch
from tools.validate.gui_walk import REPO, USER, Window, capture_window, errors_shown, wait_for
from tools.validate.setup_boxes import LIMITED, SETUPS, Box, limited_python

#: The start of the hidden desktops' names, one per setup: a window is found by its title, so each needs its own.
DESKTOP = "tesract_gui_setups"
#: Seconds one setup may take before it is stopped.
SETUP_LIMIT = 110

# ---------------------------------------------------------------------------
#  One setup, on the hidden desktop
# ---------------------------------------------------------------------------


def check_here(name: str, out: Path, exe: str, code: str, limit: float) -> int:
    """Build setup `name`, open the window in it, record its verdict in results.txt; 0 when it passed."""
    make, expect, *clicks = SETUPS[name]
    box = Box(out / "boxes" / name)
    make(box)
    os.environ.update(box.env())
    problems, shown, python = [], 0.0, sys.executable
    if name in LIMITED:
        python = str(limited_python(box.root / "Python"))
        os.environ["PYTHONHOME"] = sys.base_prefix
    try:
        win = Window([exe] if exe else [python, str(Path(code) / "gui.py")], out / f"{name}.txt")
    except RuntimeError as exc:
        capture_window(USER.GetDesktopWindow(), out / f"{name}.png")
        lines = (out / f"{name}.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()
        return record(out, name, [f"{exc}: {lines[-1] if lines else 'nothing printed'}"], shown)
    try:
        shown = win.shown_after
        problems += [f"missing {miss!r}" for miss in wait_for(win, expect)]
        for turn, (label, then) in enumerate(clicks):
            win.capture(out / f"{name}.{turn}.png")
            problems += act(win, box, label)
            problems += [f"missing {miss!r} after {label!r}" for miss in wait_for(win, then)]
            if not win.alive():
                break
        problems += [f"error shown: {text!r}" for text in errors_shown(win)]
        problems += [f"app error: {text}" for text in win.new_errors()]
        if not win.alive():
            problems.append("the app exited")
        elif shown > limit:
            problems.append(f"slower than {limit:.0f} s")
        if win.alive():
            win.capture(out / f"{name}.png")
    finally:
        win.close()
        box.unlock()
    return record(out, name, problems, shown)


def act(win, box, label: str) -> list:
    """Click `label`, "drop:NAME" that file of the sandbox on the window, or "close" it; returns the problems."""
    if label == "close":
        win.ask_to_close()
        return []
    if label.startswith("drop:"):
        win.drop(box.root / label[5:])
        return []
    return [] if win.click(label) else [f"nothing to click named {label!r}"]


def record(out: Path, name: str, problems: list, shown: float) -> int:
    """Append one setup's verdict to results.txt; 0 when it has no problems."""
    verdict = "FAIL" if problems else "ok  "
    with open(out / "results.txt", "a", encoding="utf-8") as handle:
        handle.write(f"{verdict} {name} (window after {shown:.1f}s)" + (f"  -- {'; '.join(problems)}" if problems else "")
                     + "\n")
    return 1 if problems else 0

# ---------------------------------------------------------------------------
#  Running them
# ---------------------------------------------------------------------------


def run_hidden(name: str, args) -> bool:
    """Run one setup in a process on the hidden desktop; True when it passed."""
    argv = ["-m", "tools.validate.gui_setups", "--here", name, "--out", args.out, "--limit", str(args.limit)]
    argv += ["--exe", args.exe] if args.exe else ["--code", args.code]
    pid = hidden_launch.launch(sys.executable, str(REPO), f"{DESKTOP}_{name}", [], {"PYTHONIOENCODING": "utf-8"},
                               " ".join(f'"{a}"' for a in argv))
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x00100000 | 0x1000, False, pid)
    done = kernel.WaitForSingleObject(handle, SETUP_LIMIT * 1000) == 0
    code = wintypes.DWORD(1)
    kernel.GetExitCodeProcess(handle, ctypes.byref(code))
    kernel.CloseHandle(handle)
    if not done:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, **POPEN_FLAGS)
        record(Path(args.out), name, [f"stopped after {SETUP_LIMIT} s"], 0.0)
    return done and code.value == 0


def run_and_print(name: str, args) -> bool:
    """Run one setup and print its verdict; True when it passed."""
    started = time.perf_counter()
    passed = run_hidden(name, args)
    results = Path(args.out) / "results.txt"
    lines = results.read_text(encoding="utf-8").splitlines() if results.is_file() else []
    mine = [line for line in lines if line[5:].startswith(f"{name} ")]
    print((mine or [f"FAIL {name}: wrote no result"])[-1] + f"  [{time.perf_counter() - started:.0f}s]", flush=True)
    return passed


def main() -> int:
    """Run the chosen setups and print each verdict; 1 when any failed."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="+", default=[], help="run only the setups whose names contain these")
    ap.add_argument("--list", action="store_true", help="print every setup's name and what it is")
    ap.add_argument("--out", default=str(REPO / "temp" / "gui_setups"), help="where results and pictures go")
    ap.add_argument("--exe", default="", help="the built TESRACT.exe (default: python gui.py)")
    ap.add_argument("--code", default=str(REPO), help="run this checkout's gui.py (an older copy, to compare with)")
    ap.add_argument("--limit", type=float, default=15.0, help="seconds a window may take to open")
    ap.add_argument("--workers", type=int, default=4, help="setups running at once (each is one small window)")
    ap.add_argument("--here", default="", help="run this one setup on this desktop (what the hidden run does)")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    args.out = str(out)
    if args.here:
        return check_here(args.here, out, args.exe, args.code, args.limit)
    names = [n for n in SETUPS if (not args.only or any(o in n for o in args.only)) and not (args.exe and n in LIMITED)]
    if args.list:
        print("\n".join(f"{n}: {SETUPS[n][0].__doc__.splitlines()[0]}" for n in names))
        return 0
    results = out / "results.txt"
    results.unlink(missing_ok=True)
    with ThreadPoolExecutor(args.workers) as pool:
        failed = sum(not passed for passed in pool.map(lambda name: run_and_print(name, args), names))
    shutil.rmtree(out / "boxes", ignore_errors=True)
    print(f"{len(names) - failed}/{len(names)} setups passed; pictures in {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
