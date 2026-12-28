"""A plugin's script-extender event handlers, written into its export as the plain Fallout scripts and records that do the same.

xNVSE, JIP LN and JohnnyGuitar let a script hand the game a block of code to run later. Every later stage knows only
scripts, stages and dialogue results, so each block moves to where Fallout itself would run it.

See: docs/commentary/tes4_export_falloutnv.md#event-handlers
"""

import os
import re

from core.plugin_masters import master_dir, masters_from_export_header

from .record_types.common import escape_value

_RECORD = '---RECORD_BEGIN---\n'

#: `<head> (Begin Function { <parameters> }`, the block's lines, `End) <tail>`.
_BLOCK = re.compile(r'^(?P<pad>[ \t]*)(?P<head>[^;\n]*?)\(\s*Begin\s+Function\s*\{[^}\n]*\}[ \t]*(?:;[^\n]*)?\n'
                    r'(?P<body>.*?)^[ \t]*End\s*\)(?P<tail>[^\n]*)', re.I | re.M | re.S)

#: `[<who>.]AuxiliaryVariableSetFloat "*name" value` and its read; the `*` keeps a name out of the save.
_AUX_NAME = r'(?:\w+\.)?AuxiliaryVariable%sFloat\s+"\*?_?(?P<name>\w+)"'
_AUX_SET = re.compile(_AUX_NAME % 'Set' + r'[ 	]+(?P<value>[^\s;]+)', re.I)
_AUX_GET = re.compile(_AUX_NAME % 'Get', re.I)

#: `GetPipboyRadio == <station>`, either way round.
_HEARD = re.compile(r'GetPipboyRadio\s*==\s*(\w+)|(\w+)\s*==\s*GetPipboyRadio', re.I)

#: `<station>.SetRadio<setting> <value>`, a line of its own.
_STATION_SET = re.compile(r'^(?P<pad>[ \t]*)(?P<station>\w+)\.SetRadio(?P<setting>BroadcastType|PosRef|Radius|Static)'
                          r'[ \t]+(?P<value>[^\s;]+)[^\n]*\n', re.I | re.M)

#: The globals a station gets: how it broadcasts now (-1 as authored, else Fallout's range type), and whether it is heard.
_REACH, _LISTENED = 'TES4RadioReach', 'TES4RadioListened'

_GAME_MODE = re.compile(r'^[ \t]*Begin\s+GameMode\b.*?^[ \t]*End[ \t]*(?:;[^\n]*)?$', re.I | re.M | re.S)
#: What a script text must hold for `rewrite` to have work.
_HANDED_OVER = re.compile(r'EventHandler\s*(?:\d\s*)?\(|CallAfterSeconds|AuxiliaryVariable\w+Float|\.SetRadio\w+\s|GetPipboyRadio', re.I)

_NUMBER = re.compile(r'[\d.]+$')
_SCRIPT_NAME = re.compile(r'^[ \t]*(?:scn|scriptname)\b[^\n]*\n', re.I | re.M)


class HandlerScript:
    """One script being rewritten: its text, the variables it gains and what its GameMode block does each pass."""

    def __init__(self, text: str):
        """Start from the authored `text`."""
        self.text, self.variables, self.passes, self.said = text, [], [], []

    def rewrite(self) -> str:
        """The script without its handler blocks."""
        text = _BLOCK.sub(self._block, self.text)
        if self.passes:
            block = _GAME_MODE.search(text)
            end = text.rindex('\n', 0, block.end()) + 1
            text = text[:end] + ''.join(self.passes) + text[end:]
        name = _SCRIPT_NAME.search(text)
        return text[:name.end()] + ''.join(f'{v}\n' for v in self.variables) + text[name.end():] if name else text

    def _block(self, found) -> str:
        """What stands where a block was handed over; its code goes to `passes` or `said`."""
        words, tail = found['head'].split(), found['tail'].split(';')[0].split()
        command, body = words[0].lower() if words else '', found['body']
        if command == 'callafterseconds':
            return found['pad'] + self._delay(words[1], body)
        if command == 'setondialogtopiceventhandler':
            self.said.append((int(tail[1], 16), body))
            return ''
        if command == 'setonqueststageeventhandler':
            return found['pad'] + self._edge(f'GetStageDone {tail[1]} {tail[2]}', body)
        if command == 'setjohnnyonstartquesteventhandler':
            return found['pad'] + self._edge(f'GetQuestRunning {tail[1]}', body)
        return found[0]

    def _delay(self, seconds: str, body: str) -> str:
        """A timer the pass counts down; the statement that starts it."""
        name = f'TES4Delay{len(self.passes) + 1}'
        self.variables.append(f'float {name}')
        self.passes.append(f'if {name} > 0\nset {name} to {name} - GetSecondsPassed\nif {name} <= 0\n{body}endif\nendif\n')
        return f'set {name} to {seconds}'

    def _edge(self, read: str, body: str) -> str:
        """The pass runs `body` when `read` turns true; the statement that notes how it stands when the handler is set."""
        name = f'TES4Event{len(self.passes) + 1}'
        self.variables.append(f'short {name}')
        self.passes.append(f'if ({read}) != {name}\nset {name} to {read}\nif {name} == 1\n{body}endif\nendif\n')
        return f'set {name} to {read}'


