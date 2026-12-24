"""An actor's scripted touch cast as a Travel package that ends in the cast, handed out through an alias pool.

Oblivion walks the caster up to the target first. One start-game quest owns a pool per (caster, spell, target): a
Travel to the target whose OnEnd fragment (`TES4_TouchCast`) casts the spell and empties the alias.

See: docs/commentary/script_convert.md#a-scripted-touch-cast-walks-to-its-target
"""
from script_convert.constants import TOUCH_CAST_QUEST
from script_convert.pipeline import build_vmad_package_fragment
from .converter import Inputs, PLAYER_FID, SPEED_RUN, build_location, build_pkdt
from .force_flee import ref_resolver
from .templates import TRAVEL
from ..dialogue.force_greets import pool_quest, template_package
from ..record_types.common import pack_subrecord

#: derive_formid sites.
_QUEST_SITE, _PACK_SITE = 'TOUCH_CAST_QUST', 'TOUCH_CAST_PACK'

#: The package's fragment script.
_SCRIPT = 'TES4_TouchCast'

#: How near the target the walk ends: inside Oblivion's fMagicDefaultTouchDistance (256), clear of the target's body.
_ARRIVE_WITHIN = 200

#: PLDT type 0: near a reference.
_NEAR_REF = 0


def write_touch_cast_quest(writer, slots: dict, by_type: dict, master_index=None) -> int:
    """Mint the TES4TouchCasts quest and one PACK per alias of `slots`; 0 without call sites."""
    if not slots:
        return 0
    resolve = ref_resolver(by_type, master_index)
    quest_fid = writer.derive_formid(_QUEST_SITE, TOUCH_CAST_QUEST)
    pkdt = build_pkdt(0, SPEED_RUN, 0)
    pack_fids = []
    for key, (first, count) in slots.items():
        _caster, spell, target = key.split('|')
        spell_fid = resolve(('SPEL',), spell)
        target_fid = PLAYER_FID if target in ('player', 'playerref') else resolve(('REFR', 'ACHR', 'ACRE'), target)
        inputs = Inputs(TRAVEL)
        inputs.set('location', build_location(_NEAR_REF, target_fid, _ARRIVE_WITHIN))
        for n in range(count):
            fid = writer.derive_formid(_PACK_SITE, (key, n))
            vmad = build_vmad_package_fragment(_SCRIPT, {'Slot': ('int', first + n)},
                                               {'What': spell_fid, 'Target': target_fid})
            writer.add_record('PACK', template_package(f'TES4TouchCast_{key.replace("|", "_")}_{n}', fid, quest_fid,
                                                       inputs, pkdt, pack_subrecord('VMAD', vmad)))
            pack_fids.append(fid)
    writer.add_record('QUST', pool_quest(quest_fid, TOUCH_CAST_QUEST, 'TES4 Touch Casts', pack_fids))
    return quest_fid
