"""
Oblivion's two-handed gauntlets and gloves split into a right and a left item, at the end of an export.

The authored item becomes the right hand; the left hand is a new record. Every
NPC, creature, container and leveled list holding the item gets both, and every
placed pair gets its left hand beside it. A script that gives, takes or equips
the item does the same with the left hand; an item conjured by an effect or
sought by a package stays whole. `PAIRS_NAME` tells dependent plugins what split.

See: docs/commentary/asset_convert_armor.md#split-gauntlets
"""

import json
import os
import re
import shutil
from pathlib import Path

from asset_convert.character.ground_halves import pair_layout, pair_spots
from asset_convert.character.hand_pairs import SPLIT_DIR, WORN_KEYS, find_model, half_paths, split_models
from asset_convert.sources import source_files
from asset_convert.sources.source_view import GENERATED
from core.gauntlet_option import PAIRS_NAME, applies, splits_own
from core.plugin_masters import master_chain, master_dir, master_index_map, masters_from_export_header
from output_layout import asset_root, record_dir
from script_convert.scro_refs import ADDED_MARK
from tes5_import.navmesh.world import rot_matrix

from .derived_formids import hashed_formid

#: BMDT biped flags of an item worn on the hands and nowhere else, and the bits that hold slots.
_HANDS_ONLY, _SLOT_BITS = 0x10, 0xFFFF
#: RecordFlags bits of a quest item and of a reference that starts disabled.
_QUEST_ITEM, _DISABLED = 0x400, 0x800
#: Morrowind's types of a left and a right glove, by TES4 type: what makes a piece one-sided.
_SIDE_TYPES = {'ARMO': ('6', '7'), 'CLOT': ('6', '5')}
#: Record types whose `Item` lists hold items.
_HOLDERS = ('NPC_', 'CREA', 'CONT')
#: Record files that never show whether game logic uses an item.
_NOT_LOGIC = {'ARMO', 'CLOT', 'LVLI', 'REFR', 'ACHR', 'ACRE', 'LAND', 'PGRD', 'CELL', *_HOLDERS}
#: Record files holding script text, and the start of a line that does.
_SCRIPTED = ('SCPT', 'INFO', 'QUST')
_SCRIPT_LINE = re.compile(r'(?:SCTX|(?:[^=]*\.)?ResultScript)=')
#: Script commands that move an item, repeated for its left hand, and those that only ask about it.
_MOVES = r'(?:additem|additemnomessage|removeitem|equipitem|unequipitem)(?:\\t|[\s,])+"?'
_ASKS = r'(?:getitemcount|getequipped)(?:\\t|[\s,])+"?'
#: Ends the EditorID of a left hand.
_LEFT = 'Left'
#: Leveled list flag of a pair: give every entry.
_USE_ALL = 4
#: The lowest object id a plugin may use, and the smallest range new ids are drawn from.
_FIRST_ID, _MIN_SPAN = 0x800, 0x1000
#: The ground model a placed item shows.
_GROUND = 'Male.WorldModel.MODL'

_BEGIN, _END = b'---RECORD_BEGIN---', b'---RECORD_END---'
_OWN_ID, _PLACES = re.compile(rb'\nFormID=(\w{8})'), re.compile(rb'\nNAME=(\w{8})')
_HOLDS, _LISTS = re.compile(rb'\nItem\[\d+\]\.FormID=(\w{8})'), re.compile(rb'\nEntry\[\d+\]\.FormID=(\w{8})')
#: A script command's item name: what follows the verb.
_MOVED_NAME = re.compile(rb'(?i:additem|additemnomessage|removeitem|equipitem|unequipitem)(?:\\t|[\s,])+"?(\w+)')
_USED_ID = re.compile(rb'^(?!.*SCRO\[\d+\]=).*=([0-9A-Fa-f]{8})\r?$', re.M)
_LINE_BREAK = re.compile(r'((?:\\r)?\\n|\\r)')
_BACKSLASH = chr(92)
#: A pair's word in a name, less its plural ending in group 1: English, and Nehrim's German (Handschuhe).
_PAIR_WORDS = re.compile(r'\b(Gauntlet|Glove|Bracer|Vambrace|Mitten|Hand|Fist)s\b|(?<=andschuh)e\b')


# ---------------------------------------------------------------------------
# Record files
# ---------------------------------------------------------------------------

def fields(lines: list) -> dict:
    """The last value of each key of a record block's lines, still escaped."""
    return dict(line.split('=', 1) for line in lines if '=' in line)


