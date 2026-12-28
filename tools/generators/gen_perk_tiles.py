"""What the Fallout trees of More Perks are drawn with: each perk its own Pip-Boy picture in a box, each link a wire.

Skyrim draws a perk as one star model and a link as one line model, each with a sequence per state (Locked, Unlock,
Unlocked, Own, Owned...) that the menu plays. The models here are those two with a tile and a wire beside the star
and the line, animated by the same sequences. Tile and wire are hidden: LegacyRuntime shows them on a Fallout tree,
and moves each tile's picture to its perk's cell of the atlas.

See: docs/plans/more_perks.md#tiles
"""

import functools
import io

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from asset_convert.nif.morphs import copy_block_fields, object_palette
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from asset_convert.texture.image_transcode import encode_dds
from asset_convert.ui.menu_art_fallout import TINTS, FalloutIcons, fallout_sources
from tes5_import.actors.perk_stars import STARS

#: Skyrim's star and line, and where ours and their textures ship, below `meshes` and `textures`.
VANILLA_STAR, VANILLA_LINE = 'meshes/interface/intperkstars01.nif', 'meshes/interface/intperkline01.nif'
FOLDER = 'interface/legacyperks'

#: Star -> the picture its PERK record names (ICON), below `interface/icons`; a DLC's keeps its own folder.
PICTURES = {
    'GunNut': 'pipboyimages/perks/perk_gun nut', 'RapidReload': 'pipboyimages/perks/perk_rapid_reload',
    'Cowboy': 'pipboyimages/perks/perk_cowboy', 'Finesse': 'pipboyimages/perks/perk_finesse',
    'HandLoader': 'pipboyimages/perks/perk_hand_loader',
    'NVDLC01AndStayBack': 'nvdlc01/interface/icons/nvdlc01perk_and_stay_back',
    'BetterCriticals': 'pipboyimages/perks/perk_better criticals',
    'SetLasersForFunPerk': 'pipboyimages/perks/perk_challenge', 'RunNGun': 'pipboyimages/perks/perk_run_n_gun',
    'VigilantRecycler': 'pipboyimages/perks/perk_vigilant_recycler',
    'LaserCommander': 'pipboyimages/perks/perk_laser_commander',
    'DemolitionExpert': 'pipboyimages/perks/perk_demolition expert', 'HeaveHo': 'stats/skills_throwing',
    'LightStep': 'pipboyimages/perks/perk_light step_mines', 'Pyromaniac': 'pipboyimages/perks/perk_pyromaniac',
    'HitTheDeck': 'pipboyimages/perks/perk_hit_the_deck',
    'DaddysBoy': 'pipboyimages/perks/perk_like father_like son',
    'Comprehension': 'pipboyimages/perks/perk_comprehension',
    'RoboticsExpert': 'pipboyimages/perks/perk_robotics expert', 'NerdRage': 'pipboyimages/perks/perk_nerd rage!',
    'Retention': 'pipboyimages/perks/perk_retention', 'ComputerWhiz': 'pipboyimages/perks/perk_l33t haxx0r',
    'NukaChemist': 'dlc03/interface/icons/perk_quantumchem',
    'FastMetabolism': 'pipboyimages/perks/perk_fast_metabolism', 'LeadBelly': 'pipboyimages/perks/perk_lead belly',
    'RadResistance': 'pipboyimages/perks/perk_rad resistance', 'LifeGiver': 'pipboyimages/perks/perk_life giver',
    'Cyborg': 'pipboyimages/perks/perk_cyborg', 'LivingAnatomy': 'pipboyimages/perks/perk_living_anatomy',
    'DLC03RadAbsorption': 'dlc03/interface/icons/perk_radabsorp',
    'LadyKiller': 'pipboyimages/perks/perk_lady_killer', 'BlackWidow': 'pipboyimages/perks/perk_black_widow',
    'ConfirmedBachelor': 'pipboyimages/perks/perk_confirmed_bachelor',
    'CherchezLaFemme': 'pipboyimages/perks/perk_cherchez_la_femme',
    'ChildAtHeart': 'pipboyimages/perks/perk_child at heart',
    'Entomologist': 'pipboyimages/perks/perk_entomologist', 'BloodyMess': 'pipboyimages/perks/perk_bloody_mess',
    'StrongBack': 'pipboyimages/perks/perk_strong back',
    'NVTerrifyingPresence': 'pipboyimages/perks/perk_terrifying_presence',
    'AnimalFriend': 'pipboyimages/perks/perk_animal friend',
    'NVDLC02HomeOnTheRange': 'nvdlc02/interface/icons/nvdlc02perk_home_on_the_range',
    'Lawbringer': 'pipboyimages/perks/perk_lawbringer',
    'ContractKiller': 'pipboyimages/perks/perk_contract killer',
    'AdamantiumSkeleton': 'pipboyimages/perks/perk_adamantium_skeleton',
    'RadChild': 'pipboyimages/perks/perk_rad_child',
    'NVDLC03ThemsGoodEatingPerk': 'nvdlc03/interface/icons/nvdlc03perk_thems_good_eating',
    'DLC03NuclearAnomaly': 'dlc03/interface/icons/perk_nuclear',
    'NVDLC04ThoughtYouForDeadPerk': 'nvdlc04/interface/icons/nvdlc04perk_thought_you_for_dead',
    'NVDLC04JustLuckyImAlivePerk': 'nvdlc04/interface/icons/nvdlc04perk_just_lucky_im_alive',
    'NVDLC04AintLikeThatNowPerk': 'nvdlc04/interface/icons/nvdlc04perk_aint_like_that_now',
    'ShotgunSurgeon': 'pipboyimages/perks/perk_shotgun_surgeon',
    'SplashDamage': 'pipboyimages/perks/perk_splash_damage', 'Meltdown': 'pipboyimages/perks/perk_meltdown',
    'ChemResistant': 'pipboyimages/perks/perk_chem_resistant',
    'TheProfessional': 'pipboyimages/perks/perk_the_professional',
    'NVDLC01JunkRounds': 'nvdlc01/interface/icons/nvdlc01perk_junk_rounds',
    'NVDLC02Grunt': 'nvdlc02/interface/icons/nvdlc02perk_grunt',
    'NVDLC02EyeForEye': 'nvdlc02/interface/icons/nvdlc02perk_eye_for_an_eye',
    'NVDLC04CertifiedTechPerk': 'nvdlc04/interface/icons/nvdlc04perk_certified_tech',
    'NVDLC05MadBomber': 'nvdlc05/interface/icons/nvdlc05perk_mad_bomber'}

