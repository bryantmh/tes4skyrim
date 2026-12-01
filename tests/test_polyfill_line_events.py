"""SayLine tells the runtime when it starts and stops waiting for a line to begin.

See: docs/commentary/headless_testing.md#a-line-starts-in-real-time
"""
import os

POLYFILL = os.path.join(os.path.dirname(__file__), '..', 'script_convert', 'static_scripts', 'TES4Polyfill.psc')


def say_line_body():
    """The text of TES4Polyfill.SayLine."""
    text = open(POLYFILL, encoding='utf-8').read()
    start = text.index('Float Function SayLine(')
    return text[start:text.index('EndFunction', start)]


def test_the_wait_for_a_line_is_bracketed_by_the_two_events():
    """The ask precedes the Say and the settle follows the wait, before the length is read."""
    body = say_line_body()
    asked = body.index('SendModEvent("TES4LineAsked")')
    said = body.index('a.Say(akTopic)')
    settled = body.index('SendModEvent("TES4LineSettled")')
    length = body.index('Float len = a.GetActorValue("Variable09")')
    assert asked < said < settled < length