def with_values(lines: list, values: dict) -> list:
    """`lines` with the values of the keys in `values` replaced."""
    keys = (line.split('=', 1)[0] for line in lines)
    return [f'{key}={values[key]}' if key in values else line for key, line in zip(keys, lines)]


def edit_blocks(path: Path, pattern, ids, edit) -> int:
    """Rewrite `path`, passing each record block where group 1 of `pattern` is in `ids` to `edit`; how many it changed.

    `edit` takes the block's lines and returns None to leave it, or the blocks
    replacing it: the first stands in its place, the rest go to the file's end.
    """
    if not path.is_file():
        return 0
    data = path.read_bytes()
    eol = b'\r\n' if b'\r\n' in data[:4096] else b'\n'
    out, extra, done, changed = [], [], 0, 0
    wanted = {name.upper().encode() for name in ids}
    for match in pattern.finditer(data):
        if match.start() < done or match[1].upper() not in wanted:
            continue
        begin = data.rfind(_BEGIN, 0, match.start()) + len(_BEGIN) + len(eol)
        end = data.find(_END, match.start())
        blocks = edit(data[begin:end].decode('utf-8').splitlines())
        if blocks is None:
            continue
        first, *rest = [_packed(block, eol) for block in blocks]
        out += [data[done:begin], first]
        extra += rest
        done, changed = end, changed + 1
    if changed:
        _write(path, out + [data[done:]] + _delimited(extra, eol))
    return changed


def append_blocks(path: Path, blocks: list) -> None:
    """Add record blocks (lists of lines) to the end of `path`."""
    data = path.read_bytes()
    eol = b'\r\n' if b'\r\n' in data[:4096] else b'\n'
    _write(path, [data] + _delimited([_packed(block, eol) for block in blocks], eol))


def _packed(lines: list, eol: bytes) -> bytes:
    """A block's lines as the file holds them."""
    return b''.join(line.encode('utf-8') + eol for line in lines)


def _delimited(blocks: list, eol: bytes) -> list:
    """Packed blocks between their begin and end lines."""
    return [part for block in blocks for part in (_BEGIN + eol, block, _END + eol, eol)]


def _write(path: Path, parts: list) -> None:
    """Replace `path` with `parts`, whole or not at all."""
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'wb') as fh:
        fh.writelines(parts)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# New ids
# ---------------------------------------------------------------------------

class _Ids:
    """FormIDs for the new records, hashed from the authored one inside the range the plugin already uses.

    Staying under the plugin's highest id keeps every other generated id where it was.
    See: docs/commentary/asset_convert_armor.md#split-gauntlets
    """

    def __init__(self, folder: Path, own_index: int):
        """Reads every id the export already holds."""
        self.own = own_index
        ids = {int(m, 16) for path in folder.glob('*.txt') for m in _OWN_ID.findall(path.read_bytes())}
        self.taken = {fid & 0xFFFFFF for fid in ids if fid >> 24 == own_index}
        self.span = max(max(self.taken, default=0), _FIRST_ID + _MIN_SPAN) - _FIRST_ID

    def new(self, kind: str, source: str) -> str:
        """The id of the `kind` of record made for the authored FormID `source`."""
        for salt in range(self.span):
            low = _FIRST_ID + int(hashed_formid(f'{kind}|{source}|{salt}', 0), 16) % self.span
            if low not in self.taken:
                self.taken.add(low)
                return '%08X' % (self.own << 24 | low)
        raise RuntimeError(f'no free FormID for the {kind} of {source}')


# ---------------------------------------------------------------------------
# Which items split
# ---------------------------------------------------------------------------

def _use(command: str, names):
    """The pattern of an item of `names` (group 2) in the script `command` (group 1; '' for any use)."""
    return re.compile(r'(?:(?<!\w)|(?<=\\t))(%s)(%s)(?!\w)' % (command, '|'.join(map(re.escape, sorted(names)))), re.I)


def _statements(line: str) -> list:
    """An exported script line's key, then its statements and line breaks in turn, still escaped."""
    key, _eq, text = line.partition('=')
    return [key + '=', *_LINE_BREAK.split(text)]


def named_by_logic(folder: Path, names: dict) -> set:
    """The FormIDs of `names` ({lowercase EditorID: FormID}) that game logic uses as one item.

    A record other than a script names it, or a script does so outside the commands the split repeats.
    """
    ids, found = set(names.values()), set()
    if not names:
        return found
    for path in folder.glob('*.txt'):
        if len(path.stem) == 4 and path.stem not in _NOT_LOGIC:
            found |= {m.decode().upper() for m in _USED_ID.findall(path.read_bytes())} & ids
    anywhere, known = _use('', names), _use(f'{_MOVES}|{_ASKS}', names)
    for path in (folder / f'{sig}.txt' for sig in _SCRIPTED):
        for line in path.read_text(encoding='utf-8').splitlines() if path.is_file() else ():
            if _SCRIPT_LINE.match(line) and anywhere.search(line):
                left = (known.sub('', part.split(';')[0]) for part in _statements(line))
                found |= {names[m[2].lower()] for code in left for m in anywhere.finditer(code)}
    return found