#: Fallout 3's own picture for each New Vegas perk, for a player with no New Vegas to read the perk's from.
STAND_INS = {
    'RapidReload': 'pipboyimages/weapons/weapons_10mm_pistol', 'RunNGun': 'pipboyimages/perks/perk_silent running',
    'SetLasersForFunPerk': 'pipboyimages/weapons/weapons_laser_pistol',
    'VigilantRecycler': 'pipboyimages/items/items_energy_cell',
    'LaserCommander': 'pipboyimages/weapons/weapons_laser_rifle', 'HitTheDeck': 'pipboyimages/weapons/weapons_mine',
    'Retention': 'pipboyimages/items/items_skill_books', 'LivingAnatomy': 'stats/skills_medicine'}

#: The atlas is this many cells a side; a star's cell is its place among the Fallout stars, women's perks last.
ATLAS_SIDE, _CELL, _CELL_ART = 8, 256, 216
_SEXED = [star for star in STARS if star.woman[0]]
CELLS = {key: i for i, key in enumerate([star.key for star in STARS if star.skill != 'Unarmored']
                                        + [star.woman[0] for star in _SEXED])}

#: Phosphor green, as emissive color, and the near-black a bought perk's picture turns on its lit tile.
_GREEN = tuple(c / 255 for c in TINTS['green'])
_INK, _GLASS = (.004, .07, .03), (.004, .03, .014)

