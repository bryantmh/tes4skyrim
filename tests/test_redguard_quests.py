"""Redguard's log as quests: where entries are filed, the stages they become, and the table's own consistency."""

from collections import defaultdict
from types import SimpleNamespace

import pytest

from tes4_export.redguard_quests import QuestLog
from tes5_import.dialogue.objective_text import OBJECTIVE_MAX_CHARS


def _log(tags=None) -> QuestLog:
    """The shipped table over an RTX of `tags` (every filed tag when None)."""
    run = SimpleNamespace(out=defaultdict(list), form_id=lambda key: key)
    log = QuestLog(run, {}, set())
    names = list(log.filed) if tags is None else tags
    return QuestLog(run, {tag: SimpleNamespace(text=f'ENTRY {tag}') for tag in names}, set())


def _quest(log: QuestLog, edid: str) -> dict:
    """The written keys of quest `edid`."""
    return next(dict(ln.split('=', 1) for ln in lines) for fid, lines in log.run.out['QUST'] if fid == f'qust:{edid}')


def test_a_stage_is_the_entry_s_place_in_the_rtx():
    """An entry's stage comes from the RTX index, whatever is asked first; one without text is no entry."""
    log = _log(['$082', '$001', '$077'])
    assert [log.entry(t) for t in ('$077', '$082', '$001')] == [(1, 30), (0, 10), (0, 20)]
    assert log.entry('zzzz') is None


def test_an_entry_the_table_does_not_file_fails():
    """A log entry with text that no quest holds stops the export instead of vanishing."""
    with pytest.raises(ValueError):
        _log(['$zzz']).entry('$zzz')


def test_every_entry_is_filed_once_and_every_name_resolves():
    """No tag in two places; objectives, `also` stages, texts and marks named by the table exist and fit the HUD."""
    log = _log()
    tags = [t for q in log.quests for t in (*q['steps'], *q['talk']) if not t.isdigit()]
    assert len(tags) == len(set(tags)) == 138
    for quest in log.quests:
        assert all(len(text) <= OBJECTIVE_MAX_CHARS for text in quest['objectives'].values())
        assert sum(bool(step.get('ends')) for step in quest['steps'].values()) == 1
        for step in quest['steps'].values():
            assert {str(n) for n in (*step.get('show', ()), *step.get('done', ()))} <= set(quest['objectives'])
            assert step.get('text', tags[0]) in tags
    names = [n for q in log.quests for s in q['steps'].values() for n in s.get('also', ())]
    for name in [*names, *log.item_marks.values(), *log.script_marks.values()]:
        quest, stage = log.mark(name)
        assert str(stage) in log.quests[quest]['steps']


def test_every_objective_shown_can_be_settled():
    """Each objective is shown by some stage, so none is dead; the quest's end settles what is left."""
    for quest in _log().quests:
        shown = {str(n) for step in quest['steps'].values() for n in step.get('show', ())}
        assert shown == set(quest['objectives'])


def test_a_step_writes_its_objectives_and_reaches_the_other_quest():
    """Delivering the amulet settles its objectives, asks for the fee and opens the escape from the catacombs."""
    log = _log()
    log.write()
    quest = _quest(log, 'RGQuestNgastasAmulet')
    stage = next(k.split('.')[0] for k, v in quest.items() if k.endswith('.Index') and v == str(log.stage('$018')))
    script = quest[f'{stage}.Log[0].ResultScript']
    for line in ('SetObjectiveCompleted RGQuestNgastasAmulet 2 1', 'SetObjectiveDisplayed RGQuestNgastasAmulet 3 1',
                 'SetStage RGQuestCatacombs 1'):
        assert line in script
    assert len(log.run.out['QUST']) == 13
    flags = [v for k, v in quest.items() if k.endswith('.Log[0].Flags')]
    assert flags.count('1') == 1


def test_a_script_call_marks_what_the_log_leaves_out():
    """Winning, the parrot's gold and the talisman have no entry: their script's own call reaches the mark."""
    log = _log()
    quest, stage = log.script_mark('EXTPALAC', 'RICHTONP', 'WonGame')
    assert (log.quests[quest]['name'], stage) == ('Raze the Palace', 3)
    assert log.script_mark('ISLAND', 'RICHTONP', 'WonGame') is None


def test_an_end_without_text_completes_its_quest_by_script():
    """A stage with no text and no script gets no fragment, so such an end carries its own CompleteQuest."""
    log = _log()
    log.write()
    for quest in log.quests:
        written = _quest(log, quest['id'])
        ends = [k for k, v in written.items() if k.endswith('.Log[0].Flags') and v == '1']
        scripted = [v for k, v in written.items() if k.endswith('ResultScript') and 'CompleteQuest' in v]
        assert len(ends) + len(scripted) == 1
        assert all(k.replace('Flags', 'Text') in written for k in ends)
