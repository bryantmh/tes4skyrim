"""What Cyrus says outside a talk: of an item he examines, and in a fight.

See: docs/commentary/tes_runtime_player_voice.md#remarks
"""

from .redguard_actors import CYRUS
from .redguard_items import GOLD, description_tags
from .redguard_shouts import load_taunts

#: COMBAT.INI's taunt types that Redguard asks of Cyrus, by the moment LegacyRuntime knows.
MOMENTS = {2: 'hurt', 4: 'blocked', 6: 'dying', 10: 'unarmedMan', 11: 'unarmedWoman'}


def _taunts(run, people) -> dict:
    """{moment: his taunts' tags in COMBAT.INI's order}."""
    him = people.own[CYRUS]
    listed = load_taunts(run.library.files.read('combat.ini').decode('latin1'))
    tags = {tag.lower(): tag for tag in run.library.rtx_entries()}
    out = {}
    for index in range(him.first_taunt, him.first_taunt + people.value(him, 'attr_num_taunts')):
        kind, label = listed.get(index, (None, ''))
        if kind in MOMENTS and label in tags:
            out.setdefault(MOMENTS[kind], []).append(tags[label])
    return out


def _peaceful(people) -> dict:
    """{NPC_ FormID: whether a woman} of everyone he does not strike (attr_npc)."""
    return {people.made[script]: bool(people.value(actor, 'attr_woman')) for script, actor in people.own.items()
            if script in people.made and script != CYRUS and people.value(actor, 'attr_npc')}


def remarks(run, people, items: dict) -> dict:
    """His remarks as LegacyRuntime's sidecar has them, each line by its RTX tag; `items` is ITEM.INI's."""
    entries = run.library.rtx_entries()
    said = {index: tags for index, fields in items.items()
            if (tags := [t for t in description_tags(entries, index, fields) if entries[t].audio_len])}
    forms = {}
    for index, tags in said.items():
        form = people.items[index][0]
        forms.setdefault(f'Skyrim:{GOLD}' if form == GOLD else form, tags)
    return {'items': forms, 'shown': {str(index): tags for index, tags in said.items()},
            'taunts': _taunts(run, people), 'peaceful': _peaceful(people),
            'silent': run.form_id('glob:RGCyrusSilent')}
