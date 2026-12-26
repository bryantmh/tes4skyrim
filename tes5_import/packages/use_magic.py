"""TES4 CastMagic, and UseItemAt whose item is a spell: Skyrim's UseMagic, cast as many times.

See: docs/commentary/tes5_import_package.md#use-item-at-with-a-spell
"""
import struct

from ..base.text_reader import get_formid, get_int
from .templates import USE_MAGIC

#: USE_MAGIC's two integer inputs: the fewest and the most casts before the procedure completes.
CASTS_MIN, CASTS_MAX = 8, 9

#: Signature the package indexes give a spell base.
SPELL_SIG = 'SPEL'

#: PLDT of an actor who casts where they stand: near self (12) at vanilla's own radius; at 0 nobody arrives.
_WHERE_THEY_STAND = struct.pack('<iIi', 12, 0, 500)


def cast_inputs(pick, make_inputs):
    """UseMagic inputs for `pick`'s spell: at its location, or on the spot without one.

    See: docs/commentary/tes5_import_package.md#a-cast-package-casts-once-and-on-the-spot
    """
    casts = max(1, get_int(pick.rec, 'PTDT.Count', 0) or 0)
    inputs = make_inputs(USE_MAGIC)
    inputs.set('location', pick.loc if get_int(pick.rec, 'PLDT.Type', -1) >= 0 else _WHERE_THEY_STAND)
    if get_int(pick.rec, 'PTDT.Type', -1) >= 0:
        inputs.set('target', pick.tgt)
    inputs.set_slot(CASTS_MIN, casts)
    inputs.set_slot(CASTS_MAX, casts)
    return inputs


def spell_item_inputs(pick, make_inputs):
    """UseMagic inputs for `pick` when its Object-ID item is a spell, else None.

    `pick` is the converter's _Pick; `make_inputs` builds its Inputs for a template.
    """
    spell = get_formid(pick.rec, 'PTDT.Target')
    if get_int(pick.rec, 'PTDT.Type', -1) != 1 or pick.ctx.sig_of_base(spell) != SPELL_SIG:
        return None
    return cast_inputs(pick, make_inputs)
