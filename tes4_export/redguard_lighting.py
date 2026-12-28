"""Redguard's flames, lamps and interior light, rebuilt for Skyrim's renderer.

Flame and light positions are Redguard's; the effects, image spaces and brightness are Skyrim's.
See: docs/commentary/tes4_export_redguard.md#relighting
"""

import math
import shutil
from pathlib import Path

from asset_convert.nif.render_shapes import nif_bytes
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.sources import output_files
from asset_convert.sources.skyrim_assets import get_asset_bytes

from .record_types.common import escape_value
from .redguard_world import ref_lines

#: Scenes lit this way; every other scene keeps the plain signed-light conversion.
RELIT = frozenset(('TAVERN', 'ISLAND'))
#: Skyrim's FXfireWithEmbers01_lite, whose flame and glow are used, and its bed of coals, which is not.
FIRE_MESH, FIRE_COALS = 'meshes/effects/fxfirewithembers01_lite.nif', b'Coals'
#: MPSF (bank, image) of a flame sprite: (the sprite's height in units, its flames' (x, y, z from its foot, scale)).
FLAMES = (
    ((352, 0), (44.5, ((0.0, 0.0, -4.0, 0.43),))),
    ((494, 0), (96.0, ((0.0, 0.0, 2.0, 1.3), (34.0, 0.0, 0.0, 1.0), (-36.0, 0.0, 0.0, 1.05)))),
    ((72, 0), (61.5, ((-4.0, 12.0, -6.0, 1.9), (46.0, 34.0, -10.0, 1.3), (-48.0, 40.0, -10.0, 1.3), (0.0, 62.0, -10.0, 1.2)))),
)
HEARTH = (494, 0)
CANDLE = (352, 1)
#: The candle model whose top (units above its origin) carries a flame, and how near a light or a sprite shows it lit.
CANDLE_MODEL, CANDLE_TOP, CANDLE_LIT, CANDLE_SPRITE = 'CANDTOP1', 9.0, 64.0, 32.0
#: The end of a burning candle's mesh name, and the addon node index of Skyrim's candle flame (MPSCandleFlame01).
LIT, FLAME_ADDON = '_lit', 49
#: NiAVObject flags of a mesh's node, and the BSXFlags bit of a mesh with addon nodes.
NODE_FLAGS, HAS_ADDON = 0x0E, 0x10
#: Smaller flame sprites this near a hearth fire are part of it.
HEARTH_REACH = 100.0
#: MPOB kind and script of a burning object, whose light gives an intensity and a radius but no color.
TORCH_KIND, TORCH_SCRIPT = 4, 'TORCH'
TORCH_RGB, TORCH_INTENSITY = (255, 190, 125), 56
#: Share of full brightness each channel of a lamp color starts from, so no lamp is a pure hue.
LIFT = (0.45, 0.45, 0.3)
COLOR_STEP = 5
RADIUS_STEP = 32
#: Least radius, greatest radius, brightness and share of Redguard's range of a light.
INDOORS, OUTDOORS = (256, 1024, 1.6, 0.5), (192, 512, 1.3, 1 / 3)
#: LIGH flags: flicker, and a shadow cast all around.
FLICKER, SHADOW = 0x08, 0x800
#: A light this near a flame flickers with it; a hearth's also casts shadows.
FLAME_REACH = 150.0
#: An inn's six ambient directions (X+ X- Y+ Y- Z+ Z-) in the Bannered Mare's hues, brighter, and its image space.
INN = ('5C4F49005C4F49005C4F49005C4F4900483729007A716A00', '00036ED2')
INTERIORS = (('TAVERN', INN),)


# ----------------------------------------------------------------------------
# Flames
# ----------------------------------------------------------------------------

def burns(data, item) -> bool:
    """Whether a placed object is a candle that a light or a flame sprite beside it shows is lit."""
    if item.model.split('.')[0].upper() != CANDLE_MODEL:
        return False
    sprites = [p for p, bank, image in data.flats if (bank, image) == CANDLE]
    lights = [p for color, p, _ in data.lights if max(color) > 0] + [o.position for o in data.objects if o.light[1]]
    return any(math.dist(p, item.position) < reach
               for reach, points in ((CANDLE_LIT, lights), (CANDLE_SPRITE, sprites)) for p in points)


def lit_static(run, scene: str, palette: str) -> str:
    """The STAT of the burning candle: the candle's own mesh, to which `write_lit_candles` gives its flame; made once."""
    name = CANDLE_MODEL + LIT
    if (palette, name) not in run.statics:
        rel = run.stat_meshes[run.static_for(scene, palette, CANDLE_MODEL)]
        burning = rel.replace('.nif', f'{LIT}.nif')
        shutil.copyfile(run.meshes / rel.replace(chr(92), '/'), run.meshes / burning.replace(chr(92), '/'))
        run.statics[palette, name] = run.static_record(palette, name, burning)
    return run.statics[palette, name]


def is_lit_candle(rel: str) -> bool:
    """Whether a file is a burning candle's mesh, which is made from the plain one."""
    return Path(rel).name.lower() == f'{CANDLE_MODEL}{LIT}.nif'.lower()


def write_lit_candles(folder: Path) -> list:
    """Beside each candle mesh of the converted `folder`, the burning one: that mesh with a flame; the paths written.

    See: docs/commentary/tes4_export_redguard.md#relighting
    """
    meshes, made = Path(folder) / 'meshes' / 'redguard', []
    for rel in sorted(output_files.files_under(meshes, f'{CANDLE_MODEL.lower()}.nif')):
        path = meshes / rel.replace(chr(92), '/')
        burning = path.with_stem(path.stem + LIT)
        output_files.write_output(str(burning), with_flame(output_files.read_bytes(path)))
        made.append(burning.relative_to(folder).as_posix())
    return made


