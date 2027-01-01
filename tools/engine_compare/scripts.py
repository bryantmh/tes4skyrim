"""A source plugin's scripts as the engine runs them: their compiled bytes, variables and referenced forms.

See: docs/plans/converter_confidence.md#commands
"""
import mmap
import re
import struct
import subprocess
from collections import namedtuple
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS
from tes4_export.tes4_reader import (
    detect_header_size, get_all_subrecords, get_string, read_file, read_group_records)
from tools.engine_compare.build import ROOT, host
from tools.engine_compare.people import SCRIPTED, number

#: One script; `refs` are (form, variable) in the order the bytes number them, `names` {variable: (name, whole number)}.
Script = namedtuple('Script', 'fid edid quest data refs names')

#: What the runner did: the lines it wrote, each split into words, and whether it reached the end.
Trace = namedtuple('Trace', 'lines finished')


#: The engine's form types in its own order, from the table its save code uses.
_TYPES = re.findall(r'{ [0-9]+, "(....)", 0 }', (ROOT / 'references/tes4decomp/src/TESShared/TESForm.cpp').read_text('utf-8'))

#: The engine's number of each record type.
FORM_TYPES = {sig: number for number, sig in enumerate(_TYPES)}

QUEST, REFERENCE, PLAYER = FORM_TYPES['QUST'], FORM_TYPES['REFR'], 0x14

#: The words of the compiled bytes that start a block, set a variable, and name the object of the command after them.
_BEGIN, _SET, _REFERENCE_CALL = 0x10, 0x15, 0x1C

#: The types of a placed object or person.
_PLACED = {FORM_TYPES[sig] for sig in ('REFR', 'ACHR', 'ACRE')}


def script_of(record) -> Script:
    """One SCPT record."""
    parts = {sub.type: sub for sub in record.subrecords}
    refs = tuple((number, 0) if sub.type == 'SCRO' else (0, number) for sub in record.subrecords
                 if sub.type in ('SCRO', 'SCRV') for number in struct.unpack('<I', sub.data))
    variables = zip((sub.data for sub in record.subrecords if sub.type == 'SLSD'), get_all_subrecords(record, 'SCVR'))
    names = {struct.unpack_from('<I', data)[0]: (get_string(name), bool(data[16])) for data, name in variables}
    quest = 'SCHR' in parts and bool(parts['SCHR'].data[16])
    return Script(record.form_id, get_string(parts['EDID']), quest, parts['SCDA'].data if 'SCDA' in parts else b'', refs, names)


def _commands(script: Script):
    """(word, arguments) of each command of the compiled bytes."""
    at = 0
    while at + 4 <= len(script.data):
        kind, size = struct.unpack_from('<HH', script.data, at)
        if kind == _REFERENCE_CALL:
            at += 4
            kind, size = struct.unpack_from('<HH', script.data, at)
        yield kind, script.data[at + 4:at + 4 + size]
        at += 4 + size


def blocks_of(script: Script) -> set:
    """The numbers of the blocks a script has."""
    return {struct.unpack_from('<H', arguments)[0] for kind, arguments in _commands(script) if kind == _BEGIN}


def filled_by(script: Script) -> set:
    """The numbers of a script's variables that it sets itself."""
    return {struct.unpack_from('<H', arguments, 1)[0] for kind, arguments in _commands(script)
            if kind == _SET and arguments[:1] in (b'f', b'l', b's')}


def form_types(plugin: Path) -> dict:
    """{FormID: the engine's form type number} of every record of a plugin."""
    return {r.form_id: FORM_TYPES[r.type] for r in read_file(str(plugin), parse_subs=False)[1] if r.type in FORM_TYPES}


def scripts_in(plugin: Path) -> list:
    """Every script of a plugin."""
    with open(plugin, 'rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return [script_of(r) for r in read_group_records(data, len(data), detect_header_size(data), b'SCPT')]


def run(name: str, questions: list) -> list:
    """One Trace per question, each the lines that set up and start one run."""
    text = '\n'.join(line for question in questions for line in question) + '\n'
    done = subprocess.run([host(name)], input=text, capture_output=True, text=True, encoding='cp1252', **POPEN_FLAGS)
    out, lines = [], []
    for line in done.stdout.splitlines():
        if line.startswith('DONE'):
            out.append(Trace(lines, line == 'DONE 1'))
            lines = []
        else:
            lines.append(line.split())
    if done.returncode or len(out) != len(questions):
        raise RuntimeError(f'the {name} host stopped after {len(out)} of {len(questions)} runs: {lines[-1:]} {done.stderr[-300:]}')
    return out


class Library:
    """The scripts of a source plugin, and which script each quest and placed object runs."""

    def __init__(self, plugin: Path, source):
        """Read the plugin's bytes; `source` is the same plugin's export."""
        self.scripts = {script.fid: script for script in scripts_in(plugin)}
        self.types = form_types(plugin)
        self.owners = {fid: number(r, 'SCRI') for fid, r in source.quests.items()}
        named = {form for script in self.scripts.values() for form, _ in script.refs if form}
        placed = {form for form in named if self.types.get(form) in _PLACED}
        bases = {form: source.placed[form][0] for form in placed if form in source.placed}
        bases |= source.bases_of(placed - bases.keys())
        carried = {number(r, 'FormID'): number(r, 'SCRI') for kind in SCRIPTED for r in source.records(kind)}
        self.owners |= {form: carried.get(base, 0) for form, base in bases.items()}

    def variables(self, form: int) -> dict:
        """The variables of the script a quest or placed object runs."""
        script = self.scripts.get(self.owners.get(form, 0))
        return script.names if script else {}

    def setup(self, script: Script, owner: int, known: dict, linked: int = 0) -> list:
        """The lines that load a script for `owner`; `known` {(form, variable): value} are the variables that are not 0.

        Its own reference variables hold `linked`, but for those it never fills.
        """
        lines = ['CLEAR', f'TYPE {owner:x} {(QUEST if script.quest else REFERENCE):x}']
        lines += [f'TYPE {form:x} {self.types[form]:x}' for form, _ in script.refs if form in self.types]
        lines.append(f'TYPE {PLAYER:x} {FORM_TYPES["ACHR"]:x}')
        for form, names in {owner: script.names, **{f: self.variables(f) for f, _ in script.refs if f != owner}}.items():
            lines += [f'VAR {form:x} {i:x} {int(whole)} {known.get((form, i), 0):.17g}' for i, (_, whole) in names.items()]
        held = [variable for _, variable in script.refs if variable in filled_by(script)] if linked else []
        lines = [line for line in lines if not any(line.startswith(f'VAR {owner:x} {variable:x} ') for variable in held)]
        lines += [f'FORMVAR {owner:x} {variable:x} {linked:x}' for variable in held]
        return lines + ['BYTES ' + script.data.hex(), *(f'REF {form:x} {variable:x}' for form, variable in script.refs)]
