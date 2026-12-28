"""The skies of the More Perks menus: Skyrim's own perk sky with a telescope's nebula, or a Pip-Boy's glass, or both.

The camera's flight in and out of a tree lives in the sky's own animations, so each sky here is Skyrim's
`intperkskydome.nif` with its points and constellation pictures laid out for fewer trees.

See: docs/plans/more_perks.md#domes
"""

import functools
import io
import math

import numpy as np
from PIL import Image

from asset_convert.nif.morphs import object_palette
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from asset_convert.texture.image_transcode import encode_dds
from asset_convert.ui.menu_art_fallout import TINTS, FalloutIcons, fallout_sources
from asset_convert.ui.more_perks_art import sky, steed
from tes5_import.actors.perk_stars import WASTELANDER
from tools.generators.gen_perk_tiles import FOLDER, flat_square, glowing_shape, texture_path, tile_files

#: Skyrim's sky.
VANILLA_DOME = 'meshes/interface/intperkskydome.nif'

#: Skyrim's trees stand this far out and 20 degrees apart; the camera takes the point 20 degrees over as its right.
_POINT_RADIUS, _POINT_Z, _NEXT_DEGREES = 99.3, -0.1, 20.0

#: A picture's distance, the height of its center and its width in the sky, as Skyrim's vampire picture stands.
_PICTURE_RADIUS, _PICTURE_Z, _PICTURE_WIDTH = 91.9, 15.4, 33.75

#: The nebula shape that carries our panorama, and those hidden behind it.
_PANORAMA = b'Panarama'
_HIDDEN = (b'Panarama02', b'Panarama04', b'Panarama05', b'WizFillerGas01', b'WizFillerGas02', b'FillerGas',
           b'WizHaloStreaks', b'WarGas:1')

#: Skill -> Fallout's own picture of it.
_FALLOUT_PICTURES = {'Guns': 'stats/skills_small_guns', 'EnergyWeapons': 'stats/skills_energy_weapons',
                     'Explosives': 'stats/skills_explosives', 'Science': 'stats/skills_science',
                     'Medicine': 'stats/skills_medicine', WASTELANDER: 'pipboyimages/perks/perk_explorer'}

#: The shapes of the starry sky.
_STARRY = (_PANORAMA, b'StarsBackground:0', b'StarsNear', b'SingleStars')

#: The glass: its distance, the elevations it spans, its columns and rows, and its light over Pip-Boy green.
_GLASS_RADIUS, _GLASS_SPAN, _GLASS_MESH, _GLASS_LIGHT = 3400.0, (-70.0, 80.0), (96, 24), (.13, .21, .18)

#: The sheet before the glass: how far beyond the ring's middle it hangs, its half height, and its scan lines.
_SHEET_BEYOND, _SHEET_HALF, _SCAN_LINES = 3000.0, 6000.0, 1130

#: How much nearer than drawn the glass and its sheets stand: a room's clip distance hides what is beyond it.
_NEARER = 0.2

#: Half the width and height of the part of that sheet the menu's camera sees.
_SEEN = (2680.0, 1510.0)

#: How Skyrim's own stars face the camera: upright.
_FACE_CAMERA = 2

#: A Fallout skill's own picture on that sheet, which stands for its tree beside the chosen one: height, half its side.
_SIGN_Y, _SIGN_HALF = -100.0, 290.0

_PANORAMA_SIZE, _PICTURE_SIZE = (4096, 1024), (1024, 1024)


# ---------------------------------------------------------------------------
#  The textures
# ---------------------------------------------------------------------------

