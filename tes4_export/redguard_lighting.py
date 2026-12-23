"""Redguard's flames, lamps and interior light, rebuilt for Skyrim's renderer.

Flame and light positions are Redguard's; the effects, image spaces and brightness are Skyrim's.
See: docs/commentary/tes4_export_redguard.md#relighting
"""

import math

from .redguard_world import ref_lines

#: Scenes lit this way; every other scene keeps the plain signed-light conversion.
RELIT = frozenset(('TAVERN', 'ISLAND'))
#: MPSF (bank, image) of a flame sprite: (Skyrim.esm effect, its scale, the sprite's height in units).
FLAMES = (
    ((352, 0), ('000CD823', 0.43, 44.5)),
    ((352, 1), ('000B9FAD', 1.0, 13.0)),
    ((494, 0), ('00033DA4', 0.9, 96.0)),
    ((72, 0), ('00033DA4', 0.46, 61.5)),
)
HEARTH = (494, 0)
CANDLE = (352, 1)
#: The candle model whose top (units above its origin) carries a flame, and how near a light shows it lit.
CANDLE_MODEL, CANDLE_TOP, CANDLE_LIT = 'CANDTOP1', 9.0, 64.0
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

def _candles(data) -> list:
    """The wick of each candle that a light shows is lit and no sprite already burns on."""
    sprites = [p for p, bank, image in data.flats if (bank, image) == CANDLE]
    lights = [p for color, p, _ in data.lights if max(color) > 0] + [o.position for o in data.objects if o.light[1]]
    found = []
    for item in [*data.statics, *data.objects]:
        if item.model.split('.')[0].upper() == CANDLE_MODEL:
            x, y, z = item.position
            if any(math.dist(p, item.position) < CANDLE_LIT for p in lights) \
                    and not any(math.dist(p, item.position) < CANDLE_LIT / 2 for p in sprites):
                found.append((x, y - CANDLE_TOP, z))
    return found


def flame_points(data) -> list:
    """[((bank, image), where the flame's foot stands)] of a scene's fires, scene coordinates (y down)."""
    height = {kind: look[2] for kind, look in FLAMES}
    sprites = [((bank, image), p) for p, bank, image in data.flats if (bank, image) in height]
    hearths = [p for kind, p in sprites if kind == HEARTH]
    out = [(kind, (p[0], p[1] + height[kind] / 2, p[2])) for kind, p in sprites
           if kind == HEARTH or not any(math.dist(p, h) < HEARTH_REACH for h in hearths)]
    return out + [(CANDLE, p) for p in _candles(data)]


def place_flames(run, scene: str, site) -> None:
    """Skyrim's fire effect at every flame of the scene."""
    looks = dict(FLAMES)
    for index, (kind, position) in enumerate(flame_points(run.library.scene(scene))):
        effect, scale, _ = looks[kind]
        run.out['REFR'].append((run.form_id(f'{scene}:flame:{index}'),
                                ref_lines(f'Skyrim:{effect}', site, position) + [f'XSCL.Scale={scale}']))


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
