"""Fallout's addictions: the quest that rolls for them, and the effects each chem and each withdrawal carries.

A withdrawal is an ability; a quest rolls for it at each dose, and an effect as long as the chem holds it off.

See: docs/commentary/tes5_import_addiction_falloutnv.md
"""

import struct

from script_convert.constants_falloutnv import TIMES_ADDICTED

from ..base.conditions import build_ctda
from ..base.constants import ENGINE_GLOBAL_FORMIDS
from ..base.owned_records import adopt_or_write, global_record
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..base.writer import (pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord,
                           pack_uint32_subrecord)
from ..packages.aliases import master_records
from .image_space import screen_modifier
from .magic import (A_SCRIPT, AV_NONE, F_HIDE_IN_UI, F_NO_AREA, F_NO_HIT_EVENT, F_NO_MAGNITUDE, MGEF_DATA_SIZE,
                    O_ACTOR_VALUE, O_ARCHETYPE, O_CASTING_TYPE, O_DUAL_CAST_SCALE, O_FLAGS, O_MAGIC_SKILL,
                    O_RESIST_VALUE, O_SECOND_AV)

#: FO3/FNV's SPIT type of a withdrawal.
_SPELL_TYPE_ADDICTION = 10

#: sChemsAddicted, as FalloutNV.exe and Fallout3.exe hold it, and the sound beside it.
_ADDICTED, _ADDICTED_SOUND = 'You have become addicted to %s.', 'UIHealthChemsAddicted'

#: The perk that halves the odds, which the player buys in More Perks.
_RESISTANT = 'ChemResistant'

#: BloodISFXd (FalloutNV.esm and Fallout3.esm 0x19482): its seconds, and its curves of (time, value...).
_FLASH, _FLASH_SECONDS = 'TES4AddictedFlash', 2.0
_FLASH_CURVES = {
    b'BNAM': ((0, 0), (0.07, 0.5), (0.64, 0), (1, 0)),
    b'TNAM': ((0, 0, 0, 0, 0), (0.07, 0.8431, 0, 0.0196, 0.8627), (0.19, 0.8431, 0, 0.0196, 0.902),
              (0.32, 0.8431, 0, 0.0196, 0.8627), (1, 0, 0, 0, 0)),
    b'NAM3': ((0, 1, 1, 1, 0), (1, 1, 1, 1, 0)),
    bytes([0x12]) + b'IAD': ((0, 1), (0.07, 0.7), (1, 1)),
}

#: CTDA function HasMagicEffect, and the casting types.
_HAS_MAGIC_EFFECT, _CONSTANT, _FIRE_AND_FORGET = 214, 0, 1

#: The engine's Usage Monitor effect as the export names it.
_USAGE_MONITOR = 'Skyrim:0000014B'

#: The quest that rolls, its flags Start Game Enabled and Starts Enabled, its alias's flags, and the player.
_QUEST, _START_GAME, _ALIAS_FLAGS, _PLAYER_REF = 'TES4Addiction', 0x0011, 0x292, 0x14

#: The effect every withdrawal carries, by which the runtime knows one is felt.
_WITHDRAWN = 'TES4Withdrawn'

#: This run's script properties of the quest: {property: FormID}.
_shared: dict = {}
#: This run's {withdrawal SPEL: the effect that holds it off while one of its chems lasts}.
_holds: dict = {}


def _records(by_type: dict, master_export, sig: str) -> list:
    """(FormID, record) of each source record of a type, the plugin's before its masters'."""
    return [(get_formid(rec, 'FormID'), rec) for rec in by_type.get(sig, ())] + list(master_records(master_export, sig))


def create_addiction_records(writer, master_index, by_type: dict, master_export, fallout: bool) -> dict:
    """{EditorID: FormID} of the global counting addictions, a master's adopted; the flash and the withdrawals'
    marker and holds and the quest that rolls are written too. {} for any other source."""
    _shared.clear()
    _holds.clear()
    if not fallout:
        return {}

    def made(sig: str, edid: str, build) -> int:
        """A master's record of `edid`, else ours."""
        return adopt_or_write(writer, master_index, sig, edid, build)[0]

    times = made('GLOB', TIMES_ADDICTED, lambda fid: global_record(fid, TIMES_ADDICTED, 'f'))
    flash = made('IMAD', _FLASH, lambda fid: screen_modifier(fid, _FLASH, _FLASH_SECONDS, _FLASH_CURVES))
    _shared.update(TimesAddicted=times, Flash=flash, TimeScale=ENGINE_GLOBAL_FORMIDS['timescale'])
    _shared[_WITHDRAWN] = made('MGEF', _WITHDRAWN, lambda fid: _hidden_effect(fid, _WITHDRAWN, _CONSTANT))
    for spell, rec in _records(by_type, master_export, 'SPEL'):
        if is_withdrawal(rec):
            edid = f"TES4Holds{get_str(rec, 'EditorID')}"
            _holds[spell] = made('MGEF', edid, lambda fid, e=edid: _hidden_effect(fid, e, _FIRE_AND_FORGET))
    _shared.update({'Alarm': fid for fid, rec in _records(by_type, master_export, 'SOUN')
                    if get_str(rec, 'EditorID') == _ADDICTED_SOUND})
    _shared.update({'Resistant': fid for fid, rec in _records(by_type, master_export, 'PERK')
                    if get_str(rec, 'EditorID') == _RESISTANT})
    chems = [rec for rec in by_type.get('ALCH', ())
             if get_formid(rec, 'ENIT.Withdrawal') in _holds and get_float(rec, 'ENIT.AddictionChance')]
    if chems:
        _write_quest(writer, chems)
    return {TIMES_ADDICTED: times}


