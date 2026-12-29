"""The events of the script engine (TMRgSoup), which every converted script declares for itself.

A save keeps the events running when it is made. Skyrim drops one whose script a later build no longer has, but goes on
with one a script only inherits, and crashes: its object is gone.
See: docs/commentary/tes4_export_redguard.md#own-events
"""
import re
from functools import lru_cache
from pathlib import Path

ENGINE = Path(__file__).with_name('redguard_engine')
_EVENT = re.compile(r'^Event (\w+)\((.*)\)', re.M)


@lru_cache(maxsize=None)
def own_events() -> tuple:
    """The lines declaring each event of TMRgSoup, handing it on to TMRgSoup."""
    lines = []
    for name, arguments in _EVENT.findall((ENGINE / 'TMRgSoup.psc').read_text(encoding='utf-8')):
        given = ', '.join(argument.split()[1] for argument in arguments.split(',') if argument.strip())
        lines += [f'Event {name}({arguments})', f'  Parent.{name}({given})', 'EndEvent', '']
    return tuple(lines)