def candidates(folder: Path, own_index: int) -> dict:
    """{FormID: fields} of the plugin's own hands-only items that carry no script and are no quest item."""
    out = {}
    for sig in _SIDE_TYPES:
        path = folder / f'{sig}.txt'
        text = path.read_text(encoding='utf-8') if path.is_file() else ''
        for block in text.split(_BEGIN.decode())[1:]:
            rec = fields(block.splitlines())
            if (int(rec['FormID'], 16) >> 24 == own_index
                    and int(rec.get('BMDT.BipedFlags') or 0) & _SLOT_BITS == _HANDS_ONLY
                    and 'SCRI' not in rec and not int(rec.get('RecordFlags') or 0) & _QUEST_ITEM):
                out[rec['FormID'].upper()] = rec
    return out


def _master_pairs(folder: Path) -> dict:
    """The masters' own `PAIRS_NAME` tables merged, re-keyed into this plugin's ids."""
    out = {'items': {}, 'names': {}, 'lists': {}, 'refs': {}, 'layouts': {}}
    header = masters_from_export_header(str(folder))
    for slot, name in enumerate(header):
        path = Path(master_dir(folder, name), PAIRS_NAME)
        if not path.is_file():
            continue
        remap = master_index_map(path.parent, slot, header)
        for kind, rows in json.loads(path.read_text(encoding='utf-8')).items():
            out[kind].update({_rekeyed(k, remap): v if kind in ('names', 'layouts') else _rekeyed(v, remap)
                              for k, v in rows.items()})
    return out


def _rekeyed(fid: str, remap: dict) -> str:
    """A master's FormID with its index byte moved into this plugin's space."""
    raw = int(fid, 16)
    return '%08X' % (remap.get(raw >> 24, raw >> 24) << 24 | raw & 0xFFFFFF)


# ---------------------------------------------------------------------------
# Meshes
# ---------------------------------------------------------------------------

class _Meshes:
    """The split models of each distinct item look, written once under the plugin's generated assets."""

    def __init__(self, export_dir, plugin: str, folder: Path, log):
        """Clears an earlier export's halves; reads models from the plugin's assets, then its masters'."""
        self.out = asset_root(export_dir, plugin) / GENERATED / 'meshes'
        self.roots = [asset_root(export_dir, name) / 'meshes' for name in [plugin, *reversed(master_chain(folder))]]
        self.log, self.done = log, {}
        shutil.rmtree(self.out.joinpath(*SPLIT_DIR.split(_BACKSLASH)), ignore_errors=True)
        source_files.forget()

    def halves(self, rec: dict) -> tuple:
        """({model key: (left path, right path)}, layout) of an item; ({}, None) when its worn models do not split."""
        models = {key: value.replace(_BACKSLASH * 2, _BACKSLASH) for key, value in rec.items() if key.endswith('Model.MODL')}
        look = tuple(sorted(models.items()))
        if look not in self.done:
            self.done[look] = self._inherited(models), None
        if not self.done[look][0]:
            split = split_models(models, self.roots, self.out, self.log)
            self.done[look] = split, self._layout(models.get(_GROUND), split.get(_GROUND)) if split else None
        return self.done[look]

    def _inherited(self, models: dict) -> dict:
        """The halves a master already made of `models`; {} when one is missing or this plugin replaces a model."""
        own = [self.roots[0].joinpath(*model.split(_BACKSLASH)) for model in models.values()]
        found = {key: halves for key, model in models.items() if self._held(halves := half_paths(key, model))}
        return found if set(models) & set(WORN_KEYS) <= set(found) and not any(map(source_files.owned_source, own)) else {}

    def _held(self, halves: tuple) -> bool:
        """Whether both `halves` are among the files this plugin sees."""
        return all(source_files.exists(self.roots[0].joinpath(*half.split(_BACKSLASH))) for half in halves)

    def _layout(self, model, halves):
        """The `pair_layout` of the ground model `model` with the split `halves`, or None without one."""
        raw = find_model(model, self.roots)
        return raw and pair_layout(raw, halves and [self.out.joinpath(*half.split(_BACKSLASH)).read_bytes() for half in halves])