def _field(record: str, key: str) -> str:
    """The value of `key` in one exported record's text, '' when it has none."""
    found = re.search(rf'^{re.escape(key)}=(.*)$', record, re.M)
    return found[1] if found else ''


def _plain(value: str) -> str:
    """An exported script's text with its line ends and tabs back."""
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '', 't': '\t'}.get(m[1], m[1]), value)


def _escaped(text: str) -> str:
    """Script text as the export writes it."""
    return escape_value(text.replace('\n', '\r\n'))


def _said_record(output_dir: str, masters: list, form: int, body: str) -> str:
    """The override of the master's dialogue line `form` that also runs `body` as the line begins; '' when it is missing."""
    name = masters[form >> 24] if form >> 24 < len(masters) else ''
    folder = master_dir(output_dir, name) if name else ''
    path = os.path.join(folder, 'INFO.txt')
    if not os.path.isfile(path):
        print(f'  WARNING: no export of {name or hex(form >> 24)}: the handler on its line {form:08X} is lost')
        return ''
    own = f'{len(masters_from_export_header(folder)):02X}{form & 0xFFFFFF:06X}'
    with open(path, encoding='utf-8') as f:
        record = next((r for r in f.read().split(_RECORD) if _field(r, 'FormID') == own), '')
    ran = _field(record, 'ResultScript')
    script = ran + _escaped('\n' * bool(ran) + body)
    lines = [line for line in record.splitlines() if not line.startswith(('FormID=', 'ResultScript='))]
    at = next((i for i, line in enumerate(lines) if line.startswith(('Begin.', '---RECORD_END'))), len(lines))
    lines[at:at] = [f'ResultScript={script}']
    lines.insert(1, f'FormID={form:08X}')
    return '\n'.join(lines) + '\n\n'


def _script(record: str) -> str:
    """The script text of an exported SCPT."""
    return _plain(_field(record, 'SCTX'))


def _with_script(record: str, text: str) -> str:
    """`record` with `text` as its script."""
    return record.replace(f"SCTX={_field(record, 'SCTX')}", f'SCTX={_escaped(text)}')


def _rewrite_scripts(records: list) -> list:
    """Rewrite in place each script of `records` that hands blocks over; [(dialogue line, code)] said lines run."""
    said = []
    for i, record in enumerate(records):
        text = _script(record)
        if not _BLOCK.search(text):
            continue
        script = HandlerScript(text)
        records[i] = _with_script(record, script.rewrite())
        said += script.said
    return said


def _name_shared_values(records: list, quests: dict) -> None:
    """Make each auxiliary variable a variable of the quest whose script sets it, and a station test the station's own."""
    owner = {}
    for record in records:
        if _field(record, 'FormID') in quests:
            for aux in _AUX_SET.finditer(_script(record)):
                owner[aux['name'].lower()] = (_field(record, 'FormID'), f"TES4Aux{aux['name']}")

    def variable(aux) -> str:
        """The quest's variable that stands for `aux`, or `aux` as written."""
        script, name = owner.get(aux['name'].lower(), ('', ''))
        return f'{quests[script]}.{name}' if script else aux[0]

    def written(aux) -> str:
        """The assignment that stands for `aux`."""
        return f"set {variable(aux)} to {aux['value']}" if aux['name'].lower() in owner else aux[0]

    for i, record in enumerate(records):
        old = _script(record)
        text = _AUX_GET.sub(variable, _AUX_SET.sub(written, old))
        declared = ''.join(f'float {name}\n' for script, name in owner.values() if script == _field(record, 'FormID'))
        if declared:
            start = _SCRIPT_NAME.search(text)
            text = text[:start.end()] + declared + text[start.end():]
        if text != old:
            records[i] = _with_script(record, text)


