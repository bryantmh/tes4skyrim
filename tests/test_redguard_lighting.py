"""Redguard's flames and lamps, and weathers built from a Skyrim record."""

from types import SimpleNamespace

from tes4_export.redguard_lighting import CANDLE, HEARTH, INDOORS, flame_points, lamp_color, lamp_radius
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.render_shapes import nif_bytes
from asset_convert.nif.sse_nif import read_nif
from tes4_export.redguard_lighting import CANDLE_TOP, FLAME_ADDON, HAS_ADDON, bare_flame, with_flame
from tes4_export.redguard_weather import PARTS, WEATHERS, look_lines
from tes5_import.record_types.weather_template import recolor


def _thing(model='', position=(0, 0, 0), light=(0, 0, 0, 0, 0)):
    """A placed object with only the fields the lighting reads."""
    return SimpleNamespace(model=model, position=position, light=light)


def _scene(flats=(), objects=(), lights=()):
    """A scene holding sprites, objects and lights."""
    return SimpleNamespace(flats=list(flats), objects=list(objects), statics=[], lights=list(lights))


def test_lamp_color_is_never_a_pure_hue():
    """A saturated orange keeps its order of channels but gains green and blue; a darkening light is dropped."""
    red, green, blue = lamp_color((255, 120, 0))
    assert red == 255 and 150 < green < 200 and 60 < blue < 100
    assert lamp_color((-83, -255, -255)) is None


def test_lamp_radius_stays_in_limits():
    """Short and far lights stop at the limits, on a step of 32."""
    assert lamp_radius(10, INDOORS) == 256
    assert lamp_radius(5000, INDOORS) == 1024


def test_hearth_takes_in_its_small_flames():
    """The tavern's two flame sprites inside the hearth fire do not burn a second time."""
    found = flame_points(_scene([((1816, -144, 2869), 494, 0), ((1820, -113, 2838), 352, 0)]))
    assert found == [(HEARTH, (1816, -96.0, 2869))]


def test_candle_burns_only_where_a_light_shows_it():
    """A candle with a light on it gets a flame at its wick; one without stays out."""
    candle = _thing('CANDTOP1.', (2074, -87, 2443))
    light = _thing(position=(2075, -122, 2446), light=(0, 1500, 255, 120, 0))
    assert flame_points(_scene(objects=[candle, light])) == [(CANDLE, (2074, -96.0, 2443))]
    assert flame_points(_scene(objects=[candle])) == []


def test_candle_by_a_flame_sprite_burns_once():
    """A sprite on a candle's wick lights it, and its flame is the mesh's alone."""
    candle = _thing('CANDTOP1.', (2189, -72, 2334))
    assert flame_points(_scene(flats=[((2189, -88, 2334), *CANDLE)], objects=[candle])) == [(CANDLE, (2189, -81.0, 2334))]


def test_a_flame_leaves_skyrims_coals_behind():
    """Only the coal bed goes from Skyrim's fire; its flames stay."""
    root = NifFormat.BSFadeNode()
    flames, coals = NifFormat.NiNode(), NifFormat.NiNode()
    flames.name, coals.name = b'OrderedRenderingNode', b'L2_CoalsBase03'
    root.set_children([flames, coals])
    data = NifFormat.Data(version=0x14020007, user_version=12, user_version_2=83)
    data.roots = [root]
    left = read_nif(bare_flame(nif_bytes(data))).roots[0].children
    assert [child.name for child in left] == [b'OrderedRenderingNode']


def test_with_flame_adds_only_the_flame_node():
    """The burning candle is the candle's own mesh and one addon node at its wick."""
    root, flags = NifFormat.BSFadeNode(), NifFormat.BSXFlags()
    flags.name, flags.integer_data = b'BSX', 131
    root.num_extra_data_list = 1
    root.extra_data_list.update_size()
    root.extra_data_list[0] = flags
    data = NifFormat.Data(version=0x14020007, user_version=12, user_version_2=83)
    data.roots = [root]
    burning = read_nif(with_flame(nif_bytes(data))).roots[0]
    node, = burning.children
    assert (node.name, node.value, node.translation.z) == (b'AddOnNode49', FLAME_ADDON, CANDLE_TOP)
    assert burning.extra_data_list[0].integer_data == 131 | HAS_ADDON


def test_recolor_moves_hue_and_keeps_brightness():
    """A gray sky turned toward blue keeps its luminance to within rounding."""
    red, green, blue = recolor((100, 100, 100), (40, 80, 240))
    assert blue > green > red
    assert abs(0.299 * red + 0.587 * green + 0.114 * blue - 100) < 2


def test_every_weather_colors_every_part_and_chances_fill_a_hundred():
    """Each weather names all eight parts at all four times in 0..255, and the climate's chances add up."""
    assert sum(w[3] for w in WEATHERS) == 100
    for _, _, _, _, day, share, _ in WEATHERS:
        lines = look_lines(day, share)
        assert len(lines) == 4 * len(PARTS)
        assert all(0 <= int(v) <= 255 for line in lines for v in line.split('=')[1].split(','))
