"""FO3/FNV talking activators' parting greetings, said by a scene.

Skyrim opens no dialogue for a greeting flagged Goodbye. An actor still speaks it; a talking activator says nothing, so
Rivet City's intercom never extended its bridge. Such a line moves from GREETING to a scene topic of its activator,
whose `TES4_TalkerGreets` script plays the scene when the activation opened no Dialogue Menu.

See: docs/commentary/tes5_import_dialogue.md#talker-goodbye-greetings
"""

from ..base.conditions import read_getisid_fids
from ..base.master_export import with_masters
from ..base.object_scripts import add_object_script
from ..base.text_reader import export_formid, get_formid, get_int, get_str, unescape_value
from ..overrides.vmad_swap import SCRIPT_ADDED_KEY
from ..record_types.talking_activator_falloutnv import tact_voice
from .goodbye_fallback import GOODBYE_FLAG
from .scripted_greetings import say_greeting_receivers

#: The script of an activator with parting greetings, beside any of its own.
TALKER_SCRIPT = 'TES4_TalkerGreets'


def _said_by_script(by_type: dict) -> set:
    """The activators a script's `Say Greeting` speaks through: their lines stay in GREETING, where the script says them."""
    bases = {get_str(ref, 'EditorID').lower(): get_formid(ref, 'NAME') for ref in by_type.get('REFR', ())}
    found = set()
    for script in by_type.get('SCPT', ()):
        for receiver in say_greeting_receivers(unescape_value(get_str(script, 'SCTX'))):
            found |= ({bases.get(receiver, 0)} if receiver else
                      {get_formid(tact, 'FormID') for tact in by_type.get('TACT', ())
                       if get_formid(tact, 'SCRI') == get_formid(script, 'FormID')})
    return found


def _parting_lines(by_type: dict, masters) -> dict:
    """{voiced TACT FormID: its own Goodbye-flagged GREETING lines}, for those only that activator says."""
    dials = with_masters(by_type, masters, 'DIAL')
    greetings = {fid for fid, dial in dials.items() if get_str(dial, 'EditorID').upper() == 'GREETING'}
    talkers = {get_formid(rec, 'FormID') for rec in by_type.get('TACT', ()) if tact_voice(rec)} - _said_by_script(by_type)
    found = {}
    for info in by_type.get('INFO', ()) if talkers else ():
        if (info.get('ParentDIAL') not in greetings or info['FormID'] in masters
                or not get_int(info, 'DATA.Flags') & GOODBYE_FLAG):
            continue
        speakers = read_getisid_fids(info, positive_only=True)
        if len(speakers) == 1 and speakers <= talkers:
            found.setdefault(min(speakers), []).append(info)
    return found


def move_parting_greetings(by_type: dict, masters, writer) -> list:
    """[(TACT, its EditorID, its scene topic)] of the activators with parting greetings, whose lines move to that topic.

    The lines stand in the order the source asks them: by their quest's priority, then as authored.
    """
    masters = masters or {}
    found = _parting_lines(by_type, masters)
    if not found:
        return []
    ranks = {fid: -get_int(quest, 'DATA.Priority') for fid, quest in with_masters(by_type, masters, 'QUST').items()}
    names = {get_formid(rec, 'FormID'): get_str(rec, 'EditorID') for rec in by_type['TACT']}
    talkers, moved = [], []
    for tact, lines in found.items():
        topic = writer.derive_formid('TALKER_GREETING_DIAL', export_formid(tact))
        talkers.append((tact, names[tact], topic))
        by_type.setdefault('DIAL', []).append({
            'Signature': 'DIAL', 'FormID': export_formid(topic), 'EditorID': f'{names[tact]}Parting', 'RecordFlags': '0',
            'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': lines[0].get('QSTI.Quest', '0')})
        for line in sorted(lines, key=lambda rec: ranks.get(rec.get('QSTI.Quest'), 0)):
            line['ParentDIAL'] = export_formid(topic)
            moved.append(line)
    taken = {id(line) for line in moved}
    by_type['INFO'] = [rec for rec in by_type['INFO'] if id(rec) not in taken] + moved
    print(f"  Talking activators' parting greetings: {len(moved)} lines of {len(talkers)} activators said by scenes")
    return talkers


def attach_talker_scripts(by_type: dict, scenes: dict) -> None:
    """Puts TES4_TalkerGreets on each activator of `scenes` ({TACT: SCEN}); run after build_object_script_plan."""
    for rec in by_type.get('TACT', ()):
        tact = get_formid(rec, 'FormID')
        if tact in scenes:
            rec[SCRIPT_ADDED_KEY] = TALKER_SCRIPT
            add_object_script(tact, TALKER_SCRIPT, {'Parting': scenes[tact]})
