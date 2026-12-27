"""The worldspaces where Oblivion's Sun Damage does nothing, as the condition a Sun Damage effect carries.

See: docs/commentary/tes5_import_magic.md#sunless-worlds
"""

from ..base.conditions import FUNC_GET_IN_WORLDSPACE, build_ctda
from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord

#: EditorID of a plugin's generated list of worldspaces without Sun Damage.
SUNLESS_WORLDS_EDID = 'TES4SunDamageExceptionWorldSpaces'

#: The lists this plugin's Sun Damage effects skip: its masters', then its own.
_LISTS = []


def sunless_worldspaces(worlds: list, climates: list, weathers: list) -> list:
    """The records of `worlds` whose climate lists weathers of which none has Sun Damage.

    A climate or a weather missing from `climates` / `weathers` cannot be judged: its worldspace is left out.
    """
    sun = {get_str(w, 'FormID').upper(): get_int(w, 'DATA.SunDamage', -1) for w in weathers}
    listed = {get_str(c, 'FormID').upper(): [get_str(c, f'Weather[{i}].FormID').upper()
                                             for i in range(get_int(c, 'WeatherCount'))]
              for c in climates}
    out = []
    for world in worlds:
        its = listed.get(get_str(world, 'CNAM.Climate').upper())
        if its and all(sun.get(w, -1) == 0 for w in its):
            out.append(world)
    return out


def settle_sunless_worlds(by_type: dict, writer, master_index=None) -> int:
    """List this plugin's worldspaces without Sun Damage beside its masters' lists; how many it listed.

    Runs before any MGEF converts.
    """
    del _LISTS[:]
    if master_index is not None:
        _LISTS.extend(master_index.find_all_by_edid(b'FLST', SUNLESS_WORLDS_EDID))
    own = sorted({get_formid(w, 'FormID') for w in sunless_worldspaces(
        by_type.get('WRLD', []), by_type.get('CLMT', []), by_type.get('WTHR', []))})
    if own:
        fid = writer.derive_formid('FLST', SUNLESS_WORLDS_EDID)
        subs = pack_string_subrecord('EDID', SUNLESS_WORLDS_EDID)
        subs += b''.join(pack_formid_subrecord('LNAM', w) for w in own)
        writer.add_record('FLST', pack_record('FLST', fid, 0, subs))
        _LISTS.append(fid)
    return len(own)


def sunless_conditions() -> bytes:
    """One `GetInWorldspace(list) == 0` per list of worldspaces without Sun Damage."""
    return b''.join(pack_subrecord('CTDA', build_ctda(FUNC_GET_IN_WORLDSPACE, param1=fid, comp_value=0.0))
                    for fid in _LISTS)
