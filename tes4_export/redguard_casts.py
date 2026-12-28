"""Who casts a spell in Redguard's scenes, and what it looks like: copies of Skyrim's spells that are only seen.

See: docs/commentary/tes4_export_redguard.md#scripted-casts
"""
from .redguard_rig import CAST, RIGGED

#: The spells, in the order of the quest's aliases: EditorID, name, the Skyrim spell copied, whether its bolt is unseen.
CHANGE, SHOT, UNDO = range(3)
LOOKS = (('RGChangeSpell', 'Transformation', '0005AD5F', 0), ('RGShotSpell', 'Fireball', '00012FD0', 1),
         ('RGUndoSpell', 'Restoration', '0004DEE8', 0))
#: The animation group each person's script has him cast with, and the spell; N'Gasta's own body has its own cast.
CASTERS = {('JAGANVIR', 13): CHANGE, ('DRAM', 10): SHOT, **{(name, CAST): -1 for name in RIGGED}}
#: Skyrim's burst of a summoning, where a person comes or goes by magic.
SUMMONS = 'Skyrim:07CD55'


def cast_of(actor: str, group):
    """The spell `actor` casts with a pushed `group` (-1: his own body's cast), None for any other push."""
    return CASTERS.get((actor.upper(), group))


def write_casts(run) -> list:
    """Write the spells and the quest that has them cast; what TMRgState finds in its list of casts, in order."""
    spells = []
    for edid, name, copied, unseen in LOOKS:
        fid = run.form_id(f'spel:{edid.lower()}')
        run.out['XSPL'].append((fid, [f'EditorID={edid}', f'FULL={name}', f'Copied={copied}', f'UnseenBolt={unseen}']))
        spells.append(fid)
    quest = run.form_id('qust:rgscriptedcasts')
    run.out['XCST'].append((quest, ['EditorID=RGScriptedCasts', f'SpellCount={len(spells)}',
                                    *(f'Spell[{i}]={fid}' for i, fid in enumerate(spells))]))
    return [quest, *spells]
