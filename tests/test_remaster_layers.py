"""Layered remaster materials: reading their coats, and painting them on a page of the mesh's own."""
import struct
from dataclasses import replace

import numpy as np
import pytest

from asset_convert.remaster import bake, layers


def _settings(numbers=None, textures=None, switches=None):
    """Settings the shaders read, at their defaults."""
    return layers.Settings({}, switches or {}, (numbers or {}, textures or {}))


def test_blend_k_puts_layer_k_plus_1_on_through_the_last_mask():
    """Wood, then metal through red, then dirt through green of the same sheet; the debug layer paints nothing."""
    blend, layer = layers.BLEND, layers.LAYER
    numbers = {('Blend_Mask_Power', blend, 1): (1.0,), ('Channel', blend, 1): (1.0, 0.0, 0.0, 0.0),
               ('Dirt_Mask_Power', blend, 2): (2.0,), ('Channel', blend, 2): (0.0, 1.0, 0.0, 0.0),
               ('FlatColor Value', layer, 3): (0.2, 0.1, 0.0, 1.0)}
    found = _settings(numbers, {('BaseColor Map', layer, 0): 'wood', ('BaseColor Map', layer, 2): 'iron'}, {('Overlay', blend, 2): True})
    found.values[('Blendmask', layer, 1)] = 'sheet'
    wood, iron, dirt = layers.coats(found, ['ML_Blend', 'ML_AddMask', 'ML_Blend', 'ML_Dirt', 'ML_BlendDebug'],
                                    ['MLB_AddMask', 'MLB_Base', 'MLB_Dirt', 'MLB_BaseDebug'])
    assert (wood.color, wood.mask) == ('wood', None)
    assert (iron.color, iron.mask.sheet, iron.mask.channel[0], iron.dirt) == ('iron', 'sheet', 1.0, False)
    assert (dirt.flat, dirt.mask.channel[1], dirt.mask.power, dirt.dirt, dirt.overlay) == ((0.2, 0.1, 0.0), 1.0, 2.0, True, True)
    assert layers.textures_of((wood, iron, dirt)) == {'wood', 'iron', 'sheet'}


def test_what_a_layer_draws_by_where_it_stands_is_refused():
    """A texture projected from the world has no place on the mesh."""
    with pytest.raises(ValueError, match='not read'):
        layers.coats(_settings({('WA_Tiling', layers.LAYER, 0): (1.0,)}), ['ML_Blend'], [])


def test_a_default_is_read_with_its_name_and_layer():
    """The compiled image lists each setting's owner, layer, type and default; the names are saved after it."""
    names = [layers.FIRST_NAME.decode(), 'Channel']
    table = struct.pack('<i', 2) + b''.join(struct.pack('<i', len(n) + 1) + n.encode() + b'\0' + bytes(4) for n in names)
    image = bytearray(1000)
    for at, first, count in ((layers.SUMS, 440, 2), (layers.PARTS, 472, 1), (layers.NUMBERS, 500, 1), (layers.TEXTURES, 528, 0), (layers.DEFAULTS, 600, 32)):
        struct.pack_into('<qi', image, at, (first - at) << 24 | 1, count)
    struct.pack_into('<i4B2I', image, 500 + layers.INDEX, 3, layers.BLEND, 0, 0, 0, 1, 16)
    struct.pack_into('<4f', image, 616, 0.0, 1.0, 0.0, 0.0)
    header = bytes(layers.IMAGE_HEADERS[13] - 4) + struct.pack('<I', len(image))
    package = type('P', (), {'data': bytes(9) + table + header + image + struct.pack('<2i2I', 1, 0, 1, 500), 'imports': []})()
    assert layers.settings(package) == ({('Channel', layers.BLEND, 3): (0.0, 1.0, 0.0, 0.0)}, {})


def _square():
    """A flat square of 100 units, whose second uv map lies far from the first, and its two triangles."""
    corner = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    rows = np.hstack([corner * 100, np.zeros((4, 1)), np.tile([0, 0, 1], (4, 1)), corner, corner * 0.1 + 3])
    return rows, np.array([[0, 1, 2], [0, 2, 3]])


def test_a_mesh_gets_a_page_of_its_own_at_an_even_scale():
    """The remaster's furniture shares one sheet; each patch is laid out as large as it is on the mesh, none on another."""
    rows, triangles = _square()
    two = np.vstack([rows, rows + np.array([0, 0, 50] + [0] * 7)])
    (height, width), places = bake.page_layout(two, np.vstack([triangles, triangles + 4]))
    spans = [np.ptp(places[i:i + 4], axis=0) for i in (0, 4)]
    assert np.allclose(spans, spans[0][0]) and spans[0][0] <= bake.DENSITY * 100
    assert places.min() >= 0 and (places.max(0) <= (width, height)).all()
    gaps = [places[4:].min(0) - places[:4].max(0), places[:4].min(0) - places[4:].max(0)]
    assert np.max(gaps) >= 2 * bake.ROOM - 1


def test_a_coat_covers_where_its_mask_says(monkeypatch):
    """The left half white through the mask, the right half the wood below, in the linear light the game mixes in."""
    def sampled(file, places, step):
        """Gray everywhere, or a mask that is full on the left half of the mesh."""
        return np.full((len(places), 4), 0.25) if file == 'wood' else np.where(places[:, :1] < 3.05, 1.0, 0.0) * np.ones(4)

    monkeypatch.setattr(bake, 'sampled', sampled)
    monkeypatch.setattr(bake, '_from_sheet', sampled)
    rows, triangles = _square()
    size, places = bake.page_layout(rows, triangles)
    page = bake.page_of(rows, triangles, size, places)
    wood = layers.Coat('wood', '', layers.Tiling(), ())
    paint = replace(wood, color='', flat=(1.0, 1.0, 1.0), mask=layers.Mask('mask', (1.0, 0.0, 0.0, 0.0), 0.0, 1.0, 1.0))
    color, bumps, _, metal = bake.painted([wood, paint], page, {'wood': 'wood', 'mask': 'mask'})
    left, right = color[page.at][page.mask[:, 0] < 3.04], color[page.at][page.mask[:, 0] > 3.06]
    assert np.allclose(left, 255) and np.allclose(right, 136.96, atol=0.1)
    assert np.allclose(bumps[page.at], [127.5, 127.5, 255]) and not metal.any()


def test_bumps_keep_facing_the_same_way_on_a_turned_page():
    """A bump facing along the mesh's x still does where the page runs a quarter turn from the first uv map."""
    rows, triangles = _square()
    size, places = bake.page_layout(rows, triangles)
    for turned in (places, places[:, ::-1] * [1, -1]):
        page = bake.page_of(rows, triangles, size, np.abs(turned))
        along = np.linalg.lstsq(np.c_[rows[:, :2], np.ones(4)], np.abs(turned), rcond=None)[0][0]
        assert np.allclose(page.turn[0] @ [1.0, 0.0], along / np.linalg.norm(along), atol=1e-6)
