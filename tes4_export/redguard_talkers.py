"""Redguard's things that talk (Gerrick's parrot, the goblins' password door) as talking activators.

A prop whose script has a menu, and no actor speaks for it, stands on a TACT of its model: Skyrim's dialogue holds its
talk (redguard_dialogue) as it does a person's.
See: docs/commentary/tes4_export_redguard.md#talkers
"""

from .record_types.common import escape_value
from .redguard_additions import line_value
from .redguard_dialogue import sanitize
from .redguard_script import activate_labels, thing_named

#: The race and sex whose voice type a talking thing's recordings are filed under.
VOICE = ('redguard', False)


def export_talkers(run, people, scenes) -> None:
    """Stand every prop that talks on a TACT of its own, as a new reference, and let the dialogue know it as a speaker.

    See: docs/commentary/tes4_export_redguard.md#talkers-new-reference
    """
    places = {fid: at for at, (fid, _) in enumerate(run.out['REFR'])}
    refs, stats = dict(run.out['REFR']), dict(run.out['STAT'])
    add = run.library.function_id('menuAddItem')
    for scene in scenes:
        talking = {call.actor.upper() for call in run.library.calls(scene) if call.function == add}
        for index, item in enumerate(run.library.scene(scene).objects):
            script = item.script.upper()
            key = f'{scene}:mpob:{index}'.lower()
            lines = refs.get(run.derived.get(key))
            if script not in talking or script in people.made or not lines:
                continue
            people.made[script], people.voices[script] = _talker(run, scene, script, stats[line_value(lines, 'NAME')]), VOICE
            lines[0] = f'NAME={people.made[script]}'
            at = places[run.derived[key]]
            run.derived[key] = run.form_id(f'talk:{scene}:{script}')
            run.out['REFR'][at] = (run.derived[key], lines)
            print(f'[Redguard.esm] Talks: {scene} {script}')


def _talker(run, scene: str, script: str, stat: list) -> str:
    """The TACT of a talking prop, named by its activation label; its FormID."""
    fid = run.form_id(f'tact:{script}')
    name = thing_named(activate_labels(run.library, scene, script)) or script.title()
    run.out['TACT'].append((fid, [f'EditorID=RGTalk{sanitize(script)}', f'FULL={escape_value(name)}',
                                  f'Model.MODL={line_value(stat, "Model.MODL")}', f'VoiceRace={VOICE[0].title()}']))
    return fid