def _station_globals(records: list) -> list:
    """Make each station setting and test of `records` a global's; the globals' fields, by EditorID in script order.

    Each names its station, and one a broadcast type is written to also names where the station moves to.
    See: docs/commentary/tes4_export_falloutnv.md#station-settings
    """
    made = {}

    def heard(found) -> str:
        """The read that stands for a test of the station listened to."""
        station = found[1] or found[2]
        made.setdefault(_LISTENED + station, {'Station': station, 'FLTV.Value': '0.0'})
        return _LISTENED + station

    def setting(found) -> str:
        """The global's assignment for a broadcast type; any other setting is noted on the global and gone."""
        name = _REACH + found['station']
        fields = made.setdefault(name, {'Station': found['station'], 'FLTV.Value': '-1.0'})
        if found['setting'].lower() == 'broadcasttype':
            return f"{found['pad']}set {name} to {found['value']}\n"
        fields.setdefault(f"Station.{found['setting']}", found['value'])
        return ''

    for i, record in enumerate(records):
        old = _script(record)
        text = _STATION_SET.sub(setting, _HEARD.sub(heard, old))
        if text != old:
            records[i] = _with_script(record, text)
    return [{'EditorID': name, **fields} for name, fields in made.items()]


def _global_records(output_dir: str, made: list, first: int) -> list:
    """The exported text of the globals `made`, numbered from `first`, a radius named by a global read from the export."""
    path, values = os.path.join(output_dir, 'GLOB.txt'), {}
    if os.path.isfile(path):
        with open(path, encoding='utf-8') as f:
            values = {_field(r, 'EditorID').lower(): _field(r, 'FLTV.Value') for r in f.read().split(_RECORD)}
    out = []
    for i, fields in enumerate(made):
        radius = fields.get('Station.Radius', '')
        if radius and not _NUMBER.match(radius):
            fields = {**fields, 'Station.Radius': values.get(radius.lower(), '')}
        rows = {'Signature': 'GLOB', 'FormID': f'{first + i:08X}', 'RecordFlags': '0', 'FNAM.Type': 'f', **fields}
        out.append(''.join(f'{key}={value}\n' for key, value in rows.items()) + '---RECORD_END---\n\n')
    return out


def _add_records(output_dir: str, sig: str, records: list, exported) -> None:
    """Add exported text to `sig`'s file, which this run wrote only if `sig` is in `exported`."""
    if records:
        with open(os.path.join(output_dir, f'{sig}.txt'), 'a' if sig in exported else 'w', encoding='utf-8') as f:
            f.write(''.join(_RECORD + text for text in records))


def rewrite(output_dir: str, exported: dict) -> None:
    """Rewrite the handlers in the export at `output_dir`, written from the records `exported` by type.

    See: docs/commentary/tes4_export_falloutnv.md#event-handlers
    """
    path = os.path.join(output_dir, 'SCPT.txt')
    if 'SCPT' not in exported or not os.path.isfile(path):
        return
    with open(path, encoding='utf-8') as f:
        source = f.read()
    if not _HANDED_OVER.search(source):
        return
    records = source.split(_RECORD)
    said = _rewrite_scripts(records)
    quest_path, quests = os.path.join(output_dir, 'QUST.txt'), {}
    if os.path.isfile(quest_path):
        with open(quest_path, encoding='utf-8') as f:
            quests = {_field(r, 'SCRI'): _field(r, 'EditorID') for r in f.read().split(_RECORD) if _field(r, 'SCRI')}
    _name_shared_values(records, quests)
    made = _station_globals(records)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(_RECORD.join(records))
    masters = masters_from_export_header(output_dir)
    own = [r.form_id for group in exported.values() for r in group if r.form_id >> 24 == len(masters)]
    first = max(own, default=(len(masters) << 24) + 0x7FF) + 1
    lines = [text for text in (_said_record(output_dir, masters, form, body) for form, body in said) if text]
    _add_records(output_dir, 'INFO', lines, exported)
    _add_records(output_dir, 'GLOB', _global_records(output_dir, made, first), exported)
    print(f'  Script extender calls: {len(lines)} dialogue lines and {len(made)} station globals written for them')
