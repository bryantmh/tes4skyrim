"""A line whose result sets a stage that says a line of its own must not hold the conversation open."""
from script_convert.spoken_stage import beside_talk, saying_stages, waits_for_say

QUEST = {'StageCount': '2', 'Stage[0].Index': '50', 'Stage[0].LogCount': '1',
         'Stage[0].Log[0].ResultScript': '; start\nset SE06.timer to SEKanehRef.sayTo WardenREF Shout 1',
         'Stage[1].Index': '51', 'Stage[1].LogCount': '1',
         'Stage[1].Log[0].ResultScript': '; set T to say X\nWardenREF.sayTo SEKanehRef Shout'}


def test_only_a_timed_say_makes_a_saying_stage():
    """A bare SayTo and a comment do not wait for their line."""
    assert saying_stages(QUEST) == {50}


def test_an_escaped_record_reads_the_same():
    """The cross-reference scan hands records over with their line breaks still escaped."""
    raw = {key: value.replace('\n', '\\r\\n') for key, value in QUEST.items()}
    assert saying_stages(raw) == {50}


def test_a_result_waits_when_it_sets_a_saying_stage():
    """The quest's name is matched in any case; another stage of it does not count."""
    stages = {'se06': {50}}
    assert waits_for_say(r'setstage SE06 50', stages)
    assert not waits_for_say(r'setstage SE06 51', stages)
    assert not waits_for_say(r'; setstage SE06 50', stages)


def test_the_end_only_reports_and_the_begin_runs_the_result():
    """OnEnd holds the open menu until it returns, so it does nothing slow; the line has ended before its result."""
    begin = ['Function Fragment_1(ObjectReference akSpeakerRef)', '  Began()', 'EndFunction', '']
    end = ['Function Fragment_0(ObjectReference akSpeakerRef)', '  Q.SetStage(50)',
           '  TES4Polyfill.LineEnded(akSpeakerRef, 5)', '  Done()', 'EndFunction', '']
    text = '\n'.join(beside_talk(begin, end, 8.25))
    on_end = text[text.index('Function Fragment_0'):text.index('Function TES4_Result')]
    assert 'SetStage' not in on_end and 'TES4_ended = True' in on_end
    result = text[text.index('Function TES4_Result'):]
    assert result.index('LineEnded') < result.index('SetStage') < result.index('Done()')
    assert 'TES4_Result(akSpeakerRef)' in text[:text.index('Function Fragment_0')]