def _hidden_effect(fid: int, edid: str, casting: int) -> bytes:
    """A hidden MGEF on Self that does nothing itself."""
    data = bytearray(MGEF_DATA_SIZE)
    for offset in (O_MAGIC_SKILL, O_RESIST_VALUE, O_SECOND_AV, O_ACTOR_VALUE):
        struct.pack_into('<i', data, offset, AV_NONE)
    struct.pack_into('<f', data, O_DUAL_CAST_SCALE, 1.0)
    struct.pack_into('<I', data, O_FLAGS, F_HIDE_IN_UI | F_NO_AREA | F_NO_MAGNITUDE | F_NO_HIT_EVENT)
    struct.pack_into('<I', data, O_ARCHETYPE, A_SCRIPT)
    struct.pack_into('<I', data, O_CASTING_TYPE, casting)
    return pack_record('MGEF', fid, 0, pack_string_subrecord('EDID', edid) + pack_subrecord('DATA', bytes(data)))


def _entry(effect: int, seconds: int) -> bytes:
    """One effect of an item or spell."""
    return pack_formid_subrecord('EFID', effect) + pack_subrecord('EFIT', struct.pack('<fII', 0.0, 0, seconds))


def _dose(rec: dict) -> tuple:
    """What one dose of an ALCH adds to its usage and for how many seconds, 0 for one without a Usage Monitor."""
    return next(((float(get_int(rec, f'Effect[{i}].Magnitude')), float(get_int(rec, f'Effect[{i}].Duration')))
                 for i in range(get_int(rec, 'EffectCount')) if get_str(rec, f'Effect[{i}].EFID') == _USAGE_MONITOR),
                (0.0, 0.0))


def _write_quest(writer, chems: list) -> None:
    """The quest that rolls for the plugin's own chems, with the player as its alias.

    See: docs/commentary/tes5_import_addiction_falloutnv.md#records
    """
    from script_convert.pipeline import build_vmad_quest_script

    doses = [_dose(rec) for rec in chems]
    props = {'Chems': ('objects', [get_formid(rec, 'FormID') for rec in chems]),
             'Withdrawals': ('objects', [get_formid(rec, 'ENIT.Withdrawal') for rec in chems]),
             'Chances': ('floats', [get_float(rec, 'ENIT.AddictionChance') for rec in chems]),
             'Notices': ('strings', [_ADDICTED % get_str(rec, 'FULL') for rec in chems]),
             'Usages': ('floats', [usage for usage, _ in doses]), 'Seconds': ('floats', [last for _, last in doses]),
             **{name: ('object', fid) for name, fid in _shared.items() if name != _WITHDRAWN}}
    quest = writer.derive_formid('QUST', _QUEST)
    vmad = build_vmad_quest_script('TES4_Addiction', props, [(0, [('TES4_ChemTaker', {})])], quest)
    subs = pack_string_subrecord('EDID', _QUEST) + pack_subrecord('VMAD', vmad)
    subs += pack_subrecord('DNAM', struct.pack('<HBBII', _START_GAME, 0, 0, 0, 0)) + pack_subrecord('NEXT', b'')
    subs += pack_uint32_subrecord('ANAM', 1) + pack_uint32_subrecord('ALST', 0)
    subs += pack_string_subrecord('ALID', 'Player') + pack_uint32_subrecord('FNAM', _ALIAS_FLAGS)
    subs += pack_formid_subrecord('ALFR', _PLAYER_REF) + pack_formid_subrecord('VTCK', 0) + pack_subrecord('ALED', b'')
    writer.add_record('QUST', pack_record('QUST', quest, 0, subs))


def chem_hold(rec: dict) -> bytes:
    """The effect ALCH `rec` carries to hold its withdrawal off while it lasts; b'' for an item that names none.

    See: docs/commentary/tes5_import_addiction_falloutnv.md#records
    """
    hold = _holds.get(get_formid(rec, 'ENIT.Withdrawal'))
    lasts = max((get_int(rec, f'Effect[{i}].Duration') for i in range(get_int(rec, 'EffectCount'))
                 if get_str(rec, f'Effect[{i}].EFID') != _USAGE_MONITOR), default=0)
    return _entry(hold, lasts) if hold and lasts else b''


def withdrawal_effects(rec: dict, effects: bytes) -> bytes:
    """The packed effects of a withdrawal SPEL, each off while a chem of it lasts, and its marker; any other SPEL's
    as they are."""
    hold = _holds.get(get_formid(rec, 'FormID'))
    if not hold:
        return effects
    off = pack_subrecord('CTDA', build_ctda(_HAS_MAGIC_EFFECT, param1=hold, comp_value=0.0))
    out, at, effects = b'', 0, effects + _entry(_shared[_WITHDRAWN], 0)
    while at < len(effects):
        end = at + 6 + struct.unpack_from('<H', effects, at + 4)[0]
        out += effects[at:end] + (off if effects[at:at + 4] == b'EFIT' else b'')
        at = end
    return out


def withdrawn_marker() -> int:
    """The effect every withdrawal of this run carries, 0 when the run made none."""
    return _shared.get(_WITHDRAWN, 0)


def is_withdrawal(rec: dict) -> bool:
    """Whether a SPEL is an addiction's withdrawal."""
    return get_int(rec, 'SPIT.Type', -1) == _SPELL_TYPE_ADDICTION
