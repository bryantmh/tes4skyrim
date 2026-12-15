"""Benchmark + byte-equality harness for NIF conversion changes.

Mesh conversion is one process per core, so wall-clock is set by per-mesh CPU
cost. This harness converts a fixed, seeded sample of real NIFs in one process,
records a SHA-1 per output, and compares against a stored baseline.

    # record the baseline (do this BEFORE changing anything)
    python tools/nif/nif_perf.py --save-baseline temp/nif_base.json --count 40

    # after a change: same sample, compares hashes and reports the speedup
    python tools/nif/nif_perf.py --baseline temp/nif_base.json --count 40

    # find the hot kernel instead of timing
    python tools/nif/nif_perf.py --profile --count 12 --top 25

`--seed` picks a different sample; `--plugin` selects the export tree (any game:
`convert_nif` dispatches Morrowind and Fallout meshes itself). `--keep DIR`
writes each output under its source-relative path, for structural diffs. Texture
paths use the plugin's asset namespace, as the pipeline's do.

The harness re-executes itself with ``PYTHONHASHSEED=0`` before importing the
converter, so a baseline comparison measures the code change and not the seed.
"""
import argparse
import cProfile
import hashlib
import io
import json
import os
import pstats
import random
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

if os.environ.get('PYTHONHASHSEED') != '0':
    os.environ['PYTHONHASHSEED'] = '0'
    os.execv(sys.executable, [sys.executable] + sys.argv)

from asset_convert.game_paths import namespace_for, set_namespace
from asset_convert.nif import nif_converter as nc
from asset_convert.nif.nif_batch import SKIP_PATHS
from asset_convert.sources import source_files


def collect(src_root: Path, count: int, seed: int, include_lod: bool):
    """The sorted seeded sample of `count` convertible NIFs under `src_root`."""
    nifs = []
    for p in (src_root / rel for rel in source_files.relative_paths(src_root, '.nif')):
        rel = [x.lower() for x in p.relative_to(src_root).parts]
        if any(s in rel for s in SKIP_PATHS):
            continue
        if not include_lod and p.stem.lower().endswith('_far'):
            continue
        nifs.append(p)
    nifs.sort()
    rnd = random.Random(seed)
    if count < len(nifs):
        nifs = rnd.sample(nifs, count)
    return sorted(nifs)


def convert_all(sample, src_root, out_dir, keep):
    """Convert every sampled NIF; ({relpath: sha1 or marker}, elapsed s). `keep` names outputs by relpath."""
    hashes = {}
    t0 = time.perf_counter()
    for i, p in enumerate(sample):
        rel = str(p.relative_to(src_root)).replace('\\', '/')
        dst = out_dir / rel if keep else out_dir / f"{i}.nif"
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            nc.convert_nif(str(p), str(dst), src_meshes_dir=str(src_root))
        except Exception as exc:
            hashes[rel] = f"EXC:{exc.__class__.__name__}"
            continue
        hashes[rel] = (hashlib.sha1(dst.read_bytes()).hexdigest()
                       if dst.exists() else "MISSING")
    return hashes, time.perf_counter() - t0


def parse_args():
    """The command line."""
    ap = argparse.ArgumentParser()
    ap.add_argument('--plugin', default='Oblivion.esm')
    ap.add_argument('--count', type=int, default=40)
    ap.add_argument('--seed', type=int, default=23)
    ap.add_argument('--include-lod', action='store_true',
                    help='also sample *_far.nif (excluded by default)')
    ap.add_argument('--save-baseline', metavar='PATH')
    ap.add_argument('--baseline', metavar='PATH')
    ap.add_argument('--keep', metavar='DIR', help='write outputs here by source-relative path')
    ap.add_argument('--profile', action='store_true')
    ap.add_argument('--top', type=int, default=25)
    ap.add_argument('--sort', default='tottime')
    return ap.parse_args()


def profile(a, sample, src_root, out_dir):
    """Convert the sample under cProfile and print the top functions; 0."""
    pr = cProfile.Profile()
    pr.enable()
    _hashes, dt = convert_all(sample, src_root, out_dir, a.keep)
    pr.disable()
    print(f"\n{dt:.2f}s total, {dt / len(sample) * 1000:.0f} ms/mesh\n")
    s = io.StringIO()
    pstats.Stats(pr, stream=s).sort_stats(a.sort).print_stats(a.top)
    print(s.getvalue())
    return 0


def compare(baseline, hashes, dt):
    """Print the speedup and differing outputs against `baseline`; 0 when byte-identical."""
    base = json.loads(Path(baseline).read_text(encoding='utf-8'))
    bh = base['hashes']
    diff = [k for k in sorted(set(bh) | set(hashes)) if bh.get(k) != hashes.get(k)]
    print(f"\nbaseline {base['seconds']:.2f}s -> now {dt:.2f}s = {base['seconds'] / dt:.2f}x")
    print(f"outputs differing: {len(diff)} of {len(hashes)}")
    for k in diff[:10]:
        print(f"  {k}: {bh.get(k)} -> {hashes.get(k)}")
    print("BYTE-IDENTICAL" if not diff else "*** MISMATCH ***")
    return 0 if not diff else 1


def main():
    """Time the sample, then save or compare a baseline; the exit code."""
    a = parse_args()
    set_namespace(namespace_for(Path('export') / a.plugin))
    src_root = Path('export') / a.plugin / 'meshes'
    if not source_files.is_dir(src_root):
        print(f"no mesh tree at {src_root}", file=sys.stderr)
        return 2
    sample = collect(src_root, a.count, a.seed, a.include_lod)
    total_kb = sum(source_files.signature(p)[0] for p in sample) / 1024
    print(f"{len(sample)} NIFs, {total_kb:,.0f} KB (plugin={a.plugin} seed={a.seed})")
    out_dir = Path(a.keep) if a.keep else Path(tempfile.mkdtemp(prefix='nifperf_'))
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        nc.convert_nif(str(sample[0]), str(out_dir / 'warm.nif'), src_meshes_dir=str(src_root))
    except Exception:
        pass
    if a.profile:
        return profile(a, sample, src_root, out_dir)
    hashes, dt = convert_all(sample, src_root, out_dir, a.keep)
    print(f"{dt:.2f}s total, {dt / len(sample) * 1000:.0f} ms/mesh, {total_kb / dt:,.0f} KB/s")
    if a.save_baseline:
        Path(a.save_baseline).write_text(json.dumps({'seconds': dt, 'hashes': hashes}, indent=1), encoding='utf-8')
        print(f"baseline saved to {a.save_baseline}")
        return 0
    return compare(a.baseline, hashes, dt) if a.baseline else 0


if __name__ == '__main__':
    sys.exit(main())
