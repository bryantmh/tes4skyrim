"""Photographs a plugin's people side by side in the arena of the running test game, one labeled sheet per view.

    python -m tools.live.lineup --instance N --plugin X.esm --out temp/<task>/faces [--view face body back]
        [--bare] [--equip <FormID>...] <EditorID>...

Launch with `tools.live.creature_sweep start` (no HUD, no grass). Writes `<out>_<view>.png`; every person is new, held still and removed afterwards. Test code only.
See: docs/commentary/headless_testing.md#lineup
"""
import argparse
import math
import re
import shutil
import time
from pathlib import Path

from PIL import Image, ImageDraw

from tools.live import look, proof_store
from tools.live import test_instance as ti
from tools.live.creature_sweep import Arena
from tools.live.game_bridge import Bridge
from tools.live.nif_live import Live
from tools.live.proof import build_fingerprint
from tools.live.proof_capture import frame
from tools.live.tes4_cases import load_order

#: View: degrees around the person from the front, distance, and the height looked at.
VIEWS = {'face': (0, 42, 121), 'side': (70, 42, 121), 'body': (0, 200, 66), 'left': (75, 200, 66),
         'back': (180, 200, 66), 'chest': (0, 120, 92)}
#: Units between two people, people per row of a sheet, and a tile's size.
APART, PER_ROW, TILE = 220, 6, (400, 500)
#: Real seconds the newcomers get to load and settle.
SETTLE = 6.0


#: The head bone, how far above it the face's middle is, and how near the camera stands to it.
HEAD, MIDDLE, NEAR = 'NPC Head [Head]', 3.0, 38.0


def before_head(bridge: Bridge, ref: int) -> tuple:
    """The camera pose straight before a person's face, wherever the head is turned."""
    live = Live(bridge)
    turned, (x, y, z) = live.world(live.find_nodes(live.root_3d(ref), [HEAD])[HEAD])
    aim = x, y, z + MIDDLE
    return look.facing_point(tuple(a + NEAR * turned[axis] for a, axis in zip(aim, (1, 4, 7))), aim)


def form_ids(plugin: str, wanted: list) -> dict:
    """{EditorID: local FormID} of the `wanted` NPC_ records in the plugin's export; all of them when none is named."""
    out = {}
    for record in Path(f'export/{plugin}/NPC_.txt').read_text(encoding='utf-8', errors='replace').split('---RECORD_BEGIN---')[1:]:
        edid, form = (re.search(rf'^{key}=(.*)$', record, re.M) for key in ('EditorID', 'FormID'))
        if edid and (not wanted or edid.group(1) in wanted):
            out[edid.group(1)] = int(form.group(1), 16) & 0xFFFFFF
    return out


def stand(arena: Arena, form: int, spot: tuple, args) -> int:
    """A new person of `form` at `spot`, held still, without its things if `bare`; its reference id."""
    console = arena.b.console
    ref = arena.spawn(form)[1]
    for axis, value in zip('xyz', spot):
        console(f'setpos {axis} {value}', ref=ref)
    console('setrestrained 1', ref=ref)
    if args.bare:
        console('removeallitems', ref=ref)
    for item in args.equip:
        console(f'additem {item} 1', ref=ref)
        console(f'equipitem {item}', ref=ref)
    return ref


def beside(bridge: Bridge, ref: int, view: str) -> None:
    """Put the camera at a view around a standing person."""
    around, dist, height = VIEWS[view]
    where = [look.number(bridge.console(f'getpos {axis}', ref=ref)) for axis in 'xyz']
    side = math.radians(look.number(bridge.console('getangle z', ref=ref)) + around)
    aim = (where[0], where[1], where[2] + height)
    look.free_camera(bridge, False)
    look.place(bridge, look.facing_point((aim[0] + dist * math.sin(side), aim[1] + dist * math.cos(side), aim[2]), aim))


def photograph(bridge: Bridge, ref: int, view: str, path: str) -> Image.Image:
    """One view of a person with the world frozen, cut to a tile."""
    if view == 'face':
        look.free_camera(bridge, True)
        look.place(bridge, before_head(bridge, ref))
    else:
        beside(bridge, ref, view)
    time.sleep(.4)
    picture = Image.open(frame(bridge, path)).convert('RGB')
    look.release(bridge)
    wide = picture.height * TILE[0] // TILE[1]
    left = (picture.width - wide) // 2
    return picture.crop((left, 0, left + wide, picture.height)).resize(TILE, Image.LANCZOS)


def sheet(tiles: list, path: str) -> str:
    """The (label, picture) `tiles` on one page; its `path`."""
    page = Image.new('RGB', (TILE[0] * min(PER_ROW, len(tiles)), (TILE[1] + 16) * math.ceil(len(tiles) / PER_ROW)))
    for i, (label, picture) in enumerate(tiles):
        at = (i % PER_ROW * TILE[0], i // PER_ROW * (TILE[1] + 16))
        page.paste(picture, (at[0], at[1] + 16))
        ImageDraw.Draw(page).text((at[0] + 4, at[1] + 2), label, fill='yellow')
    page.save(path)
    print(path)
    return path


def keep(args, view: str, page: str) -> None:
    """Record a sheet as the item `view` of the proof task asked for, if any."""
    if args.proof:
        kept = proof_store.item_path(args.proof, args.phase, view)
        shutil.copyfile(page, kept)
        proof_store.record(args.proof, args.phase, view, kept, source='game',
                           fingerprint=build_fingerprint(args.instance), shows=args.shows)


def main() -> None:
    """Lines the people up, photographs every view, and takes them away again."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('--plugin', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--view', nargs='+', choices=VIEWS, default=['face'])
    parser.add_argument('--equip', nargs='*', default=[])
    parser.add_argument('--bare', action='store_true')
    parser.add_argument('--proof', default='', help='record each sheet as an item of this proof task')
    parser.add_argument('--phase', choices=('before', 'after'))
    parser.add_argument('--shows', default='')
    parser.add_argument('people', nargs='*')
    args = parser.parse_args()
    ti.use_instance(args.instance)
    with Bridge(pipe=ti.PIPE).connect(retries=60) as bridge:
        arena = Arena(bridge)
        arena.enter('land')
        bridge.console('tm')
        index = load_order(ti.plugins_txt()).index(args.plugin.lower())
        forms = form_ids(args.plugin, args.people)
        x, y, z = arena.home
        refs = {edid: stand(arena, index << 24 | form, (x + APART * (i % PER_ROW), y + APART * (1 + i // PER_ROW), z + 30), args)
                for i, (edid, form) in enumerate(forms.items())}
        time.sleep(SETTLE)
        for ref in refs.values():
            bridge.console('setangle z 180', ref=ref)
        time.sleep(1)
        for ref in refs.values():
            bridge.console('tai', ref=ref)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        for view in args.view:
            keep(args, view, sheet([(edid, photograph(bridge, ref, view, f'{args.out}_tile.png')) for edid, ref in refs.items()],
                                    f'{args.out}_{view}.png'))
        for ref in refs.values():
            bridge.console('disable', ref=ref)
            bridge.console('markfordelete', ref=ref)
        bridge.console('tm')


if __name__ == '__main__':
    main()
