"""A line whose result sets a stage that waits for a spoken line runs that result beside the conversation, not in it.

See: docs/commentary/script_convert.md#a-result-that-waits-for-a-say
"""
import re

from tes5_import.base.text_reader import unescape_value

#: `set T to [ref.]Say[To]` in TES4 source, which a stage fragment waits for (converter._say_may_block).
_TIMED_SAY = re.compile(r'\bset\s+[\w.]+\s+to\s+(?:\w+\.)?say(?:to)?\b', re.I)
#: `setstage Quest N` in TES4 source.
_SETSTAGE = re.compile(r'\bsetstage\s+(\w+)[\s,]+(\d+)', re.I)
_COMMENT = re.compile(r';.*')
#: The function that holds the result when OnBegin's own stack runs it.
_RESULT = 'TES4_Result'


def _code(script: str) -> str:
    """TES4 source, as exported or unescaped already, without its comments."""
    return _COMMENT.sub('', unescape_value(script))


def saying_stages(rec: dict) -> set:
    """The stage indices of a QUST record whose result sets a timer to the length of a line said there."""
    stages = set()
    for i in range(int(rec.get('StageCount') or 0)):
        for j in range(int(rec.get(f'Stage[{i}].LogCount') or 0)):
            if _TIMED_SAY.search(_code(rec.get(f'Stage[{i}].Log[{j}].ResultScript', ''))):
                stages.add(int(rec.get(f'Stage[{i}].Index') or 0))
    return stages


def waits_for_say(result: str, stages: dict) -> bool:
    """Whether a result script sets one of the saying `stages` (lowercased quest EditorID -> stage indices)."""
    return any(int(stage) in stages.get(quest.lower(), ()) for quest, stage in _SETSTAGE.findall(_code(result)))


def beside_talk(begin: list, end: list, wait: float) -> list:
    """The fragments of such a line: OnEnd only reports, and OnBegin then runs the result (after `wait` s at the latest).

    The line counts as ended before its result, whose own line waits for that.
    Another response of the same line begins it again and changes nothing.
    See: docs/commentary/script_convert.md#a-result-that-waits-for-a-say
    """
    at = next(i for i, line in enumerate(end) if 'TES4Polyfill.LineEnded(' in line)
    begun = [begin[0], '  If TES4_talking', '    Return', '  EndIf', '  TES4_talking = True', '  TES4_ended = False',
             *begin[1:-2], '  Float TES4_left = %g' % wait,
             '  While !TES4_ended && TES4_left > 0.0', '    Utility.Wait(0.1)', '    TES4_left -= 0.1', '  EndWhile',
             '  TES4_talking = False', f'  {_RESULT}(akSpeakerRef)', *begin[-2:]]
    result = [f'Function {_RESULT}(ObjectReference akSpeakerRef)', end[at], *end[1:at], *end[at + 1:]]
    return ['Bool TES4_talking', 'Bool TES4_ended', '', *begun, end[0], '  TES4_ended = True', 'EndFunction', '', *result]
