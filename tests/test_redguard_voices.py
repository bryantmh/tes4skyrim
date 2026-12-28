"""Redguard's spoken lines outside the usual talk: those said to a woman, Cyrus's remarks, and the fighters' shouts."""

import json
from types import SimpleNamespace

from tes4_export import redguard_gremlin
from tes4_export.record_types.morrowind_bark_conditions import ctda
from tes4_export.redguard_her import FEMALE, GET_PC_IS_SEX, HER_LINES, MALE, HerLines, her_words
from tes4_export.redguard_items import GOLD, description_tags
from tes4_export.redguard_remarks import remarks
from tes4_export.redguard_shouts import load_taunts

COMBAT = """[taunt00]
type = 2
rtx_label = ouch   ; hurt
[taunt01]
type = 4
rtx_label = Ha!!
[taunt02]
type = 0
rtx_label = fght
"""


def test_her_words_keep_the_capital_and_whole_words():
    """Only the whole word changes, and it starts a sentence as his did."""
    assert her_words('Sir, the sirens. Yes, sir.', [['sir', "ma'am"]]) == "Ma'am, the sirens. Yes, sir."
    assert her_words('He is a brave man.', [['he', 'she'], ['man', 'woman']]) == 'She is a brave woman.'


def test_every_listed_change_is_a_pair_of_different_words():
    """The table holds pairs, none of which changes nothing."""
    table = json.loads(HER_LINES.read_text('utf-8'))
    assert table and all(his.strip() and his != her for changes in table.values() for his, her in changes)


def _her(tmp_path, infos: list) -> HerLines:
    """The female lines of an export with one line that changes and no recording of it."""
    her = object.__new__(HerLines)
    run = SimpleNamespace(out={'INFO': infos}, form_id=lambda key: 'AA' + key[-6:],
                          meshes=tmp_path / 'meshes')
    her.run, her.texts, her.tags, her.voices, her.files = run, {'ab1a': "Yes, ma'am."}, {'yessir': 'ab1a'}, {}, {'02000001': []}
    return her


def test_a_line_that_changes_is_split_by_the_players_sex(tmp_path, monkeypatch):
    """His keeps the words and asks for a man; hers follows it, asks for a woman and is silent without a recording."""
    monkeypatch.setattr('tes4_export.redguard_her.voice_root', lambda run: tmp_path)
    test = ctda(1, 5)
    infos = [('02000001', ['ConditionCount=1', f'Condition[0].Raw={test}', 'Response[0].ResponseText=Yes, sir.']),
             ('02000002', ['ConditionCount=0', 'Response[0].ResponseText=No.'])]
    assert _her(tmp_path, infos).write([('02000001', 7)]) == [('02000001', 7), ('AA000001', 7)]
    (_, his), (twin, hers), (_, other) = infos
    assert his[:3] == ['ConditionCount=2', f'Condition[0].Raw={test}', f'Condition[1].Raw={ctda(GET_PC_IS_SEX, MALE)}']
    assert hers[2] == f'Condition[1].Raw={ctda(GET_PC_IS_SEX, FEMALE)}' and twin == 'AA000001'
    assert "Response[0].ResponseText=Yes, ma'am." in hers and 'Response[0].Silent=1' in hers
    assert other == ['ConditionCount=0', 'Response[0].ResponseText=No.']


def test_a_taunt_is_a_type_and_a_line():
    """A section's comment and the tag's case are no part of it."""
    assert load_taunts(COMBAT) == {0: (2, 'ouch'), 1: (4, 'ha!!'), 2: (0, 'fght')}


def test_a_journal_says_its_pages():
    """An item of the engine's list says that list, any other its description, whatever the tag's case."""
    rtx = dict.fromkeys(['cikj', 'ny01', 'ny02', 'Cisw'])
    assert description_tags(rtx, 55, {'description': 'xxxx'}) == ['cikj', 'ny01', 'ny02']
    assert description_tags(rtx, 1, {'description': 'cisw'}) == ['Cisw']
    assert description_tags(rtx, 9, {}) == []


def test_cyrus_remarks():
    """His own taunts by moment, his items by form with gold as Skyrim's, and the people he does not strike."""
    entries = {tag: SimpleNamespace(audio_len=9) for tag in ('ouch', 'Ha!!', 'fght', 'cigd', 'cisw')}
    library = SimpleNamespace(rtx_entries=lambda: entries,
                              files=SimpleNamespace(read=lambda _: COMBAT.encode('latin1')))
    run = SimpleNamespace(library=library, form_id=lambda key: key)
    values = {'CYRUS': {'attr_num_taunts': 3, 'attr_npc': 1}, 'SIONA': {'attr_npc': 1, 'attr_woman': 1}, 'DRAM': {}}
    people = SimpleNamespace(own={name: SimpleNamespace(first_taunt=0, name=name) for name in values},
                             made={name: f'02{name}' for name in values},
                             value=lambda actor, name: values[actor.name].get(name, 0),
                             items={1: ('02000001', 'Sabre'), 2: (GOLD, 'Gold001'), 7: ('02000001', 'Sabre')})
    said = remarks(run, people, {1: {'description': 'cisw'}, 2: {'description': 'cigd'}, 7: {'description': 'cisw'}})
    assert said['taunts'] == {'hurt': ['ouch'], 'blocked': ['Ha!!']}
    assert said['items'] == {'02000001': ['cisw'], f'Skyrim:{GOLD}': ['cigd']} and set(said['shown']) == {'1', '2', '7'}
    assert said['peaceful'] == {'02SIONA': True}


def test_the_gremlin_moves_as_a_man():
    """His ability gives back what his height takes: the jump as a percentage, the pace as points above 100."""
    keys = dict(line.split('=', 1) for line in redguard_gremlin.man_sized())
    percent = round(100 / redguard_gremlin.HEIGHT)
    assert keys['EffectCount'] == '2' and keys['Effect[0].Magnitude'] == str(percent)
    assert (keys['Effect[1].EFID'], keys['Effect[1].Magnitude']) == ('TESPace', str(percent - 100))
