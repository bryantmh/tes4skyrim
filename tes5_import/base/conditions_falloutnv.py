"""FO3/FNV CTDA fields that TES4's 24-byte layout does not carry.

A Fallout CTDA is 28 bytes: TES4's 20 shared bytes, then an explicit Run On
u32 and a Reference u32 in place of TES4's unused tail.  Its function indices
follow Fallout's own table, so they are rewritten to Skyrim's before any
index-keyed lookup.

See: docs/commentary/tes5_import_conditions.md#fallout-ctda
"""

import operator
import struct

from ..actors.radiation_falloutnv import exposure_global, radiation_global
from ..generated.ctda_fnv_remap import FNV_FUNC_ABSENT, FNV_FUNC_REMAP
from ..record_types.world_falloutnv import is_fallout_source

#: A CTDA at least this long carries Fallout's Run On / Reference tail.
FALLOUT_CTDA_SIZE = 28

#: GetDisposition: absent in Skyrim, but evaluated at a fixed tier by convert_ctda.
_GET_DISPOSITION = 76

#: FO3/FNV actor value -> TES5; any other drops. See: docs/commentary/tes5_import_conditions.md#fallout-actor-values
FALLOUT_AV_TO_TES5 = {
    0: 0, 1: 1, 2: 2, 3: 3, 4: 4,   # Aggression, Confidence, Energy, Responsibility, Mood
    13: 32,   # Carry Weight
    14: 33,   # Critical Chance
    15: 27,   # Heal Rate
    16: 24,   # Health
    17: 34,   # Melee Damage
    18: 39,   # Damage Resistance
    19: 40,   # Poison Resistance
    21: 30,   # Speed Multiplier
    32: 17,   # Barter           -> Speech
    33: 8,    # Big Guns         -> Archery (guns convert to crossbows)
    34: 8,    # Energy Weapons   -> Archery
    36: 14,   # Lockpick         -> Lockpicking
    37: 22,   # Medicine         -> Restoration
    38: 6,    # Melee Weapons    -> OneHanded (and TwoHanded, split_skill_conditions)
    39: 10,   # Repair           -> Smithing
    41: 8,    # Guns             -> Archery
    42: 15,   # Sneak
    43: 17,   # Speech
    45: 6,    # Unarmed          -> OneHanded
    46: 31,   # Inventory Weight
    47: 53,   # Paralysis
    48: 54,   # Invisibility
    49: 54,   # Chameleon        -> Invisibility
    50: 55,   # Night Eye
    52: 41,   # Fire Resistance
    53: 57,   # Water Breathing
    56: 35,   # Unarmed Damage
    57: 5,    # Assistance
    58: 42,   # Electric Resistance -> ResistShock
    59: 43,   # Frost Resistance
    62: 68, 63: 69, 64: 70, 65: 71, 66: 72,   # Variable01-05
    67: 73, 68: 74, 69: 75, 70: 76, 71: 77,   # Variable06-10
}

#: The table a condition reads: also limb condition (Perception to Brain), which Skyrim keeps at 100.
FALLOUT_CONDITION_AVS = {**FALLOUT_AV_TO_TES5, **{25 + limb: 46 + limb for limb in range(7)}}

#: GetHasNote in Skyrim's numbering (Fallout's 382), which a note's flag global answers.
GET_HAS_NOTE = 381

#: This run's {note FormID: the global that is 1 once the player has it}.
_NOTE_FLAGS: dict = {}


def has_note_global(edid: str) -> str:
    """EditorID of the global that is 1 once the player has note `edid`."""
    return f'TES4HasNote{edid}'


def set_note_flags(flags: dict) -> None:
    """Install this run's {note FormID: flag global}."""
    _NOTE_FLAGS.clear()
    _NOTE_FLAGS.update(flags)


def note_flag(note_fid: int) -> int:
    """The flag global of note `note_fid` this run, or 0."""
    return _NOTE_FLAGS.get(note_fid, 0)


#: FO3/FNV GetRadiationLevel, and the index it carries past the remap (outside Skyrim's 16-bit range).
_FALLOUT_GET_RADIATION_LEVEL, GET_RADIATION_LEVEL = 503, 0x10000 + 503


#: FNV GetReputation and GetReputationThreshold -> past the remap: where in a reputation's globals its answers start.
_REPUTATION_READS = {573: 0, 575: 2}
_PAST_REMAP = 0x10000

#: This run's {REPU FormID: its infamy, fame, mixed, good and bad globals}.
_REPUTATIONS: dict = {}


def set_reputation_globals(answers: dict) -> None:
    """Install this run's {REPU FormID: (infamy, fame, mixed, good, bad) globals}."""
    _REPUTATIONS.clear()
    _REPUTATIONS.update(answers)


def _reputation_global(func_idx: int, reputation: int, which: int) -> int:
    """The global answering a reputation read's second parameter, or 0."""
    held, first = _REPUTATIONS.get(reputation, ()), _REPUTATION_READS[func_idx - _PAST_REMAP]
    return held[first + which] if first + which < len(held) else 0


