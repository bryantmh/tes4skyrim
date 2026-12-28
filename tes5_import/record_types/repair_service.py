"""NPCs who sell weapon repairs: the marker faction, the Repair topic's gate and the global the runtime opens it with.

A TES4 actor offering the Repair service joins one faction, and the engine's Repair topic is gated on it. The
global starts at 0 and LegacyRuntime sets it to 1 while weapon condition is on, so without it the topic is hidden.

See: docs/commentary/tes_runtime_condition.md#who-sells-repairs
"""

import struct

from ..base.conditions import build_ctda
from ..base.owned_records import WELL_KNOWN_PROPERTIES, adopt_or_write, global_record
from .common import get_formid, get_int, pack_record, pack_string_subrecord, pack_subrecord

REPAIR_FACTION = 'TES4JobRepairFaction'

#: The global the sidecar names to the runtime.
REPAIR_GLOBAL = 'TES4RepairOffered'

#: AIDT services bit 17: Repair.
_REPAIR_SERVICE = 1 << 17

_FUNC_GET_IN_FACTION = 71
_FUNC_GET_GLOBAL_VALUE = 74

#: The global LegacyRuntime keeps at the player's drawn weapon's condition, 0-100: GetWeaponHealthPerc reads it.
CONDITION_GLOBAL = 'TES4WeaponCondition'

_fids: dict = {}


def offers_repair(rec: dict) -> bool:
    """Whether the actor's own AI data sells repairs."""
    return bool(get_int(rec, 'AIDT.Services') & _REPAIR_SERVICE)


def _faction_record(fid: int) -> bytes:
    """The marker FACT, as vanilla's JobTrainerFaction."""
    subs = pack_string_subrecord('EDID', REPAIR_FACTION) + pack_string_subrecord('FULL', 'Repairs')
    subs += pack_subrecord('DATA', struct.pack('<I', 0)) + pack_subrecord('CRVA', b'\x01\x01' + b'\x00' * 18)
    return pack_record('FACT', fid, 0, subs)


def create_repair_records(by_type: dict, writer, master_index=None) -> None:
    """The faction and the global, a master's adopted, when an actor of this plugin sells repairs."""
    _fids.clear()
    sellers = [rec for sig in ('NPC_', 'CREA') for rec in by_type.get(sig, []) if offers_repair(rec)]
    if not sellers:
        return
    _fids['faction'], _ = adopt_or_write(writer, master_index, 'FACT', REPAIR_FACTION, _faction_record)
    _fids['global'], _ = adopt_or_write(writer, master_index, 'GLOB', REPAIR_GLOBAL,
                                        lambda fid: global_record(fid, REPAIR_GLOBAL, 's'))
    print(f'  Repair service: {len(sellers)} actors')


def create_condition_global(writer, master_index, fallout: bool) -> dict:
    """{EditorID: FormID} of Fallout's weapon condition global, a master's adopted; {} for any other source."""
    if not fallout:
        return {}
    return {CONDITION_GLOBAL: adopt_or_write(writer, master_index, 'GLOB', CONDITION_GLOBAL,
                                             lambda fid: global_record(fid, CONDITION_GLOBAL, 'f', 100.0))[0]}


def condition_global_fid() -> int:
    """The weapon condition global, or 0 outside Fallout."""
    return WELL_KNOWN_PROPERTIES.get(CONDITION_GLOBAL, 0)


def repair_global_fid() -> int:
    """The global that shows the Repair topic, or 0 when no actor sells repairs."""
    return _fids.get('global', 0)


def repair_faction_of(rec: dict) -> int:
    """The marker faction an actor selling repairs joins, else 0."""
    return _fids.get('faction', 0) if get_formid(rec, 'FormID') and offers_repair(rec) else 0


def repair_gate() -> bytes:
    """The Repair topic's CTDAs: a seller, and the runtime running weapon condition; b'' without sellers."""
    if not _fids:
        return b''
    return (pack_subrecord('CTDA', build_ctda(_FUNC_GET_IN_FACTION, param1=_fids['faction']))
            + pack_subrecord('CTDA', build_ctda(_FUNC_GET_GLOBAL_VALUE, param1=_fids['global'])))
