"""Paint the land's pages and put one at every ground texture the converted Redguard.esm names.

Run: python assets/redguard/visual_overhaul/land/build.py [page ...]
See: docs/commentary/assets_redguard_visual_overhaul.md#land
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from asset_convert.texture.image_transcode import encode_dds
from core.heavy_lock import hold_heavy_lock
import grounds
from overhaul_build import OUTPUT, ROOT, publish

#: An LTEX's texture: its palette folder, tile and twin.
ICON = re.compile(r"ICON=textures\\\\(\w+)\\\\302_(\d+)([a-z]*)\.dds")
#: Pages painted at once; each takes about 2 GB.
WORKERS = 3


def ground_files(export):
    """{page painter: [texture path without its ending]} for the grounds of the export's LTEX records and the pages of OWN."""
    places = defaultdict(set)
    for palette, tile, twin in ICON.findall((export / "LTEX.txt").read_text("utf-8")):
        page = grounds.page_for(palette, tile, twin)
        if page:
            places[page].add(f"textures/redguard/{palette}/302_{tile}{twin}")
    for path, page in grounds.OWN.items():
        places[page].add(f"textures/redguard/{path}")
    return {page: sorted(paths) for page, paths in places.items()}


def page_files(job):
    """{relative path: DDS bytes} of one page at all its places, in a worker."""
    page, paths = job
    color, normal = (encode_dds(image) for image in grounds.painted(page))
    print(f"{page.__name__}: {len(paths)} grounds", flush=True)
    return {f"{path}{ending}.dds": dds for path in paths for ending, dds in (("", color), ("_n", normal))}


def main():
    """Paint the pages, all or the ones named."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pages", nargs="*", help="Only these pages of grounds.py")
    parser.add_argument("--export", default=ROOT / "export/Redguard.esm", type=Path, help="Redguard's export folder")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    jobs = [(page, paths) for page, paths in ground_files(args.export).items()
            if not args.pages or page.__name__ in args.pages]
    hold_heavy_lock("Redguard land pages")
    with ProcessPoolExecutor(min(WORKERS, max(len(jobs), 1))) as pool:
        for files in pool.map(page_files, jobs):
            publish(args.output, files, [])


if __name__ == "__main__":
    main()
