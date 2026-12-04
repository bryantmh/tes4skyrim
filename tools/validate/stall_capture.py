"""Watch a build's log; when it stops growing, capture the evidence of the stall and exit. Kills nothing.

usage: python -m tools.validate.stall_capture <log file> <match> [--quiet 300] [--out temp/stall]

`match` is text in the build's command line (e.g. "Fallout3.esm --data-dir"). On a stall it writes
`<out>/stall_<time>.txt`: free commit, the log tail, and for every python process whose command line holds
`match`, and every descendant of one, its pid, parent, CPU seconds, working set and a `py-spy dump` stack.
See: docs/commentary/performance.md#stall-capture
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS
from core.worker_budget import free_commit_mb


def processes() -> list:
    """Every python process: ProcessId, ParentProcessId, CommandLine, cpu seconds, working set MB."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | ForEach-Object { $p = Get-Process -Id "
          "$_.ProcessId -ErrorAction SilentlyContinue; [pscustomobject]@{ProcessId=$_.ProcessId; "
          "ParentProcessId=$_.ParentProcessId; CommandLine=$_.CommandLine; Cpu=$p.CPU; "
          "Mb=[math]::Round($p.WorkingSet64/1MB)} } | ConvertTo-Json -Compress")
    out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True,
                         **POPEN_FLAGS).stdout.strip()
    rows = json.loads(out) if out else []
    return rows if isinstance(rows, list) else [rows]


def build_tree(rows: list, match: str) -> list:
    """The processes whose command line holds `match`, and all their descendants."""
    def matches(r):
        cmd = r['CommandLine'] or ''
        return match in cmd and 'stall_capture' not in cmd

    keep = {r['ProcessId'] for r in rows if matches(r)}
    grew = True
    while grew:
        more = {r['ProcessId'] for r in rows if r['ParentProcessId'] in keep} - keep
        keep |= more
        grew = bool(more)
    return [r for r in rows if r['ProcessId'] in keep]


def capture(log: Path, match: str, out_dir: Path) -> Path:
    """Write the evidence file; its path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f'stall_{time.strftime("%Y%m%d_%H%M%S")}.txt'
    lines = [f'stall of {log} at {time.ctime()}', f'commit free {free_commit_mb() / 1024:.1f} GB', '',
             '--- log tail ---', *log.read_text(encoding='utf-8', errors='replace').splitlines()[-30:], '']
    for r in build_tree(processes(), match):
        lines.append(f'--- pid {r["ProcessId"]} parent {r["ParentProcessId"]} cpu {r["Cpu"]} s '
                     f'{r["Mb"]} MB: {(r["CommandLine"] or "")[:200]}')
        dump = subprocess.run(['py-spy', 'dump', '--pid', str(r['ProcessId'])], capture_output=True, text=True,
                              **POPEN_FLAGS)
        lines += [dump.stdout or dump.stderr, '']
    path.write_text('\n'.join(lines), encoding='utf-8')
    return path


def main() -> int:
    """Watch until the log goes quiet (capture, exit 1) or the build's processes are gone (exit 0)."""
    ap = argparse.ArgumentParser()
    ap.add_argument('log')
    ap.add_argument('match')
    ap.add_argument('--quiet', type=float, default=300)
    ap.add_argument('--out', default='temp/stall')
    args = ap.parse_args()
    log, last, since = Path(args.log), -1, time.time()
    while True:
        size = log.stat().st_size if log.exists() else 0
        if size != last:
            last, since = size, time.time()
        elif time.time() - since > args.quiet:
            print(f'STALLED: evidence in {capture(log, args.match, Path(args.out))}', flush=True)
            return 1
        if last > 0 and not build_tree(processes(), args.match):
            print('build finished', flush=True)
            return 0
        time.sleep(15)


if __name__ == '__main__':
    sys.exit(main())