def telescope_panorama() -> Image.Image:
    """The telescope's picture and its mirror image, so the sky meets itself all the way round."""
    half = sky().resize((_PANORAMA_SIZE[0] // 2, _PANORAMA_SIZE[1]), Image.LANCZOS)
    whole = Image.new('RGBA', _PANORAMA_SIZE)
    whole.paste(half, (0, 0))
    whole.paste(half.transpose(Image.FLIP_LEFT_RIGHT), (half.width, 0))
    return whole


def glass_shade() -> Image.Image:
    """The dark that gathers toward the corners of a screen, over a sheet `_SHEET_HALF` units to each side."""
    y, x = np.mgrid[0:256, 0:512]
    across, up = ((x + .5) / 256 - 1) * 2 * _SHEET_HALF / _SEEN[0], ((y + .5) / 128 - 1) * _SHEET_HALF / _SEEN[1]
    dark = 1 - np.exp(-(across ** 2 + up ** 2) * .55)
    black = np.zeros((256, 512))
    return Image.fromarray((np.dstack([black, black, black, dark * .8]) * 255).round().astype('uint8'), 'RGBA')


def scan_line() -> Image.Image:
    """One dark scan line of the glass, to be repeated up it."""
    shade = np.tile(np.array([0, 0, 0, 40, 70, 70, 40, 0], np.uint8)[:, None], (1, 8))
    return Image.fromarray(np.dstack([np.zeros((8, 8, 3), np.uint8), shade]), 'RGBA')


def _centered(image: Image.Image, share: float, strength: float) -> Image.Image:
    """`image` drawn at `share` of an empty picture's width, in its middle, its alpha times `strength`."""
    size = round(_PICTURE_SIZE[0] * share)
    drawn = image.resize((size, round(size * image.height / image.width)), Image.LANCZOS)
    drawn.putalpha(drawn.getchannel('A').point(lambda v: round(v * strength)))
    whole = Image.new('RGBA', _PICTURE_SIZE)
    whole.paste(drawn, ((whole.width - drawn.width) // 2, (whole.height - drawn.height) // 2))
    return whole


def tree_picture(skill: str, export_root: str) -> Image.Image:
    """What stands behind a skill's tree: Oblivion's Steed, or Fallout's own picture of the skill, else nothing."""
    if skill not in _FALLOUT_PICTURES:
        return _centered(steed(), 1.0, 1.0)
    icon = FalloutIcons(fallout_sources(export_root), TINTS['green']).picture(_FALLOUT_PICTURES[skill])
    return _centered(icon, 1.0, 1.0) if icon else Image.new('RGBA', _PICTURE_SIZE)


def _around(trees: int) -> tuple:
    """The angle of each of `trees` trees, in degrees clockwise from the first."""
    return tuple(360 * i / trees for i in range(trees))


@functools.lru_cache(maxsize=None)
def _textures(export_root: str) -> tuple:
    """Every texture of the skies, as ((path in the mod, bytes), ...). Drawn once per run."""
    art = {'telescope': telescope_panorama(), 'none': Image.new('RGBA', (4, 4)), 'scan_line': scan_line(),
           'glass': Image.new('RGBA', (4, 4), 'white'), 'glass_shade': glass_shade(),
           **{skill.lower(): tree_picture(skill, export_root) for skill in ('Unarmored', *_FALLOUT_PICTURES)}}
    return tuple((f'textures/{FOLDER}/{name}.dds', encode_dds(image)) for name, image in art.items())


# ---------------------------------------------------------------------------
#  The sky's shapes
# ---------------------------------------------------------------------------

def _point(index: int, angle: float):
    """`Point<index>`: where a tree's stars are hung, `angle` radians clockwise from the first."""
    node = NifFormat.NiNode()
    node.name, node.flags, node.scale = b'Point%02d' % index, 0xe, 1.0
    c, s = math.cos(angle), math.sin(angle)
    node.translation.x, node.translation.y, node.translation.z = _POINT_RADIUS * s, _POINT_RADIUS * c, _POINT_Z
    turn = node.rotation
    turn.m_11, turn.m_12, turn.m_21, turn.m_22, turn.m_33 = c, -s, s, c, 1.0
    return node


def _flat_picture(angle: float):
    """The square a tree's picture is painted on, facing the camera from `angle`."""
    c, s, half = math.cos(angle), math.sin(angle), _PICTURE_WIDTH / 2
    corners = [(side * half, up * half, (side + 1) / 2, (1 - up) / 2) for side, up in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    points = [(_PICTURE_RADIUS * s + a * c, _PICTURE_RADIUS * c - a * s, _PICTURE_Z + up, u, v) for a, up, u, v in corners]
    return _mesh(points, [(0, 1, 2), (0, 2, 3)])


def _mesh(points: list, triangles: list):
    """A mesh of (x, y, z, u, v) points."""
    data = NifFormat.NiTriShapeData()
    data.num_vertices, data.has_vertices = len(points), True
    data.vertices.update_size()
    data.num_uv_sets, data.bs_num_uv_sets = 1, 1
    data.uv_sets.update_size()
    for vertex, uv, point in zip(data.vertices, data.uv_sets[0], points):
        vertex.x, vertex.y, vertex.z, uv.u, uv.v = point
    data.set_triangles(triangles)
    data.update_center_radius()
    return data


def _glass_mesh():
    """A smooth band of a sphere round the camera, its picture once around."""
    (columns, rows), radius = _GLASS_MESH, _GLASS_RADIUS
    points = []
    for row in range(rows + 1):
        up = math.radians(_GLASS_SPAN[1] - (_GLASS_SPAN[1] - _GLASS_SPAN[0]) * row / rows)
        for column in range(columns + 1):
            turn = 2 * math.pi * column / columns
            points.append((radius * math.cos(up) * math.sin(turn), radius * math.cos(up) * math.cos(turn),
                           radius * math.sin(up), column / columns, row / rows))
    first = [row * (columns + 1) + column for row in range(rows) for column in range(columns)]
    return _mesh(points, [corner for i in first for corner in
                          ((i, i + columns + 1, i + 1), (i + 1, i + columns + 1, i + columns + 2))])


def _repicture(shape, angle: float, texture: bytes) -> None:
    """Make one of Skyrim's constellation pictures ours, at `angle`."""
    _upright(shape)
    shape.data = _flat_picture(angle)
    shader = shape.bs_properties[0]
    shader.source_texture = texture
    shader.shader_flags_2.slsf_2_vertex_colors, shader.shader_flags_2.slsf_2_double_sided = 0, 1


def _repaint(shape, texture: bytes) -> None:
    """Give the nebula our panorama, in its own colors."""
    shader = shape.bs_properties[0]
    shader.source_texture, shader.greyscale_texture = texture, b''
    shader.shader_flags_1.slsf_1_greyscale_to_palette_color = 0
    shader.shader_flags_1.slsf_1_greyscale_to_palette_alpha = 0
    shader.uv_offset.v = 0.0


def _name(block) -> bytes:
    """A block's name, empty for one without."""
    return bytes(getattr(block, 'name', b''))


def _set_sky(blocks: list, skills: tuple) -> None:
    """The telescope's sky for Unarmored, a Pip-Boy's glass for Fallout's skills, or one fading into the other."""
    fallout = any(skill in _FALLOUT_PICTURES for skill in skills)
    for block in blocks:
        if _name(block) in _HIDDEN or ('Unarmored' not in skills and _name(block).startswith(_STARRY)):
            block.flags |= 1
        elif _name(block) == _PANORAMA:
            _repaint(block, texture_path('telescope'))
    if fallout:
        layers = next(b for b in blocks if _name(b) == b'OrderedRenderingNode')
        like = next(b for b in blocks if _name(b) == _PANORAMA)
        layers.set_children([*layers.children, *_glass(like, skills)])


def _glass(like, skills: tuple) -> list:
    """The glass round the camera, and its shade, signs and scan lines on flat sheets that always face the camera.

    Over an open sky it all starts clear: the runtime lights it as the ring turns to a Fallout tree.
    """
    lit = 0.0 if 'Unarmored' in skills else 1.0
    light = tuple(share * c / 255 for share, c in zip(_GLASS_LIGHT, TINTS['green']))
    glass = glowing_shape(like, 'Glass', _glass_mesh(), 'glass', light, lit)
    sheets = [glowing_shape(like, name, flat_square(2 * _SHEET_HALF, -_SHEET_HALF, _SHEET_HALF), texture,
                            (1.0, 1.0, 1.0), lit)
              for name, texture in (('GlassShade', 'glass_shade'), ('GlassLines', 'scan_line'))]
    signs = _signs(like, skills)
    for uv in sheets[1].data.uv_sets[0]:
        uv.v *= _SCAN_LINES
    for shape, beyond in ((glass, 0.0), *((sheet, -_SHEET_BEYOND) for sheet in (*sheets, *signs))):
        _upright(shape)
        shape.translation.z = beyond
        shape.flags &= ~1
        shape.bs_properties[0].shader_flags_1.slsf_1_z_buffer_test = 0
    facing = NifFormat.NiBillboardNode()
    facing.name, facing.flags, facing.scale, facing.billboard_mode = b'GlassFacing', 0x8e, _NEARER, _FACE_CAMERA
    facing.set_children([sheets[0], *signs, sheets[1]])
    glass.scale = _NEARER
    return [glass, facing]


def _upright(shape) -> None:
    """Undo a shape's own place and turn."""
    shape.scale = 1.0
    shape.translation.x = shape.translation.y = shape.translation.z = 0.0
    turn = shape.rotation
    turn.m_11, turn.m_12, turn.m_13 = 1.0, 0.0, 0.0
    turn.m_21, turn.m_22, turn.m_23 = 0.0, 1.0, 0.0
    turn.m_31, turn.m_32, turn.m_33 = 0.0, 0.0, 1.0


def _signs(like, skills: tuple) -> list:
    """Each Fallout skill's picture, `Sign<tree>`, unlit: the runtime hangs it over its name beside the chosen tree."""
    square = [flat_square(_SIGN_HALF, _SIGN_Y - _SIGN_HALF, _SIGN_Y + _SIGN_HALF) for _ in skills]
    return [glowing_shape(like, f'Sign{i:02d}', square[i], skill.lower(), (1.0, 1.0, 1.0), 0.0)
            for i, skill in enumerate(skills) if skill in _FALLOUT_PICTURES]


def dome(vanilla: bytes, skills: tuple) -> bytes:
    """Skyrim's perk sky for `skills`, a tree each at even angles; the camera's right point follows the trees'."""
    data = read_nif(vanilla)
    blocks = list(data.roots[0].tree())
    held = next(b for b in blocks if any(c and _name(c) == b'Point00' for c in getattr(b, 'children', ())))
    pictures = {_name(c): c for c in held.children if c and _name(c).startswith(b'cImage')}
    _set_sky(blocks, skills)
    angles = [math.radians(turn) for turn in _around(len(skills))]
    kept = [c for c in held.children if c and not _name(c).startswith((b'Point', b'cImage'))]
    for i, angle in enumerate(angles):
        kept.append(pictures[b'cImage%02d' % i])
        _repicture(kept[-1], angle, texture_path('unarmored' if skills[i:i + 1] == ('Unarmored',) else 'none'))
    held.set_children(kept + [_point(i, angle) for i, angle in enumerate([*angles, math.radians(_NEXT_DEGREES)])])
    data.roots[0].controller.object_palette = object_palette(
        [b for b in data.roots[0].tree() if isinstance(b, NifFormat.NiAVObject)])
    out = io.BytesIO()
    data.write(out)
    return out.getvalue()


# ---------------------------------------------------------------------------
#  The files
# ---------------------------------------------------------------------------

def dome_path(menu: str) -> str:
    """The sky of `menu`, below `meshes`."""
    return f'{FOLDER}/{menu.lower()}.nif'


def dome_files(menus: dict, export_root: str) -> list:
    """Each menu's sky ({menu: its skills}), the tiles and every texture, as `[(path in the mod, bytes)]`."""
    vanilla = get_asset_bytes(VANILLA_DOME)
    skies = [(f'meshes/{dome_path(menu)}', dome(vanilla, skills)) for menu, skills in menus.items()]
    return skies + tile_files(export_root) + list(_textures(export_root))
