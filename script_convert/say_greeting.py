"""`Say Greeting` / `SayTo <target> Greeting`: the greeting topic of the quest that owns the speaker's lines.

See: docs/commentary/tes5_import_dialogue.md#scripted-greetings
"""

from tes5_import.dialogue.scripted_greetings import GREETING_PROPERTY, SCRIPTED_GREETING_GLOBAL


def say_greeting(ctx, call, ref: str) -> str:
    """The converted call speaking `ref`'s greeting, or '' when not exactly one quest owns its lines."""
    index = getattr(ctx.xref, 'greetings', None) if ctx.xref else None
    if index is None:
        return ''
    owners = ctx.xref.script_owner_actors(ctx.sc.edid or '')
    own_quests = [int(fid, 16) for fid in owners if ctx.xref.record_type.get(fid) == 'QUST']
    quests = {index.quest_for(speaker, own_quests) for speaker in _speakers(ctx.xref, call.ref, owners)} - {''}
    if len(quests) != 1:
        return ''
    prop = GREETING_PROPERTY.format(quests.pop())
    ctx.sc.property_refs[prop] = 'Topic'
    ctx.sc.property_refs[SCRIPTED_GREETING_GLOBAL] = 'GlobalVariable'
    return f'TES4Polyfill.SayGreeting({ref}, {prop}, {SCRIPTED_GREETING_GLOBAL})'


def _speakers(xref, receiver, owners) -> list:
    """Source FormIDs the call speaks through: the named reference's base, else the script's own records."""
    if not receiver:
        return [int(fid, 16) for fid in owners]
    fid = xref.edid_to_formid.get(receiver.lower(), '')
    return [int(xref.record_base.get(fid, '') or fid, 16)] if fid else []
