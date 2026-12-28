"""A Fallout particle keeps its sheet's windows and its spin, and fades over no more than its own radius."""
import io

import pytest

from asset_convert.nif.nif_converter import walk_node
from asset_convert.nif.nifcore import NifFormat

WINDOWS = [(0.0, 0.25, 0.0, 0.5), (0.25, 0.25, 0.0, 0.5), (0.5, 0.25, 0.5, 0.5)]


def _system(radius, windows=(), spins=False):
    """A blended particle system of drops `radius` wide, drawn from `windows` of its texture."""
    system, alpha = NifFormat.NiParticleSystem(), NifFormat.NiAlphaProperty()
    alpha.flags = 4333
    system.num_properties = 1
    system.properties.update_size()
    system.properties[0] = alpha
    system.data = NifFormat.NiPSysData()
    system.data.has_rotation_angles = spins
    system.data.has_uv_quadrants, system.data.num_uv_quadrants = bool(windows), len(windows)
    system.data.uv_quadrants.update_size()
    for own, (x, width, y, height) in zip(system.data.uv_quadrants, windows):
        own.x, own.y, own.z, own.w = x, width, y, height
    emitter = NifFormat.NiPSysSphereEmitter()
    emitter.initial_radius = radius
    system.num_modifiers = 1
    system.modifiers.update_size()
    system.modifiers[0] = emitter
    return system


def _converted(system):
    """The system after the converter's walk, written as a Skyrim NIF and read back."""
    nif = NifFormat.Data(version=0x14020007, user_version=12, user_version_2=83)
    root = NifFormat.NiNode()
    root.num_children = 1
    root.children.update_size()
    root.children[0] = walk_node(None, system, lambda path: path, {'strips_fixed': 0, 'properties_converted': 0})
    nif.roots = [root]
    stream = io.BytesIO()
    nif.write(stream)
    stream.seek(0)
    back = NifFormat.Data()
    back.read(stream)
    return back.roots[0].children[0]


def test_texture_windows_survive():
    """Without them every particle draws the whole sheet: a grid of drops."""
    data = _converted(_system(1.4, WINDOWS)).data
    assert [(w.x, w.y, w.z, w.w) for w in data.subtexture_offset_u_vs] == WINDOWS
    assert data.has_subtexture_offset_u_vs


def test_no_windows_is_no_texture_index():
    """The engine divides by the window count when the flag is set."""
    data = _converted(_system(1.4)).data
    assert not data.has_subtexture_offset_u_vs and not len(data.subtexture_offset_u_vs)


@pytest.mark.parametrize('spins', [True, False])
def test_rotation_is_the_sources(spins):
    """NiPSysRotationModifier does nothing without the arrays this flag allocates."""
    assert bool(_converted(_system(1.4, spins=spins)).data.has_rotation_angles) is spins


@pytest.mark.parametrize('radius, depth', [(1.5, 1.5), (40.0, 40.0), (300.0, 100.0)])
def test_fade_is_no_deeper_than_the_particle(radius, depth):
    """A flat 100 erased a blood drop near any surface; room fog keeps it."""
    assert _converted(_system(radius)).bs_properties[0].soft_falloff_depth == depth