# ---------------------------------------------------------------------------
# The split
# ---------------------------------------------------------------------------

class _Split:
    """One export's split: the tables it fills and the record edits that apply them."""

    def __init__(self, export_dir, plugin: str, log):
        """Takes over the pairs of the plugin's masters."""
        self.folder = Path(record_dir(export_dir, plugin))
        self.index, self.log = len(masters_from_export_header(str(self.folder))), log
        self.splits_own = splits_own(plugin)
        self.pairs = _master_pairs(self.folder)
        self.known = {kind: set(rows) for kind, rows in self.pairs.items()}
        self.ids = _Ids(self.folder, self.index)
        self.meshes = _Meshes(export_dir, plugin, self.folder, log)

    def choose(self) -> int:
        """Pick the plugin's own items to split and mint their left hands; how many stay whole."""
        own = candidates(self.folder, self.index) if self.splits_own else {}
        held = named_by_logic(self.folder, {rec.get('EditorID', fid).lower(): fid for fid, rec in own.items()})
        for fid, rec in sorted(own.items()):
            if fid not in held and self.meshes.halves(rec)[0]:
                self._new_id('items', fid)
                self.pairs['names'][fid] = rec.get('EditorID', fid)
        return len(held)

    def _new_id(self, kind: str, fid: str) -> str:
        """The new record of `kind` belonging to the authored `fid`, minted on first use."""
        rows = self.pairs[kind]
        if fid not in rows:
            rows[fid] = self.ids.new(kind, fid)
        return rows[fid]

    def item(self, lines: list) -> list:
        """An item's block as its right and its left hand."""
        rec = fields(lines)
        fid = rec['FormID'].upper()
        models, layout = self.meshes.halves(rec)
        if layout:
            self.pairs['layouts'][fid] = layout
        right = half_item(lines, rec, models, 1)
        left = with_values(half_item(lines, rec, models, 0), {'FormID': self.pairs['items'][fid],
                                                    'EditorID': rec.get('EditorID', fid) + _LEFT})
        return [right, [line for line in left if not line.startswith(('ENAM', 'ANAM'))]]

    def holder(self, lines: list) -> list:
        """An actor's or container's block with a left hand listed for every pair it holds."""
        rec, extra = fields(lines), []
        count = total = int(rec['ItemCount'])
        for i in range(count):
            left = self.pairs['items'].get(rec.get(f'Item[{i}].FormID', '').upper())
            if left:
                entry = {key[len(f'Item[{i}].'):]: value for key, value in rec.items() if key.startswith(f'Item[{i}].')}
                extra += [f'Item[{total}].{name}={value}' for name, value in (entry | {'FormID': left}).items()]
                total += 1
        last = max(i for i, line in enumerate(lines) if line.startswith('Item'))
        lines = with_values(lines, {'ItemCount': total})
        return [lines[:last + 1] + extra + lines[last + 1:]]

    def leveled(self, lines: list) -> list:
        """A leveled list's block with each pair replaced by the list that gives both hands."""
        return [with_values(lines, {key: self._new_id('lists', value.upper()) for key, value in fields(lines).items()
                              if key.startswith('Entry[') and key.endswith('.FormID')
                              and value.upper() in self.pairs['items']})]

    def scripted(self, lines: list):
        """A script holder's block with every command that moves a pair repeated for the left hand; None if none does."""
        moves = _use(_MOVES, self.pairs['names'].values())
        out = [''.join(part + _left_too(part, moves) for part in _statements(line))
               if _SCRIPT_LINE.match(line) and moves.search(line) else line for line in lines]
        return None if out == lines else [out]

    def placed(self, lines: list) -> list:
        """A placed pair's block as its right hand, and its left hand beside it."""
        rec = fields(lines)
        item = rec['NAME'].upper()
        twin = {'FormID': self._new_id('refs', rec['FormID'].upper()), 'NAME': self.pairs['items'][item]}
        layout = self.pairs['layouts'].get(item)
        right, left = _spots(rec, layout) if layout else ({}, {})
        kept = [line for line in lines if not line.startswith('EditorID=')]
        return [with_values(lines, right), with_values(kept, left | twin)]

    def _replaced(self, lines: list):
        """A master's placed pair that this plugin deletes or swaps for another item: its left hand starts disabled."""
        rec = fields(lines)
        if rec.get('NAME', '').upper() in self.pairs['items']:
            return None
        flags = int(rec.get('RecordFlags') or 0) | _DISABLED
        return [lines, with_values(lines, {'FormID': self.pairs['refs'][rec['FormID'].upper()], 'RecordFlags': flags})]

    def run(self) -> None:
        """Choose the items, then rewrite every record file that holds one."""
        held = self.choose()
        items = self.pairs['items']
        for sig in _SIDE_TYPES:
            edit_blocks(self.folder / f'{sig}.txt', _OWN_ID, items, self.item)
        holders = sum(edit_blocks(self.folder / f'{sig}.txt', _HOLDS, items, self.holder) for sig in _HOLDERS)
        lists = edit_blocks(self.folder / 'LVLI.txt', _LISTS, items, self.leveled)
        if self._added('lists'):
            append_blocks(self.folder / 'LVLI.txt', [_pair_list(fid, item, items[item])
                                                     for item, fid in self._added('lists').items()])
        scripts = sum(edit_blocks(self.folder / f'{sig}.txt', _MOVED_NAME, self.pairs['names'].values(), self.scripted)
                      for sig in _SCRIPTED)
        placed = edit_blocks(self.folder / 'REFR.txt', _PLACES, items, self.placed)
        placed += edit_blocks(self.folder / 'REFR.txt', _OWN_ID, self.known['refs'], self._replaced) if self.known['refs'] else 0
        (self.folder / PAIRS_NAME).write_text(json.dumps({kind: self._added(kind) for kind in self.pairs}, indent=1,
                                                         sort_keys=True), encoding='utf-8')
        self.log(f"  Gauntlets split into left and right: {len(self._added('items'))} items ({held} used as one stay whole), "
                 f'{holders} actors and containers, {lists} leveled lists, {scripts} scripts, {placed} placed pairs')

    def _added(self, kind: str) -> dict:
        """The rows of `kind` this plugin added to its masters' tables."""
        return {k: v for k, v in self.pairs[kind].items() if k not in self.known[kind]}


