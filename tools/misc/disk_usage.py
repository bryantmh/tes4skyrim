"""List the largest children of a folder, never following a junction or symlink.

Usage: python tools/misc/disk_usage.py <folder>... [--min-gb 0.5] [--top 40]

A hard-linked file counts at every name, so a delete may free less than its size.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

GB = 1024 ** 3


def is_link(entry: os.DirEntry) -> bool:
    """Return whether an entry is a symlink or an NTFS junction."""
    return entry.is_symlink() or entry.is_junction()


def tree_size(path: str) -> tuple[int, float]:
    """Return (bytes, newest mtime) of the real files under a folder."""
    total, newest, stack = 0, 0.0, [path]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            if is_link(entry):
                continue
            if entry.is_dir(follow_symlinks=False):
                stack.append(entry.path)
                continue
            stat = entry.stat(follow_symlinks=False)
            total += stat.st_size
            newest = max(newest, stat.st_mtime)
    return total, newest


def measure(entry: os.DirEntry) -> tuple[int, float, str]:
    """Return (bytes, newest mtime, label) of one child of the folder."""
    if is_link(entry):
        return 0, 0.0, f"{entry.name} -> link"
    if entry.is_dir():
        return *tree_size(entry.path), entry.name + "/"
    stat = entry.stat()
    return stat.st_size, stat.st_mtime, entry.name


def main() -> int:
    """Print each folder's largest children with the newest file date."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+")
    parser.add_argument("--min-gb", type=float, default=0.5)
    parser.add_argument("--top", type=int, default=40)
    args = parser.parse_args()
    for folder in args.folders:
        with ThreadPoolExecutor(16) as pool:
            rows = sorted(pool.map(measure, os.scandir(folder)), reverse=True)
        print(f"{sum(r[0] for r in rows) / GB:9.1f} GB  {folder}")
        for size, newest, label in rows[:args.top]:
            if size >= args.min_gb * GB:
                day = time.strftime("%Y-%m-%d %H:%M", time.localtime(newest))
                print(f"  {size / GB:9.2f}  {day}  {label}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