def fallout_global(func_idx: int, params: tuple, form: int, reads_av: bool) -> int:
    """The global a GetHasNote, GetRadiationLevel, reputation or Rad Level / Rad Resistance read becomes,
    whoever the subject is, or 0; `form` is the first parameter as a FormID of ours.
    See: docs/commentary/tes_runtime_radiation.md#scripts-and-conditions
    See: docs/commentary/tes5_import_reputation_falloutnv.md#design
    """
    if func_idx - _PAST_REMAP in _REPUTATION_READS:
        return _reputation_global(func_idx, form, params[1])
    if func_idx == GET_HAS_NOTE:
        return note_flag(form)
    if func_idx == GET_RADIATION_LEVEL:
        return exposure_global()
    return radiation_global(params[0]) if reads_av and is_fallout_source() else 0


#: Fallout Run On values: Subject, Target, Reference, Combat Target, Linked Ref.
_RUN_ON_TARGET = 1
RUN_ON_REFERENCE = 2


def fallout_ctda(raw: bytes) -> bytes:
    """`raw`, zero-padded to 28 bytes when the source is FO3/FNV, an IsHardcore test settled.

    See: docs/commentary/tes5_import_conditions.md#fallout-short-ctda
    """
    if not is_fallout_source():
        return raw
    return _settle_hardcore(raw.ljust(FALLOUT_CTDA_SIZE, b'\0'))


#: GetIsVoiceType in Fallout's own numbering (Skyrim's is 426).
_FALLOUT_GET_IS_VOICE_TYPE = 427


def authors_voice_type(rec: dict) -> bool:
    """True when a FO3/FNV record already gates on GetIsVoiceType, which names its speakers.

    See: docs/commentary/tes5_import_conditions.md#authored-voice-types
    """
    if not is_fallout_source():
        return False
    i = 0
    while (raw_hex := rec.get(f'Condition[{i}].Raw')) is not None:
        i += 1
        if len(raw_hex) >= 20 and int.from_bytes(bytes.fromhex(raw_hex[16:20]), 'little') == _FALLOUT_GET_IS_VOICE_TYPE:
            return True
    return False


def fallout_function(func_idx: int) -> 'int | None':
    """The Skyrim index for a Fallout condition function, or None if it has none."""
    if func_idx == _FALLOUT_GET_RADIATION_LEVEL:
        return GET_RADIATION_LEVEL if exposure_global() else None
    if func_idx in _REPUTATION_READS:
        return _PAST_REMAP + func_idx if _REPUTATIONS else None
    if func_idx in FNV_FUNC_ABSENT and func_idx != _GET_DISPOSITION:
        return None
    return FNV_FUNC_REMAP.get(func_idx, func_idx)


#: GetRandomPercent, the same number in Skyrim.
_GET_RANDOM_PERCENT = 77

#: IsHardcore, and the type byte's OR bit, comparison and "comparand is a global" bit.
_IS_HARDCORE, _OR, _USE_GLOBAL = 586, 0x01, 0x04
_COMPARE = {0x00: operator.eq, 0x20: operator.ne, 0x40: operator.gt, 0x60: operator.ge, 0x80: operator.lt, 0xA0: operator.le}


def _hardcore_fails(raw: bytes) -> bool:
    """Whether `raw` is an IsHardcore test that is false with Hardcore mode off."""
    if len(raw) < 10 or struct.unpack_from('<H', raw, 8)[0] != _IS_HARDCORE or raw[0] & _USE_GLOBAL:
        return False
    return not _COMPARE.get(raw[0] & 0xE0, operator.eq)(0.0, struct.unpack_from('<f', raw, 4)[0])


def _settle_hardcore(raw: bytes) -> bytes:
    """An IsHardcore test as a random percent that is always below 0 (it fails) or never is (it holds), else `raw`.

    See: docs/commentary/tes5_import_conditions.md#hardcore-only-effects
    """
    if struct.unpack_from('<H', raw, 8)[0] != _IS_HARDCORE or raw[0] & _USE_GLOBAL:
        return raw
    compare = 0x80 if _hardcore_fails(raw) else 0x60
    return struct.pack('<B3xfHH', compare | raw[0] & _OR, 0.0, _GET_RANDOM_PERCENT, 0).ljust(len(raw), b'\0')


def hardcore_only(rec: dict, prefix: str) -> bool:
    """Whether the conditions under `prefix` hold only in New Vegas's Hardcore mode, which Skyrim never turns on:
    one OR group is nothing but failing IsHardcore tests.

    See: docs/commentary/tes5_import_conditions.md#hardcore-only-effects
    """
    if not is_fallout_source():
        return False
    fails, i = True, 0
    while (raw_hex := rec.get(f'{prefix}Condition[{i}].Raw')) is not None:
        raw, i = bytes.fromhex(raw_hex), i + 1
        fails = fails and _hardcore_fails(raw)
        if raw and raw[0] & _OR:
            continue
        if fails:
            return True
        fails = True
    return False


def fallout_run_on(raw: bytes, remap) -> tuple:
    """(is_target, run_on, reference) from the Fallout tail.

    Run On = Target is reported as `is_target` so the caller applies the
    same Say-topic retargeting it gives TES4's run-on-target flag; every
    other Run On passes through with its reference load-order remapped.
    """
    run_on, reference = struct.unpack_from('<II', raw, 20)
    if run_on == _RUN_ON_TARGET:
        return True, 0, 0
    if run_on == RUN_ON_REFERENCE:
        reference = remap(reference)
    return False, run_on, reference
