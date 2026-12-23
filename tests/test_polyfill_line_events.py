"""SayLine tells the runtime when it starts and stops waiting for a line to begin.

See: docs/commentary/headless_testing.md#a-line-starts-in-real-time
"""
import os

POLYFILL = os.path.join(os.path.dirname(__file__), '..', 'script_convert', 'static_scripts', 'TES4Polyfill.psc')


def body_of(function):
    """The text of one TES4Polyfill function."""
    text = open(POLYFILL, encoding='utf-8').read()
    start = text.index(f'Float Function {function}(')
    return text[start:text.index('EndFunction', start)]


def test_the_wait_for_a_line_is_bracketed_by_the_two_events():
    """The ask precedes the Say, and the wait that follows it settles before it reads the length."""
    say = body_of('SayLine')
    asked = say.index('SendModEvent("TES4LineAsked")')
    said = say.index('a.Say(akTopic)')
    assert asked < said < say.index('Float len = _AwaitLineStart(a)')
    wait = body_of('_AwaitLineStart')
    settled = wait.index('SendModEvent("TES4LineSettled")')
    assert wait.index('EndWhile') < settled < wait.index('Return a.GetActorValue("Variable09")')
