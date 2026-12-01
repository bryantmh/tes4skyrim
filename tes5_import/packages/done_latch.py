"""Completion latch of a package: a global its OnEnd fragment moves ahead, tested by its first condition.

A quest-gated Once Per Day package latches to the next day; a force greet that can fire again rests for the
engine's greeting timer.
See: docs/commentary/tes5_import_package.md#once-per-day-completion-latch
See: docs/commentary/tes5_import_package.md#a-force-greet-rests-after-its-greeting
"""

import struct

from script_convert.pipeline import build_vmad_package_fragment
from .converter import T4_ONCE_PER_DAY, forces_greet
from .greet_hold import HOLD_FRAGMENT
from ..base.text_reader import get_int
from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord

#: The shared OnEnd fragment script; its `Latch` property is the package's global.
DONE_SCRIPT = 'TES4_PackageDone'

#: The OnEnd fragment of a force greet that rests after its greeting; OnBegin holds its exit.
REST_SCRIPT = 'TES4_ForceGreetRest'

#: Skyrim.esm's GameDaysPassed global.
GAME_DAYS_PASSED = 0x00000039

#: CTDA function index of GetGlobalValue.
_GET_GLOBAL_VALUE = 74

#: CTDA operator byte: `>=` (3 << 5) with the comparison value read from a global (0x04).
_GE_GLOBAL = 0x64


def rests_after_greeting(rec: dict) -> bool:
    """A force greet without Once Per Day: it could re-greet the moment its conversation ends."""
    return forces_greet(rec) and not get_int(rec, 'PKDT.Flags') & T4_ONCE_PER_DAY


def create_latch(writer, pack_fid: int, kind: str = 's', prefix: str = 'TES4PackDone_') -> int:
    """Writes the package's latch GLOB `<prefix><fid>` (`kind` 's' short, 'f' float; 0) and returns its FormID."""
    name = '%s%06X' % (prefix, pack_fid & 0x00FFFFFF)
    fid = writer.derive_formid('GLOB', name)
    subs = pack_string_subrecord('EDID', name)
    subs += pack_subrecord('FNAM', struct.pack('<B', ord(kind)))
    subs += pack_subrecord('FLTV', struct.pack('<f', 0.0))
    writer.add_record('GLOB', pack_record('GLOB', fid, 0, subs))
    return fid


def latch_vmad(latch: int, hold: bool = False) -> bytes:
    """The PACK's VMAD: the OnEnd fragment bound to `latch`; `hold` = a force greet's exit hold OnBegin."""
    return pack_subrecord('VMAD', build_vmad_package_fragment(DONE_SCRIPT, object_props={'Latch': latch},
                                                              on_begin=HOLD_FRAGMENT if hold else ''))


def rest_vmad(latch: int) -> bytes:
    """The force greet's VMAD: OnBegin holds the exit, OnEnd rests it on `latch`."""
    return pack_subrecord('VMAD', build_vmad_package_fragment(REST_SCRIPT, object_props={'Latch': latch},
                                                              on_begin=HOLD_FRAGMENT))


def latch_condition(latch: int) -> bytes:
    """The PACK's CTDA subrecord `GetGlobalValue(GameDaysPassed) >= latch`."""
    return pack_subrecord('CTDA', struct.pack('<B3xIHHIIII I', _GE_GLOBAL, latch, _GET_GLOBAL_VALUE, 0,
                                              GAME_DAYS_PASSED, 0, 0, 0, 0xFFFFFFFF))