def with_flame(raw: bytes) -> bytes:
    """A candle's mesh with the node that Skyrim burns a candle flame at, on its wick."""
    data = read_nif(raw)
    root = data.roots[0]
    node = NifFormat.BSValueNode()
    node.name, node.flags, node.scale, node.value = b'AddOnNode%d' % FLAME_ADDON, NODE_FLAGS, 1.0, FLAME_ADDON
    node.rotation.set_identity()
    node.translation.z = CANDLE_TOP
    root.add_child(node)
    for extra in root.extra_data_list:
        if isinstance(extra, NifFormat.BSXFlags):
            extra.integer_data |= HAS_ADDON
    return nif_bytes(data)


def flame_points(data) -> list:
    """[((bank, image), where the flame's foot stands)] of a scene's fires, scene coordinates (y down)."""
    height = {kind: tall for kind, (tall, _) in FLAMES}
    sprites = [((bank, image), p) for p, bank, image in data.flats if (bank, image) in height]
    hearths = [p for kind, p in sprites if kind == HEARTH]
    out = [(kind, (p[0], p[1] + height[kind] / 2, p[2])) for kind, p in sprites
           if kind == HEARTH or not any(math.dist(p, h) < HEARTH_REACH for h in hearths)]
    wicks = [item.position for item in [*data.statics, *data.objects] if burns(data, item)]
    return out + [(CANDLE, (x, y - CANDLE_TOP, z)) for x, y, z in wicks]


def place_flames(run, scene: str, site) -> None:
    """Skyrim's flames at every fire of the scene but a candle's, which is part of its mesh."""
    looks = dict(FLAMES)
    for index, (kind, position) in enumerate(flame_points(run.library.scene(scene))):
        if kind == CANDLE:
            continue
        for part, (x, y, z, scale) in enumerate(looks[kind][1]):
            at = (position[0] + x, position[1] - z, position[2] + y)
            key = f'{scene}:flame:{index}' + (f':{part}' if part else '')
            run.out['REFR'].append((run.form_id(key), ref_lines(flame_base(run), site, at) + [f'XSCL.Scale={scale}']))


def flame_base(run) -> str:
    """The ACTI of a flame alone, made once."""
    base = run.form_id('acti:flame')
    if not any(form == base for form, _ in run.out['ACTI']):
        rel = run.write_mesh('effects' + chr(92) + 'flame.nif', bare_flame(get_asset_bytes(FIRE_MESH)))
        run.out['ACTI'].append((base, ['EditorID=RGFlame', f'Model.MODL={escape_value(rel)}']))
    return base


def bare_flame(raw: bytes) -> bytes:
    """Skyrim's fire without the coals it burns on: Redguard's fires stand on wood, coals and bowls of their own."""
    data = read_nif(raw)
    root = data.roots[0]
    root.set_children([child for child in root.children if child and FIRE_COALS not in child.name])
    return nif_bytes(data)


# ----------------------------------------------------------------------------
# Lights
# ----------------------------------------------------------------------------

def lamp_color(color: tuple):
    """A signed light's adding part as a lamp's color; None when it only darkens."""
    peak = max(color)
    if peak < COLOR_STEP:
        return None
    lifted = (255 * (low + (1 - low) * max(c, 0) / peak) for c, low in zip(color, LIFT))
    return tuple(min(round(c / COLOR_STEP) * COLOR_STEP, 255) for c in lifted)


def lamp_radius(reach: float, limits: tuple) -> int:
    """A radius in Skyrim held within `limits`, in steps."""
    return round(min(max(reach, limits[0]), limits[1]) / RADIUS_STEP) * RADIUS_STEP


def _flags(position: tuple, flames: list) -> int:
    """The LIGH flags of a light at `position`: flickering by a flame, shadowed by a hearth."""
    near = [kind for kind, where in flames if math.dist(where, position) < FLAME_REACH]
    return (FLICKER if near else 0) | (SHADOW if HEARTH in near else 0)


def place_lights(run, scene: str, site, lights: list) -> None:
    """Each (key, color, radius, position) light once, however often the scene repeats it, then its torches'."""
    limits = OUTDOORS if site.world else INDOORS
    data, seen = run.library.scene(scene), set()
    flames = flame_points(data)
    for key, color, reach, position in lights:
        rgb = lamp_color(tuple(color))
        same = (rgb, reach, tuple(position))
        if rgb and same not in seen:
            seen.add(same)
            base = run.light_for(rgb, lamp_radius(reach * limits[3], limits), limits[2], _flags(position, flames))
            run.out['REFR'].append((run.form_id(f'{key}:0'), ref_lines(base, site, position)))
    for index, item in enumerate(data.objects):
        if item.kind == TORCH_KIND and item.script.upper() == TORCH_SCRIPT and item.light[0] > 0:
            fade = round(limits[2] * min(item.light[0] / TORCH_INTENSITY, 1.5), 2)
            base = run.light_for(TORCH_RGB, lamp_radius(item.light[1], limits), fade, FLICKER)
            run.out['REFR'].append((run.form_id(f'{scene}:torch-light:{index}'), ref_lines(base, site, item.position)))


# ----------------------------------------------------------------------------
# Interiors
# ----------------------------------------------------------------------------

def interior_lines(scene: str) -> list:
    """An interior's directional ambient and image space keys; none for a scene that has no look."""
    look = dict(INTERIORS).get(scene)
    return [f'XCLL.AmbientCube={look[0]}', f'XCIM.ImageSpace=Skyrim:{look[1]}'] if look else []
