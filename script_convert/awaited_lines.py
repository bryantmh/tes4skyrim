"""Lines that must be said: their result script sets a stage the speaking script tests, or one of their own quest's.

TES4's Say cut in on the speaker's own earlier line; Skyrim drops it, and the
stage never comes. Such a Say asks until its line begins.

See: docs/commentary/script_convert.md#a-line-the-script-waits-on
"""
import re

from tes5_import.base.text_reader import info_result_script

_SET_STAGE = re.compile(r'(?i)\bsetstage\s+(\w+)[\s,]+(\d+)')
_GET_STAGE = re.compile(r'(?i)\bgetstage(?:done)?\s+(\w+)\s*\)?\s*(?:==|>=|>)?\s*(\d+)')
#: A plain Say/SayTo statement: its receiver ('' = self), the SayTo target, the topic.
_SAY = re.compile(r'(?im)^\s*(?:(\w+)\.)?say(?:to\s+\w+)?[\s,]+"?(\w+)')


def _stages(pattern, text: str) -> set:
    """{(quest EditorID lower, stage)} the calls `pattern` finds in `text` name."""
    return {(quest.lower(), int(stage)) for quest, stage in pattern.findall(text)}


def _code(text: str) -> str:
    """`text` without its comments."""
    return re.sub(r';.*', '', text)


def _topic_stages(by_type: dict) -> tuple:
    """({topic EditorID (lower): the stages its lines' result scripts set}, {topic: the quests its lines belong to})."""
    names = {(r.get('FormID') or '').upper(): (r.get('EditorID') or '').strip().lower() for r in by_type.get('DIAL', ())}
    out, quests = {}, {}
    for rec in by_type.get('INFO', ()):
        topic = names.get((rec.get('ParentDIAL') or '').upper())
        if not topic:
            continue
        quests.setdefault(topic, set()).add((rec.get('QSTI.Quest') or '').upper())
        stages = _stages(_SET_STAGE, _code(info_result_script(rec)))
        if stages:
            out.setdefault(topic, set()).update(stages)
    return out, quests


def awaited_lines(by_type: dict) -> dict:
    """{script EditorID (lower): {topic (lower)}} for the plain Says that follow another by the same speaker.

    A topic several quests share (HELLO, a battle cry) is a bark, awaited only when the script tests its stage.
    """
    stages, quests = _topic_stages(by_type)
    out = {}
    for rec in by_type.get('SCPT', ()):
        text = _code(rec.get('SCTX') or '')
        said = [(who.lower(), topic.lower()) for who, topic in _SAY.findall(text)]
        speakers = [who for who, _ in said]
        tested = _stages(_GET_STAGE, text)
        topics = {topic for who, topic in said if speakers.count(who) > 1 and stages.get(topic)
                  and (len(quests[topic]) == 1 or stages[topic] & tested)}
        if topics:
            out[(rec.get('EditorID') or '').strip().lower()] = topics
    return out
