"""List NIFs whose vertex colors hold a channel outside 0.0-1.0.

Usage:
  python -m tools.nif.vertex_color_census <bsa or mesh dir>... --out <results.jsonl>
                                          [--workers N]

Each mesh's result is appended to `--out` as it is computed; a rerun skips the
meshes already there. Prints the out-of-range meshes and the totals.
See: docs/commentary/asset_convert_nif.md#geometry-sanitising
"""
import argparse
import io
import json
import os
from multiprocessing import Pool, cpu_count
from pathlib import Path

from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources.bsa_extract import iter_bsa


def out_of_range(raw: bytes):
    """-> number of vertex colors with a channel outside 0-1, or None if unreadable."""
    data = NifFormat.Data()
    try:
        data.read(io.BytesIO(raw))
    except Exception:
        return None
    hits = 0
    for block in data.blocks:
        if not isinstance(block, NifFormat.NiGeometryData):
            continue
        for c in getattr(block, 'vertex_colors', []):
            if any(not 0.0 <= getattr(c, ch) <= 1.0 for ch in 'rgba'):
                hits += 1
    return hits


def _scan(item):
    """Pool worker: (name, bytes) -> (name, hits)."""
    name, raw = item
    return name, out_of_range(raw)


def iter_meshes(source: str):
    """Yield (path, bytes) for every .nif in a BSA or under a directory."""
    if source.lower().endswith('.bsa'):
        for path, raw in iter_bsa(source):
            if path.lower().endswith('.nif'):
                yield path.lower(), raw
        return
    for path in Path(source).rglob('*.nif'):
        yield str(path.relative_to(source)).lower(), path.read_bytes()


def _load(out: str) -> dict:
    """Results already saved in `out`: mesh -> hits."""
    done = {}
    if os.path.exists(out):
        with open(out, encoding='utf-8') as f:
            for line in f:
                rec = json.loads(line)
                done[rec['mesh']] = rec['hits']
    return done


def main():
    """Scan the sources, save each result as it lands, print the census."""
    ap = argparse.ArgumentParser()
    ap.add_argument('sources', nargs='+')
    ap.add_argument('--out', required=True)
    ap.add_argument('--workers', type=int, default=max(1, cpu_count() - 1))
    args = ap.parse_args()
    done = _load(args.out)
    todo = (m for s in args.sources for m in iter_meshes(s) if m[0] not in done)
    with Pool(args.workers) as pool, open(args.out, 'a', encoding='utf-8') as f:
        for name, hits in pool.imap_unordered(_scan, todo, chunksize=16):
            done[name] = hits
            f.write(json.dumps({'mesh': name, 'hits': hits}) + '\n')
            f.flush()
    bad = sorted((m, h) for m, h in done.items() if h)
    for mesh, hits in bad:
        print(f'{hits:6d}  {mesh}')
    unreadable = sum(1 for h in done.values() if h is None)
    print(f'{len(bad)} of {len(done)} meshes out of range; {unreadable} unreadable')


if __name__ == '__main__':
    main()
