"""TES4 SetScale keeps Oblivion.exe's 0.5..2.0 clamp; FO3/FNV SetScale has none.

See: docs/commentary/script_convert.md#setscale-is-clamped
"""
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

SOURCE = """scn GrowScript
float TestScale
begin GameMode
    set TestScale to 8.5
    SetScale TestScale
end
"""


def _converted(fallout: bool) -> str:
    """The Papyrus of SOURCE as an Oblivion (False) or Fallout (True) script."""
    saved = ScriptConverter.fallout_source
    ScriptConverter.fallout_source = fallout
    try:
        return ScriptConverter(CrossRefGraph()).convert_standalone(
            'GrowScript', SOURCE, 'ObjectReference', 'GrowScript')
    finally:
        ScriptConverter.fallout_source = saved


def test_an_oblivion_set_scale_is_clamped_as_oblivion_exe_clamps_it():
    """SE03's Gnarl scales to 8.5 in its script; Oblivion.exe stops it at 2.0."""
    assert 'Self.SetScale(TES4Polyfill.OblivionScale(TestScale as Float))' in _converted(False)


def test_a_fallout_set_scale_is_not_clamped():
    """FalloutNV's Cmd_SetScale_Execute sets the scale unclamped."""
    out = _converted(True)
    assert 'Self.SetScale((TestScale as Float))' in out