def half_item(lines: list, rec: dict, models: dict, side: int) -> list:
    """One hand's block (`side` 0 left, 1 right): its own models, half the weight, value and armor rating."""
    values = {key: halves[side].replace(_BACKSLASH, _BACKSLASH * 2) for key, halves in models.items()}
    for key in ('DATA.Value', 'DATA.ArmorRating'):
        if rec.get(key):
            values[key] = (int(rec[key]) + side) // 2
    if rec.get('DATA.Weight'):
        values['DATA.Weight'] = float(rec['DATA.Weight']) / 2
    if rec.get('FULL'):
        values['FULL'] = f"{_PAIR_WORDS.sub(lambda m: m[1] or '', rec['FULL'])} ({'LR'[side]})"
    return with_values(lines, values) + [f"MorrowindWearableType={_SIDE_TYPES[rec['Signature']][side]}"]


def _left_too(statement: str, moves) -> str:
    """The line break and marked statement to put after a script statement that moves a pair, or ''."""
    code = statement.split(';')[0].rstrip()
    if not moves.search(code):
        return ''
    left = moves.sub(lambda m: m[0] + _LEFT, code)
    return f'{_BACKSLASH}r{_BACKSLASH}n{left} {ADDED_MARK}'


def _pair_list(fid: str, right: str, left: str) -> list:
    """The block of the leveled list `fid` that always gives the items `right` and `left`."""
    lines = ['Signature=LVLI', f'FormID={fid}', f'EditorID=TES4HandPair{right}', 'RecordFlags=0',
             'LVLD.ChanceNone=0', f'LVLF.Flags={_USE_ALL}', 'EntryCount=2']
    for i, item in enumerate((right, left)):
        lines += [f'Entry[{i}].Level=1', f'Entry[{i}].FormID={item}', f'Entry[{i}].Count=1']
    return lines


def _spots(rec: dict, layout: list) -> tuple:
    """The position values of a placed pair's right half and of the left one beside it."""
    turn = rot_matrix(*(float(rec[f'Rot{axis}']) for axis in 'XYZ'))
    at = [float(rec[f'Pos{axis}']) for axis in 'XYZ']
    return tuple({f'Pos{axis}': value for axis, value in zip('XYZ', spot.tolist())}
                 for spot in pair_spots(at, turn, float(rec.get('XSCL.Scale') or 1.0), layout))


def split_export(export_dir, plugin: str, wanted: bool, log=print) -> bool:
    """Split the gauntlets of a fresh TES4 export when `wanted`, else only drop an earlier export's table; whether it did."""
    folder = Path(record_dir(export_dir, plugin))
    (folder / PAIRS_NAME).unlink(missing_ok=True)
    if not wanted or not applies(folder):
        return False
    _Split(export_dir, plugin, log).run()
    source_files.forget()
    return True