#: Half a tile's side and the skirt its glow adds, in the star model's units (the menu scales a star to 0.15).
_HALF, _GLOW = 7.8, 1.3

#: Half a wire's width, its length between two stars and how far behind the tiles it lies.
_WIRE_HALF, _WIRE_LENGTH, _WIRE_BEHIND = 2.4, 56.2, 3.0

#: The controlled variables of an effect shader.
_BRIGHTNESS, _ALPHA, _V_OFFSET = 0, 5, 8


# ---------------------------------------------------------------------------
#  The textures
# ---------------------------------------------------------------------------

def _white(alpha) -> Image.Image:
    """A white picture whose alpha is `alpha`, 0 to 1."""
    shape = np.asarray(alpha, float)
    rgba = np.full((*shape.shape, 4), 255, np.uint8)
    rgba[..., 3] = np.clip(shape * 255, 0, 255).round()
    return Image.fromarray(rgba, 'RGBA')


def _ink_of(icon: Image.Image) -> Image.Image:
    """A Pip-Boy picture as light alone, cropped to what is drawn and fitted to a cell."""
    pixels = np.asarray(icon.convert('RGBA'), float) / 255
    light = Image.fromarray((pixels[..., :3].max(axis=2) * pixels[..., 3] * 255).astype('uint8'))
    light = light.crop(light.point(lambda v: 255 * (v > 40)).getbbox() or (0, 0, *light.size))
    ratio = _CELL_ART / max(light.size)
    light = light.resize((max(1, round(light.width * ratio)), max(1, round(light.height * ratio))), Image.LANCZOS)
    cell = Image.new('L', (_CELL, _CELL))
    cell.paste(light, ((_CELL - light.width) // 2, (_CELL - light.height) // 2))
    return cell


def atlas(export_root: str) -> Image.Image:
    """Every Fallout perk's picture in its cell; a picture no install holds leaves its cell empty."""
    icons = FalloutIcons(fallout_sources(export_root))
    sheet = Image.new('L', (ATLAS_SIDE * _CELL,) * 2)
    for key, cell in CELLS.items():
        icon = icons.picture(PICTURES[key]) or (key in STAND_INS and icons.picture(STAND_INS[key]))
        if icon:
            sheet.paste(_ink_of(icon), (cell % ATLAS_SIDE * _CELL, cell // ATLAS_SIDE * _CELL))
    return _white(np.asarray(sheet, float) / 255)


def _box(size: int, width: int, blur: float) -> Image.Image:
    """A square outline `width` pixels thick inside a skirt of `_GLOW`, with a glow of `blur` pixels round it."""
    inset = round(size * (1 - 1 / _GLOW) / 2)
    line = Image.new('L', (size, size))
    ImageDraw.Draw(line).rectangle((inset, inset, size - 1 - inset, size - 1 - inset), outline=255, width=width)
    glow = np.asarray(line.filter(ImageFilter.GaussianBlur(blur)), float) / 255
    return _white(np.maximum(np.asarray(line, float) / 255, glow * 1.1))


def _lit(size: int) -> Image.Image:
    """A lit tile: solid, with faint scan lines, and its light spilling past the edge."""
    inset = round(size * (1 - 1 / _GLOW) / 2)
    solid = Image.new('L', (size, size))
    ImageDraw.Draw(solid).rectangle((inset, inset, size - 1 - inset, size - 1 - inset), fill=255)
    lines = np.where(np.arange(size) % 8 < 5, 1.0, .9)[:, None]
    glow = np.asarray(solid.filter(ImageFilter.GaussianBlur(inset * .45)), float) / 255 * .5
    return _white(np.maximum(np.asarray(solid, float) / 255 * lines, glow))


def _wire() -> Image.Image:
    """A wire twice over, of which one is shown: the upper half bare, the lower with a bright pulse on it."""
    y, x = np.mgrid[0:512, 0:32]
    core = np.exp(-((x - 15.5) / 2.6) ** 2)
    pulse = np.exp(-((y - 384) / 15.0) ** 2) * np.exp(-((x - 15.5) / 6.5) ** 2)
    return _white(np.clip(core * .5 + pulse, 0, 1))


@functools.lru_cache(maxsize=None)
def _textures(export_root: str) -> tuple:
    """Every texture, as ((path in the mod, bytes), ...). Drawn once per run."""
    art = {'tiles': atlas(export_root), 'tile_edge': _box(256, 5, 3), 'tile_frame': _box(256, 13, 9),
           'tile_lit': _lit(256), 'tile_glass': _white(np.ones((4, 4))), 'wire': _wire()}
    return tuple((f'textures/{FOLDER}/{name}.dds', encode_dds(image)) for name, image in art.items())


# ---------------------------------------------------------------------------
#  The shapes
# ---------------------------------------------------------------------------

def flat_square(half_x: float, bottom: float, top: float):
    """A flat rectangle facing +z, its picture upright."""
    data = NifFormat.NiTriShapeData()
    data.num_vertices, data.has_vertices, data.has_normals = 4, True, True
    data.vertices.update_size()
    data.normals.update_size()
    data.num_uv_sets, data.bs_num_uv_sets = 1, 1
    data.uv_sets.update_size()
    corners = ((-half_x, bottom, 0, 1), (half_x, bottom, 1, 1), (half_x, top, 1, 0), (-half_x, top, 0, 0))
    for vertex, normal, uv, (x, y, u, v) in zip(data.vertices, data.normals, data.uv_sets[0], corners):
        vertex.x, vertex.y, normal.z, uv.u, uv.v = x, y, 1.0, u, v
    data.set_triangles([(0, 1, 2), (0, 2, 3)])
    data.update_center_radius()
    return data


def texture_path(name: str) -> bytes:
    """A texture's path as a shape names it."""
    return chr(92).join(('textures', *FOLDER.split('/'), f'{name}.dds')).encode('ascii')


def glowing_shape(like, name: str, data, texture: str, color: tuple, alpha: float):
    """A shape `name` made as `like` is, blended over what is behind it, with a texture and light of its own."""
    shape = NifFormat.NiTriShape()
    copy_block_fields(like, shape)
    shape.name, shape.data, shape.scale, shape.controller = name.encode('ascii'), data, 1.0, None
    shader, blend = (type(block)() for block in like.bs_properties)
    copy_block_fields(like.bs_properties[0], shader)
    copy_block_fields(like.bs_properties[1], blend)
    blend.flags = 0x10ed
    shader.controller, shader.greyscale_texture, shader.source_texture = None, b'', texture_path(texture)
    flags = shader.shader_flags_1
    flags.slsf_1_vertex_alpha = flags.slsf_1_greyscale_to_palette_color = 0
    shader.shader_flags_2.slsf_2_vertex_colors = 0
    light = shader.emissive_color
    light.r, light.g, light.b, light.a = *color, alpha
    shader.emissive_multiple = 1.0
    shape.bs_properties[0], shape.bs_properties[1] = shader, blend
    return shape


def _node(name: str, children: list, hidden: bool = False):
    """A plain node."""
    node = NifFormat.NiNode()
    node.name, node.flags, node.scale = name.encode('ascii'), 0x8e | hidden, 1.0
    node.set_children(children)
    return node


# ---------------------------------------------------------------------------
#  The animations
# ---------------------------------------------------------------------------

class _Animator:
    """Adds shapes' and nodes' tracks to a vanilla model's own sequences."""

    def __init__(self, root):
        """Index the sequences and one track of each kind to copy."""
        self.sequences = {bytes(s.name).decode('ascii'): s for s in root.controller.controller_sequences}
        self.like = {}
        for sequence in self.sequences.values():
            for track in sequence.controlled_blocks:
                self.like.setdefault(type(track.controller).__name__, track)
        self.controllers = {}

    def _controller(self, shape, kind: str, variable: int):
        """The controller of `variable` on `shape`'s shader, chained on when new."""
        key = (bytes(shape.name), kind, variable)
        if key not in self.controllers:
            like = self.like[kind].controller
            made, blend = type(like)(), type(like.interpolator)()
            copy_block_fields(like, made)
            copy_block_fields(like.interpolator, blend)
            shader = shape.bs_properties[0]
            made.interpolator, made.target, made.next_controller = blend, shader, shader.controller
            if kind.endswith('FloatController'):
                made.type_of_controlled_variable = variable
            shader.controller = made
            self.controllers[key] = made
        return self.controllers[key]

    def _track(self, sequence, like, name: bytes, controller, interpolator, variable: int = None) -> None:
        """One more controlled block of `sequence`; the engine finds its controller by the number of its `variable`."""
        sequence.num_controlled_blocks += 1
        sequence.controlled_blocks.update_size()
        track = sequence.controlled_blocks[sequence.num_controlled_blocks - 1]
        for member in track._get_names():
            setattr(track, member, getattr(like, member))
        track.node_name, track.controller, track.interpolator = name, controller, interpolator
        if variable is not None:
            track.variable_1 = str(variable).encode('ascii')

    def number(self, shape, variable: int, state: str, keys: tuple) -> None:
        """`variable` of `shape` follows `keys` (time, value) while `state` plays."""
        data = NifFormat.NiFloatData()
        _fill(data.data, keys)
        interpolator = NifFormat.NiFloatInterpolator()
        interpolator.float_value, interpolator.data = keys[0][1], data
        kind = 'BSEffectShaderPropertyFloatController'
        self._track(self.sequences[state], self.like[kind], bytes(shape.name), self._controller(shape, kind, variable),
                    interpolator, variable)

    def color(self, shape, state: str, keys: tuple) -> None:
        """The light of `shape` follows `keys` (time, color) while `state` plays."""
        data = NifFormat.NiPosData()
        _fill(data.data, keys)
        interpolator = NifFormat.NiPoint3Interpolator()
        point = interpolator.point_3_value
        (point.x, point.y, point.z), interpolator.data = keys[0][1], data
        kind = 'BSEffectShaderPropertyColorController'
        self._track(self.sequences[state], self.like[kind], bytes(shape.name), self._controller(shape, kind, 0),
                    interpolator)

    def size(self, node, state: str, keys: tuple) -> None:
        """The scale of `node` follows `keys` while `state` plays."""
        like = self.like['NiMultiTargetTransformController']
        data = NifFormat.NiTransformData()
        _fill(data.scales, keys)
        interpolator = NifFormat.NiTransformInterpolator()
        copy_block_fields(like.interpolator, interpolator)
        interpolator.data = data
        targets = like.controller.extra_targets
        if not any(target is node for target in targets):
            targets[next(i for i, target in enumerate(targets) if target is None)] = node
        self._track(self.sequences[state], like, bytes(node.name), like.controller, interpolator)


def _fill(group, keys: tuple) -> None:
    """A key group of linear `keys` (time, number or triple)."""
    group.num_keys, group.interpolation = len(keys), 1
    group.keys.update_size()
    for key, (time, value) in zip(group.keys, keys):
        key.time = time
        if isinstance(value, tuple):
            key.value.x, key.value.y, key.value.z = value
        else:
            key.value = value


def _dim(share: float) -> tuple:
    """Phosphor green at `share` of its light."""
    return tuple(c * share for c in _GREEN)


#: A tile's outline's and picture's light by state, an open tile's breath and a bought one's flicker.
_LOCKED, _OPEN, _LIT = (_dim(.30), _dim(.34)), (_dim(.85), _dim(.95)), (_GREEN, _INK)
_BREATH = ((0, 1.0), (1.65, .78), (3.3, 1.0))
_FLICKER = ((0, .96), (.9, .97), (.95, .88), (1.0, .97), (2.2, .95), (2.26, .90), (2.32, .97), (3.3, .96))


def _animate_tile(motion: _Animator, node, edge, picture, lit) -> None:
    """The tile's part of every star sequence: dim, waking up, breathing, flashing lit as it is bought, then lit."""
    steady = {'Locked': (*_LOCKED, 0.0, 3.3), 'Unlocked': (*_OPEN, 0.0, 3.3), 'Owned': (*_LIT, .96, 3.3)}
    steady |= {state: (*_LIT, .96, 4.9) for state in ('Select', 'Selected', 'Deselect')}
    for state, (outline, drawn, light, end) in steady.items():
        motion.color(edge, state, ((0, outline), (end, outline)))
        motion.color(picture, state, ((0, drawn), (end, drawn)))
        motion.number(picture, _BRIGHTNESS, state, _BREATH if state == 'Unlocked' else ((0, 1.0), (end, 1.0)))
        motion.number(lit, _ALPHA, state, _FLICKER if state == 'Owned' else ((0, light), (end, light)))
        motion.size(node, state, ((0, 1.0), (end, 1.0)))
    motion.color(edge, 'Unlock', ((0, _LOCKED[0]), (.3, _GREEN), (.67, _OPEN[0])))
    motion.color(picture, 'Unlock', ((0, _LOCKED[1]), (.3, _GREEN), (.67, _OPEN[1])))
    motion.number(picture, _BRIGHTNESS, 'Unlock', ((0, 1.0), (.3, 1.6), (.67, 1.0)))
    motion.number(lit, _ALPHA, 'Unlock', ((0, 0.0), (.67, 0.0)))
    motion.size(node, 'Unlock', ((0, 1.0), (.25, 1.12), (.67, 1.0)))
    motion.color(edge, 'Own', ((0, _OPEN[0]), (.1, _GREEN), (.67, _GREEN)))
    motion.color(picture, 'Own', ((0, _OPEN[1]), (.1, _INK), (.16, _OPEN[1]), (.26, _OPEN[1]), (.32, _INK), (.67, _INK)))
    motion.number(picture, _BRIGHTNESS, 'Own', ((0, 1.0), (.67, 1.0)))
    motion.number(lit, _ALPHA, 'Own', ((0, 0.0), (.1, 1.0), (.16, .1), (.26, .1), (.32, 1.0), (.67, .96)))
    motion.size(node, 'Own', ((0, 1.0), (.2, 1.18), (.42, .97), (.67, 1.0)))


#: A wire's (transparency, pulse place) at the start and end of each line sequence, and its length in seconds.
_DARK, _LIVE, _REST = .45, .95, 0.0
_WIRES = {'Locked': (_DARK, _DARK, _REST, _REST, 1.63), 'LockedFadeOut': (_DARK, .2, _REST, _REST, .67),
          'LockedFadeIn': (.2, _DARK, _REST, _REST, .67), 'Unlock': (_DARK, _LIVE, .2, .8, .83),
          'Unlocked': (_LIVE, _LIVE, .2, .8, 1.63), 'UnlockedFadeOut': (_LIVE, .4, .2, .45, .67),
          'UnlockedFadeIn': (.4, _LIVE, .55, .8, .67)}


def _animate_wire(motion: _Animator, wire) -> None:
    """The wire's part of every line sequence: dim and still while locked, a pulse running up it once open."""
    for state, (first, last, start, stop, end) in _WIRES.items():
        motion.number(wire, _ALPHA, state, ((0, first), (end, last)))
        motion.number(wire, _V_OFFSET, state, ((0, start), (end, stop)))


# ---------------------------------------------------------------------------
#  The models
# ---------------------------------------------------------------------------

def _finished(data) -> bytes:
    """The model's bytes, its palette listing what was added."""
    root = data.roots[0]
    root.controller.object_palette = object_palette([b for b in root.tree() if isinstance(b, NifFormat.NiAVObject)])
    out = io.BytesIO()
    data.write(out)
    return out.getvalue()


def star_model(vanilla: bytes) -> bytes:
    """Skyrim's star with a hidden tile beside it: glass, light, outline, picture and the frame of the one selected.

    `TileSize` is the runtime's to scale, `Tile` the sequences'; the frame has no track, so the runtime lights it.
    """
    data = read_nif(vanilla)
    facing = data.roots[0].children[0]
    like = facing.children[0].children[0]
    square, skirt = flat_square(_HALF, -_HALF, _HALF), flat_square(*(side * _HALF * _GLOW for side in (1, -1, 1)))
    glass = glowing_shape(like, 'TileGlass:0', square, 'tile_glass', _GLASS, .94)
    glass.bs_properties[0].shader_flags_2.slsf_2_z_buffer_write = 1
    lit = glowing_shape(like, 'TileLit:0', skirt, 'tile_lit', _GREEN, 0.0)
    edge = glowing_shape(like, 'TileEdge:0', skirt, 'tile_edge', _LOCKED[0], 1.0)
    picture = glowing_shape(like, 'TilePicture:0', square, 'tiles', _LOCKED[1], 1.0)
    frame = glowing_shape(like, 'TileFrame:0', skirt, 'tile_frame', _GREEN, 0.0)
    scale = picture.bs_properties[0].uv_scale
    scale.u = scale.v = 1 / ATLAS_SIDE
    layers = [glass, lit, edge, picture, frame]
    for depth, layer in enumerate(layers):
        layer.translation.z = depth * .4
    tile = _node('Tile', layers)
    _animate_tile(_Animator(data.roots[0]), tile, edge, picture, lit)
    facing.set_children([*facing.children, _node('TileSize', [tile], hidden=True)])
    return _finished(data)


def line_model(vanilla: bytes) -> bytes:
    """Skyrim's line with a hidden wire beside it, on the side away from the camera so tiles cover its ends."""
    data = read_nif(vanilla)
    facing = data.roots[0].children[0]
    wire = glowing_shape(facing.children[0], 'Wire:0', flat_square(_WIRE_HALF, 0.0, _WIRE_LENGTH), 'wire', _GREEN, _DARK)
    wire.translation.x = wire.translation.y = 0.0
    wire.translation.z = -_WIRE_BEHIND
    wire.flags |= 1
    wire.bs_properties[0].uv_scale.v = .5
    _animate_wire(_Animator(data.roots[0]), wire)
    facing.set_children([*facing.children, wire])
    return _finished(data)


def tile_files(export_root: str) -> list:
    """The two models and their textures, as `[(path in the mod, bytes)]`."""
    return [(f'meshes/{FOLDER}/star.nif', star_model(get_asset_bytes(VANILLA_STAR))),
            (f'meshes/{FOLDER}/line.nif', line_model(get_asset_bytes(VANILLA_LINE))), *_textures(export_root)]


def cell_rows(menus: dict) -> list:
    """`cells.<menu>.<tree>=`: the atlas cells of a Fallout tree's perks, in the menu's order; `sexed.<star>=` a man's
    and a woman's name of a perk, and their cells."""
    sexed = [f'sexed.{star.key.lower()}={star.name}|{star.woman[1]}|{CELLS[star.key]}|'
             f'{CELLS[star.woman[0] or star.key]}' for star in STARS if star.woman[1]]
    return sexed + [f'cells.{menu.lower()}.{tree}=' + ','.join(str(CELLS[node]) for node in nodes)
            for menu, trees in menus.items() for tree, nodes in enumerate(trees) if nodes[0] in CELLS]
