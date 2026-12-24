"""New Vegas's gun scripts: the OnFire block and its commands, and an OnLoad that turns its own object.

See: docs/commentary/tes_runtime_guns.md#on-fire
"""

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

NL = chr(10)


@pytest.fixture
def convert():
    """convert(source lines, extends='ObjectReference') -> the Papyrus."""
    converter = ScriptConverter(CrossRefGraph())

    def run(*lines, extends='ObjectReference'):
        return converter.convert_standalone('G', NL.join(('scn G',) + lines), extends, 'G')
    return run


def test_on_fire_runs_and_detonates(convert):
    """The detonator's block becomes the event LegacyRuntime raises, and its command an event back."""
    out = convert('begin OnFire', 'player.DetonatePlacedExplosives', 'end')
    assert 'Event OnTES4Fire()' in out
    assert '.SendModEvent("LegacyRuntimeDetonate")' in out


def test_reticle_and_screen_commands(convert):
    """PlaceAtReticle reads as 1 or 0; SwapTexture names the shape and the converted texture, slashes forward."""
    out = convert('short hit', 'begin OnFire', 'set hit to PlaceAtReticle Pointer 1 0 12000',
                  'SwapTexture player "##Screen:0" "weapons' + chr(92) + 'gun' + chr(92) + 'Ok"', 'end')
    assert 'TES4_Reticle.Place(Pointer, 12000' in out
    assert '"LegacyRuntimeSwapTexture", "##Screen:0|Textures/' in out
    assert 'weapons/gun/Ok.dds")' in out


def test_on_load_turning_itself_glides(convert):
    """SetAngle would reload the 3D and raise OnLoad again; an actor, or another object, keeps the native."""
    own = ('begin OnLoad', 'SetAngle Z 0', 'end')
    assert 'GlideAxis(Self, 5, 0,' in convert(*own)
    assert 'GlideAxis' not in convert(*own, extends='Actor')
    other = convert('begin OnLoad', 'DoorRef.SetAngle Z 0', 'end')
    assert 'GlideAxis' not in other and 'DoorRef.SetAngle(' in other


def test_a_deleted_object_stops_polling(convert):
    """Only a script that names MarkForDelete checks, before it arms its next pass."""
    out = convert('begin GameMode', 'MarkForDelete', 'end')
    poll = out[out.index('Event OnUpdate()'):]
    assert poll.index('If IsDeleted()') < poll.index('RegisterForSingleUpdate')
    assert 'IsDeleted' not in convert('begin GameMode', 'Disable', 'end')
