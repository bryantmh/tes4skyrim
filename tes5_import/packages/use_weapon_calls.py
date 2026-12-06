"""The FO3/FNV `UseWeapon` call sites, scanned once from the export so the importer's pool and the script converter agree.

See: docs/commentary/script_convert.md#useweapon-is-a-package
"""
import re
from collections import defaultdict

from ..dialogue.say_topics import collect_script_texts, script_lines

#: Aliases per slot: shooter (carries the package), spot, target.
SLOT_ALIASES = 3

#: Most slots one call shape gets: as many actors as can run it at once.
_MAX_SLOTS = 8

#: Numeric arguments after weapon, source, target: rounds, volley, always hit, no damage, crouch (ExtractArgs defaults).
_NUMBER_DEFAULTS = (0, 1, 1, 0, 0)

_CALL_RE = re.compile(r'^\s*(?:"?(\w+)"?\s*\.\s*)?useweapon\b[\s,]*(.*)$', re.IGNORECASE)


def use_weapon_key(shooter: str, args: list) -> str:
    """`shooter|weapon|rounds|volley|alwayshit|nodamage|crouch` of one call; a non-number argument takes its default."""
    numbers = []
    for i, default in enumerate(_NUMBER_DEFAULTS):
        tok = (args[3 + i] if 3 + i < len(args) else '').strip(' \t,"')
        numbers.append(str(int(tok)) if tok.lstrip('-').isdigit() else str(default))
    weapon = (args[0] if args else '').strip(' 	,"').lower()
    return '|'.join([(shooter or '').strip('"').lower(), weapon] + numbers)


def build_use_weapon_slots(by_type: dict) -> dict:
    """{use_weapon_key: (first alias id, slot count)}; a slot spans SLOT_ALIASES aliases."""
    counts = defaultdict(int)
    for line in script_lines(collect_script_texts(by_type)):
        m = _CALL_RE.match(line)
        if m:
            counts[use_weapon_key(m.group(1), re.split(r'[\s,]+', m.group(2).strip()))] += 1
    slots, first = {}, 0
    for key in sorted(counts):
        n = min(counts[key], _MAX_SLOTS)
        slots[key] = (first, n)
        first += n * SLOT_ALIASES
    return slots
