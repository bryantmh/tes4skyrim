"""A quest's poll stands aside while its own result writes a reference's variable that both polls use."""
from types import SimpleNamespace

from script_convert.cross_ref import CrossRefGraph
from script_convert.stand_aside import aside_function, aside_waits, contested_writes, hand_over

HERDIR = {'FormID': '000AAAAA', 'SCTX': 'begin gamemode\\r\\nset SE05.HerdirTarget to TargetRef\\r\\nend'}
QUEST = {'FormID': '000BBBBB', 'SCTX': 'begin gamemode\\r\\nset SEHerdirRef.TargetRef to 0\\r\\n'
                                       ';set SEHerdirRef.CastSpell to 0\\r\\nend'}


def _graph() -> CrossRefGraph:
    """Herdir is placed and runs SEHerdirScript; SE05 runs SE05QuestScript."""
    xref = CrossRefGraph()
    xref.edid_to_formid.update(seherdirref='0001359E', se05='0001351B')
    xref.record_base['0001359E'] = '0001359D'
    xref.record_scri.update({'0001359D': '000AAAAA', '0001351B': '000BBBBB'})
    xref.record_type['0001351B'] = 'QUST'
    xref.script_formid_to_edid.update({'000AAAAA': 'SEHerdirScript', '000BBBBB': 'SE05QuestScript'})
    xref.contested_writes = contested_writes([HERDIR, QUEST], xref)
    return xref


def test_a_variable_both_polls_use_is_contested():
    """TargetRef counts; CastSpell is only in a comment of the quest's."""
    assert _graph().contested_writes == {('seherdirref', 'targetref'): {'TES4_SE05QuestScript'}}


def test_the_quests_own_result_calls_its_poll_aside_before_the_write():
    """Once, before the first contested write; a result of another quest is left alone."""
    lines = ['  SEHerdirRef.CastSpell = 0', '  SEHerdirRef.TargetRef = akSpeaker', '  SEHerdirRef.TargetRef = None']
    call = '  ((GetOwningQuest()) as TES4_SE05QuestScript).TES4_StandAside()'
    assert hand_over(lines, _graph(), '0001351B', 'GetOwningQuest()') == [lines[0], call, *lines[1:]]
    assert hand_over(lines, _graph(), '00099999', 'GetOwningQuest()') == lines


def test_only_the_contesting_quest_script_can_stand_aside():
    """SE05's script gets the function and the skip; Herdir's gets neither."""
    quest, herdir = (SimpleNamespace(sc=SimpleNamespace(edid=e), xref=_graph()) for e in ('SE05QuestScript', 'SEHerdirScript'))
    assert 'Function TES4_StandAside()' in aside_function(quest) and 'TES4_asideAt' in aside_waits(quest)[0]
    assert aside_function(herdir) == aside_waits(herdir) == []
