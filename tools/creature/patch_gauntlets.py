"""The body-slot patch's option to split a Skyrim load order's gauntlets into a left and a right item.

The original record becomes the right hand, slot 59, and keeps its FormID, enchantment and place in every script and
condition; the left hand, slot 33, is a new record. Actors, containers, outfits, leveled lists and recipes get both, and
every placed pair gets its left hand beside it. An item a script or quest hands out, an item with a script of its own,
and one whose model does not split into two hands all stay pairs.

See: docs/commentary/asset_convert_armor.md#split-skyrim-gauntlets
"""

import os
import struct
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

import tools.esm.tes5_esm_reader as t5r
from asset_convert.character.body_slots import SLOT_MESH_DIR
from asset_convert.character.gauntlet_files import Job, morph_path, split_file
from asset_convert.character.ground_halves import pair_spots, widest_layout
from asset_convert.sources.load_order_files import loaded_sources
from core.worker_budget import worker_count
from tes5_import.base.tes5_reader import FLAG_DELETED, walk
from tes5_import.base.writer import pack_subrecord
from tes5_import.navmesh.world import rot_matrix
from tools.creature.formid_layout import alt_textures, script_objects
from tools.creature.patch_leveled import HandLists, leaves
from tools.creature.patch_models import GROUND, MESHES, WORN, loaded_models, models, weighted
from tools.creature.patch_records import (Source, biped_flags, header_masters, load_string_tables, localized,
                                          merged_id, merged_refs, with_biped_flags)

#: BOD2 bits of the left hand (Skyrim's one hand slot), the right hand, and the forearms both arms share.
_LEFT, _RIGHT, _FOREARMS = 1 << 3, 1 << 29, 1 << 4
#: The right forearm, which Skyrim's own forearm slot becomes the left one of.
_RIGHT_FOREARM = 1 << 30
#: BOD2 bits of the amulet and ring an addon may hide; Skyrim's ring is on the right hand, which keeps them.
_JEWELRY = 1 << 5 | 1 << 6
#: Record flag of armor the player cannot wear.
_NON_PLAYABLE = 0x4
#: Workbench keyword of Skyrim.esm that improves armor rather than makes it.
_TEMPERING = 0x000ADB78
#: Leveled list flag of a pair: give every entry.
_USE_ALL = 4

#: Record types that hold armor, and those whose scripts or quest data may name it.
_HOLDERS = frozenset({'COBJ', 'CONT', 'NPC_', 'LVLI', 'OTFT', 'REFR'})
_SCRIPTED = frozenset({'ACHR', 'ACTI', 'APPA', 'ARMO', 'BOOK', 'CONT', 'DOOR', 'FLOR', 'FURN', 'INFO', 'INGR', 'KEYM',
                       'LIGH', 'MGEF', 'MISC', 'MSTT', 'NPC_', 'PACK', 'PERK', 'PGRE', 'PHZD', 'QUST', 'REFR', 'SCEN',
                       'SLGM', 'TACT', 'TREE', 'WEAP'})
#: (record type, subrecord) -> the byte offset of the armor it holds.
_HELD_AT = {('COBJ', 'CNAM'): 0, ('COBJ', 'CNTO'): 0, ('CONT', 'CNTO'): 0, ('NPC_', 'CNTO'): 0, ('LVLI', 'LVLO'): 4,
            ('REFR', 'NAME'): 0}
#: Quest subrecords that make an item for an alias.
_QUEST_ITEMS = ('ALCO', 'CNTO')
#: What a left reference takes over from the pair's.
_REF_KEPT = frozenset({'NAME', 'DATA', 'XLIB', 'XEZN', 'XESP', 'XOWN', 'XRNK', 'XSCL', 'XLRM', 'XMBR'})
#: Worldspace subrecords an override leaves to its masters: offsets into their files, and their large references.
_WORLD_DROPPED = frozenset({'OFST', 'RNAM'})
#: Group types: a worldspace's children, blocks and sub-blocks, a cell's children, its persistent and temporary ones.
_WORLD_CHILDREN, _BLOCKS, _CELL_CHILDREN, _REF_GROUPS = 1, (2, 3, 4, 5), 6, (8, 9)


# ---------------------------------------------------------------------------
# Reading the load order
# ---------------------------------------------------------------------------

class LoadOrder:
    """The plugins a patch covers, read again record by record for what the armor pass does not hold."""

    def __init__(self, plugins: list, merged: list, language: str):
        """`plugins`: (path, header) in load order; `merged`: the merged master list."""
        self.plugins, self.merged, self.language = plugins, merged, language

    def records(self, types):
        """Each record of `types` as (merged FormID, Source, its group stack), one plugin after another."""
        wanted = frozenset(sig.encode() for sig in types)
        for path, header in self.plugins:
            name, own = os.path.basename(path), header_masters(header)
            to_merged = {i: self.merged.index(m) for i, m in enumerate(own + [name])}
            in_tables = bool(header.flags & t5r.FLAG_LOCALIZED)
            tables = load_string_tables(path, self.language) if in_tables else {}
            for rec, stack in walk(Path(path).read_bytes(), bodies=wanted):
                if rec.sig in wanted:
                    yield (merged_id(rec.form_id, to_merged),
                           Source(t5r.restated(rec), name, to_merged, tables, in_tables), stack)

    def winners(self, types, wanted: set) -> dict:
        """{merged FormID: (Source, group path)} of the load-order winners among `wanted`."""
        return {fid: (src, stack.path()) for fid, src, stack in self.records(types) if fid in wanted}


def _ids(src: Source, data: bytes, offsets) -> set:
    """The merged FormIDs at `offsets` of a subrecord."""
    return {merged_id(struct.unpack_from('<I', data, at)[0], src.to_merged) for at in offsets}


def _held(src: Source) -> set:
    """The merged FormIDs of what a record of `_HOLDERS` holds."""
    out = set()
    for sub in src.rec.subrecords:
        at = _HELD_AT.get((src.rec.type, sub.type))
        if at is not None:
            out |= _ids(src, sub.data, [at])
        elif src.rec.type == 'OTFT' and sub.type == 'INAM':
            out |= _ids(src, sub.data, range(0, len(sub.data), 4))
    return out


def _named_by_logic(src: Source) -> tuple:
    """(the merged FormIDs a record's scripts name, those a quest's aliases make an item from)."""
    scripts, aliases = set(), set()
    for sub in src.rec.subrecords:
        if sub.type == 'VMAD':
            scripts |= _ids(src, sub.data, script_objects(sub.data))
        elif src.rec.type == 'QUST' and sub.type in _QUEST_ITEMS:
            aliases |= _ids(src, sub.data, [0])
    return scripts, aliases


def _placed_list(src: Source):
    """The merged FormID of the leveled list a reference takes its item from, or None."""
    return next((next(iter(_ids(src, sub.data, [0]))) for sub in src.rec.subrecords if sub.type == 'XLIB'), None)


class Uses(NamedTuple):
    """Where a load order's winning records use gauntlets."""

    #: {merged FormID: (Source, group path)} of the records holding one.
    holders: dict
    #: The same of the references placing an item from a leveled list.
    leveled: dict
    #: {merged FormID: Source} of every leveled list.
    lists: dict
    #: The gauntlets a script or a quest alias names, or makes from a list of nothing else.
    logic: set
    #: The lists of more than gauntlets that a quest alias makes an item from.
    mixed: set


def find_uses(order: LoadOrder, items: set) -> Uses:
    """The `Uses` of `items` in the load order."""
    found, leveled, lists, logic, aliases = {}, {}, {}, set(), set()
    for fid, src, stack in order.records(_HOLDERS | _SCRIPTED):
        scripts, made = _named_by_logic(src)
        logic, aliases = logic | scripts & items, aliases | made
        if src.rec.type == 'LVLI':
            lists[fid] = src
        if src.rec.type == 'REFR' and (fid in leveled or _placed_list(src)):
            leveled[fid] = src, stack.path()
        if src.rec.type in _HOLDERS and (fid in found or _held(src) & items):
            found[fid] = src, stack.path()
    gives = {fid: leaves(lists, fid) for fid in aliases}
    logic |= set().union(*(given for given in gives.values() if given <= items))
    mixed = {fid for fid, given in gives.items() if given & items and not given <= items}
    kept = [{fid: use for fid, use in rows.items() if not use[0].rec.flags & FLAG_DELETED} for rows in (found, leveled)]
    return Uses({fid: use for fid, use in kept[0].items() if _held(use[0]) & items}, kept[1], lists, logic, mixed)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def _halves(model: str) -> tuple:
    """(left, right) paths of a model's halves below meshes, weight and extension left out."""
    return tuple(chr(92).join((SLOT_MESH_DIR, 'gauntlets', f'{weighted(model)[0]}_{side}')) for side in ('left', 'right'))


def split_files(worn: set, ground: dict, data_dir, plugins: list, root) -> dict:
    """{model path: its `split_file` result} for the `worn` models and the `ground` ones ({ground model: worn model}).

    Halves are written under the meshes folder `root`; a model the load order lacks has no row.
    """
    sources, grounds = loaded_models(worn, ground, data_dir, plugins)
    morphs = {model: MESHES + morph_path(next(iter(row.values()))).replace('/', chr(92)) for model, row in sources.items()}
    shapes = loaded_sources(data_dir, plugins, sorted(path for path in set(morphs.values()) if path != MESHES))
    jobs = [Job(model, row, shapes.get(morphs[model]), _halves(model), str(root)) for model, row in sources.items()]
    jobs += [Job(model, {'': source}, None, _halves(model), str(root), next(iter(sources[ground[model]].values())))
             for model, source in grounds.items() if ground[model] in sources]
    with ProcessPoolExecutor(worker_count()) as pool:
        return dict(pool.map(split_file, jobs, chunksize=2))


# ---------------------------------------------------------------------------
# The split
# ---------------------------------------------------------------------------

class GauntletSplit:
    """Splits the gauntlets of a load order into a body-slot patch."""

    def __init__(self, patch, order: LoadOrder):
        """`patch`: the records written so far; `order`: the plugins they came from."""
        self.patch, self.order, self.resolved = patch, order, patch.resolved
        self.items, self.uses, self.files, self.left, self.made, self.hands = {}, None, {}, {}, {}, None

    def choose(self, skins: set, data_dir, plugins: list, root) -> None:
        """Pick the items to split: worn on the hands alone, named by no script or quest, every model split in two."""
        items = {fid: src for fid, src in self.resolved.items() if fid not in skins and self._hands_only(src)}
        self.uses = find_uses(self.order, set(items))
        items = {fid: src for fid, src in items.items() if fid not in self.uses.logic}
        worn = {fid: {model for addon in self._addons(src) for model in models(self.resolved[addon].rec, WORN).values()}
                for fid, src in items.items()}
        ground = {model: next(iter(models(self.resolved[self._addons(src)[0]].rec, WORN).values()))
                  for src in items.values() for model in models(src.rec, GROUND).values()}
        self.files = split_files(set().union(*worn.values()), ground, data_dir, plugins, root)
        self.items = {fid: src for fid, src in items.items() if all(self.files.get(model) for model in worn[fid])}
        print(f'Gauntlets: {len(self.items)} split into left and right; {len(self.uses.logic)} named by a script or quest and '
              f'{len(items) - len(self.items)} whose model does not split stay pairs')

    def _addons(self, src: Source) -> list:
        """The merged FormIDs of an item's addons the load order has."""
        return [ref for ref in merged_refs(src) if ref in self.resolved]

    def _hands_only(self, src: Source) -> bool:
        """Whether an ARMO is playable, named, scriptless, and worn on the hands (and forearms) alone, its addons too."""
        if src.rec.type != 'ARMO' or src.rec.flags & (_NON_PLAYABLE | FLAG_DELETED) or not self._addons(src):
            return False
        subs = {sub.type for sub in src.rec.subrecords}
        slots = [biped_flags(rec)[0] or 0 for rec in (src.rec, *(self.resolved[ref].rec for ref in self._addons(src)))]
        return ('FULL' in subs and 'VMAD' not in subs
                and all(flags & _LEFT and not flags & ~(_LEFT | _FOREARMS | _JEWELRY) for flags in slots)
                and all(models(self.resolved[ref].rec, WORN) for ref in self._addons(src)))

    def run(self) -> None:
        """Write every record of the split into the patch."""
        for fid, src in self.items.items():
            template = self._template(src)
            self.left[fid] = self._new_id('left', fid if template is None else template)
        for fid, src in self.items.items():
            self._item(fid, src)
        self.hands = HandLists(self.patch, self.uses.lists, self.left, self._new_id)
        cells, holders = {}, {fid: use for fid, use in self.uses.holders.items()
                              if fid not in self.uses.mixed and _held(use[0]) & set(self.items)}
        for fid in sorted(self.uses.mixed):
            self.hands.in_place(fid)
        for fid, (src, path) in holders.items():
            self._use(fid, src, path, cells)
        leveled = sum(self._leveled(fid, src, path, cells) for fid, (src, path) in self.uses.leveled.items())
        self._cells(cells)
        kinds = Counter(src.rec.type for src, _path in holders.values()) + Counter({'leveled REFR': leveled})
        print('  now holding both hands: ' + ', '.join(f'{count} {kind}' for kind, count in sorted(kinds.items())))

    def _new_id(self, kind: str, fid: int) -> int:
        """The patch's own FormID for the `kind` of record made for the merged `fid`: the same in every rebuild."""
        return self.patch.new_id(f'{kind}|{self.order.merged[fid >> 24]}|{fid & 0xFFFFFF:06X}')

    def _template(self, src: Source):
        """The split item an enchanted one is made from, or None: its plain left hand serves both."""
        sub = next((s for s in src.rec.subrecords if s.type == 'TNAM'), None)
        fid = merged_id(struct.unpack('<I', sub.data)[0], src.to_merged) if sub else None
        return fid if fid in self.items else None

    def _left_of(self, src: Source, data: bytes, at: int = 0):
        """The left hand of the split item named at byte `at` of a subrecord, or None."""
        return self.left.get(merged_id(struct.unpack_from('<I', data, at)[0], src.to_merged))

    def _item(self, fid: int, src: Source) -> None:
        """Write an item's right hand over its record, and its left hand unless its template's serves."""
        self.patch.emit(src, src.rec.form_id, self._half(src, 1))
        if self._template(src) is None:
            self.patch.emit(src, self.left[fid], self._half(src, 0))

    def _half(self, src: Source, side: int) -> bytes:
        """The subrecords of one hand of an item (`side` 0 left, 1 right)."""
        out, addons = b'', self._addon_halves(src, side)
        painted = {s.type for s in src.rec.subrecords}
        ground = {sig: _halves(model)[side] + '.nif' for sig, model in models(src.rec, GROUND).items()
                  if (self.files.get(model) or (False,))[0] and GROUND[sig][1] not in painted}
        dropped = {GROUND[sig][0] for sig in ground} | (set() if side else {'EITM', 'EAMT'})
        for sub in src.rec.subrecords:
            if sub.type == 'MODL':
                out, addons = out + addons, b''
            elif sub.type not in dropped:
                data = ground[sub.type].encode('cp1252') + b'\0' if sub.type in ground else self._half_data(src, sub, side)
                out += b'' if data is None else pack_subrecord(sub.type, data)
        return out

    def _half_data(self, src: Source, sub, side: int):
        """One subrecord of a hand: its slot, name, half the value, weight and armor rating; None drops it."""
        if sub.type in ('BOD2', 'BODT'):
            return with_biped_flags(sub, (_LEFT, _RIGHT)[side])
        if sub.type == 'EDID' and not side:
            return sub.data.rstrip(b'\0') + b'Left\0'
        if sub.type == 'FULL':
            name = localized(sub, src, self.patch.warnings)
            return name and name.rstrip(b'\0') + (b' (L)\0', b' (R)\0')[side]
        if sub.type == 'DATA':
            value, weight = struct.unpack('<If', sub.data)
            return struct.pack('<If', (value + side) // 2, weight / 2)
        if sub.type == 'DNAM':
            return struct.pack('<i', (struct.unpack('<i', sub.data)[0] + side) // 2)
        return localized(sub, src, self.patch.warnings)

    def _addon_halves(self, src: Source, side: int) -> bytes:
        """An item's armature list for one hand, writing each addon's halves on first use."""
        out = b''
        for ref in self._addons(src):
            if ref not in self.made:
                self.made[ref] = [self._new_id(kind, ref) for kind in ('left addon', 'right addon')]
                for hand, new in enumerate(self.made[ref]):
                    self.patch.emit(self.resolved[ref], new, self._addon(self.resolved[ref], hand))
            out += pack_subrecord('MODL', struct.pack('<I', self.made[ref][side]))
        return out

    def _addon(self, src: Source, side: int) -> bytes:
        """The subrecords of one hand of an addon: its slot and its models."""
        worn = models(src.rec, WORN)
        hashes = {WORN[sig][0] for sig in worn}
        kept = {WORN[sig][1]: self.files[model][side] for sig, model in worn.items()}
        edited = {sig: (_halves(model)[side] + weighted(model)[1] + '.nif').encode('cp1252') + b'\0'
                  for sig, model in worn.items()}
        for sub in src.rec.subrecords:
            if sub.type == 'EDID':
                edited['EDID'] = b'TES4' + sub.data.rstrip(b'\0') + (b'Left\0', b'Right\0')[side]
            if sub.type in ('BOD2', 'BODT'):
                edited[sub.type] = with_biped_flags(sub, hand_slots(biped_flags(src.rec)[0], side))
            if sub.type in kept:
                edited[sub.type] = _kept_textures(sub.data, kept[sub.type])
        return b''.join(pack_subrecord(s.type, data) for s in src.rec.subrecords
                        if s.type not in hashes and (data := edited.get(s.type, s.data)))

    def _use(self, fid: int, src: Source, path: tuple, cells: dict) -> None:
        """Give one record that holds a split item both hands; a placed one is filed in `cells`."""
        if src.rec.type == 'REFR':
            self._placed(fid, src, path, cells)
        elif src.rec.type == 'COBJ':
            self._recipe(fid, src)
        else:
            edit = {'LVLI': self._list_entry, 'OTFT': self._outfit}.get(src.rec.type)
            subs = [t5r.Sub(s.type, edit(src, s)) for s in src.rec.subrecords] if edit else self._with_lefts(src)
            self.patch.emit(src, src.rec.form_id, self._body(src, subs))

    def _body(self, src: Source, subs: list) -> bytes:
        """Subrecords as a record's body, `src`'s strings written out."""
        return b''.join(pack_subrecord(s.type, data) for s in subs
                        if (data := localized(s, src, self.patch.warnings)) is not None)

    def _with_lefts(self, src: Source) -> list:
        """A record's subrecords with a left hand counted in after every pair it holds, its owner data (COED) too."""
        out, extra, added = [], [], 0
        for sub in src.rec.subrecords:
            if extra and sub.type != 'COED':
                out, extra = out + extra, []
            out.append(sub)
            left = self._left_of(src, sub.data) if sub.type == 'CNTO' else None
            if left:
                extra, added = [t5r.Sub('CNTO', struct.pack('<I', left) + sub.data[4:])], added + 1
            elif extra:
                extra.append(sub)
        return _counted(out + extra)

    def _list_entry(self, src: Source, sub) -> bytes:
        """A leveled list's subrecord, a pair replaced by the list that always gives both hands."""
        if sub.type != 'LVLO' or not self._left_of(src, sub.data, 4):
            return sub.data
        return sub.data[:4] + struct.pack('<I', self._pair_list(src, struct.unpack_from('<I', sub.data, 4)[0])) + sub.data[8:]

    def _pair_list(self, src: Source, item: int) -> int:
        """The leveled list giving both hands of `item`, an id in `src`'s space; written on first use."""
        fid = merged_id(item, src.to_merged)
        if ('list', fid) not in self.made:
            self.made['list', fid] = self._new_id('pair', fid)
            entries = [('LVLO', struct.pack('<HHIHH', 1, 0, hand, 1, 0)) for hand in (item, self.left[fid])]
            subs = [('EDID', b'TES4HandPair%08X\0' % fid), ('OBND', bytes(12)), ('LVLD', b'\0'),
                    ('LVLF', bytes([_USE_ALL])), ('LLCT', bytes([len(entries)])), *entries]
            self.patch.emit(src, self.made['list', fid], b''.join(pack_subrecord(*sub) for sub in subs), 'LVLI')
        return self.made['list', fid]

    def _outfit(self, src: Source, sub) -> bytes:
        """An outfit's subrecord, each pair followed by its left hand."""
        if sub.type != 'INAM':
            return sub.data
        out = b''
        for at in range(0, len(sub.data), 4):
            left = self._left_of(src, sub.data, at)
            out += sub.data[at:at + 4] + (struct.pack('<I', left) if left else b'')
        return out

    def _recipe(self, fid: int, src: Source) -> None:
        """Write a recipe for each hand it makes, sharing the ingredients, or one that takes both hands."""
        subs = {s.type: s.data for s in src.rec.subrecords}
        left = self._left_of(src, subs['CNAM']) if 'CNAM' in subs else None
        if not left:
            self.patch.emit(src, src.rec.form_id, self._body(src, self._with_lefts(src)))
            return
        bench = merged_id(struct.unpack('<I', subs['BNAM'])[0], src.to_merged) if 'BNAM' in subs else None
        shares = [None, None] if bench == _TEMPERING else self._shares(src)
        self.patch.emit(src, src.rec.form_id, self._body(src, self._hand_recipe(src, shares[1], None)))
        self.patch.emit(src, self._new_id('recipe', fid), self._body(src, self._hand_recipe(src, shares[0], left)))

    def _shares(self, src: Source) -> list:
        """[left, right] ingredient counts of a recipe: half each, the odd one right, a pair's own hand to each side.

        Both take the whole counts when the left hand would cost nothing.
        """
        rows = [(struct.unpack_from('<i', s.data, 4)[0], self._left_of(src, s.data))
                for s in src.rec.subrecords if s.type == 'CNTO']
        left = [count if pair else count // 2 for count, pair in rows]
        whole = [count for count, _pair in rows]
        return [left if any(left) else whole, [count if pair else count - count // 2 for count, pair in rows]]

    def _hand_recipe(self, src: Source, share, left) -> list:
        """A recipe's subrecords with the ingredient counts of `share` (None: as they are), making `left` when given."""
        out, counts = [], iter(share or ())
        edited = {'CNAM': struct.pack('<I', left)} if left else {}
        for sub in src.rec.subrecords:
            data = edited.get(sub.type, sub.data)
            if sub.type == 'CNTO':
                taken = self._left_of(src, data) if left else None
                count = struct.unpack_from('<i', data, 4)[0] if share is None else next(counts)
                data = (struct.pack('<I', taken) if taken else data[:4]) + struct.pack('<i', count) if count else None
            elif sub.type == 'EDID' and left:
                data = b'TES4' + data.rstrip(b'\0') + b'Left\0'
            out += [] if data is None else [t5r.Sub(sub.type, data)]
        return _counted(out)

    def _placed(self, fid: int, src: Source, path: tuple, cells: dict) -> None:
        """File a placed pair's right hand and, beside it, its left hand under their cell."""
        item = merged_id(struct.unpack('<I', next(s.data for s in src.rec.subrecords if s.type == 'NAME'))[0], src.to_merged)
        ground = self._ground(item)
        if ground:
            self._pair(fid, src, path, cells, ground[1], ({}, {'NAME': self.left[item]}))

    def _ground(self, item: int):
        """The `split_file` result of a split item's ground model, or None."""
        return next((self.files.get(model) for model in models(self.items[item].rec, GROUND).values()), None)

    def _leveled(self, fid: int, src: Source, path: tuple, cells: dict) -> bool:
        """Give a reference placing an item from a leveled list the right hand's list, and the left's a place beside it.

        A list that can also give something else gets no left hand, which would lie beside that. False when it gives none.
        """
        named = _placed_list(src)
        gives = leaves(self.uses.lists, named) if named else set()
        if not gives & set(self.items):
            return False
        layouts = [ground[1] for ground in map(self._ground, sorted(gives & set(self.items))) if ground]
        lists = [{'XLIB': self.hands.of(named, True)}]
        if layouts and gives <= set(self.items):
            lists.append({'XLIB': self.hands.of(named, False)})
        self._pair(fid, src, path, cells, layouts and widest_layout(layouts), lists)
        return True

    def _pair(self, fid: int, src: Source, path: tuple, cells: dict, layout, names) -> None:
        """File a reference, and its left hand when `names` has two rows, under its cell.

        `names`: per hand, the FormIDs its subrecords name instead; `layout`: the item's `pair_layout`.
        """
        subs = {s.type: s.data for s in src.rec.subrecords}
        named = [{sig: struct.pack('<I', value) for sig, value in row.items()} for row in names]
        if len(named) == 1:
            self._file(src, path, cells, [(src.rec.form_id, [t5r.Sub(s.type, named[0].get(s.type, s.data)) for s in src.rec.subrecords])])
            return
        spot = struct.unpack('<6f', subs['DATA'])
        scale = struct.unpack('<f', subs['XSCL'])[0] if 'XSCL' in subs else 1.0
        right, left = (struct.pack('<6f', *at, *spot[3:])
                       for at in pair_spots(spot[:3], rot_matrix(*spot[3:]), scale, layout))
        moved, twin = ([t5r.Sub(s.type, (row | {'DATA': at}).get(s.type, s.data)) for s in src.rec.subrecords]
                       for row, at in zip(named, (right, left)))
        self._file(src, path, cells, [(src.rec.form_id, moved),
                                      (self._new_id('reference', fid), [s for s in twin if s.type in _REF_KEPT])])

    def _file(self, src: Source, path: tuple, cells: dict, refs: list) -> None:
        """File references, (FormID, subrecords) each, in the cell and group `src` lies in."""
        labels = {kind: merged_id(struct.unpack('<I', label)[0], src.to_merged)
                  for kind, label in path if kind in (_WORLD_CHILDREN, _CELL_CHILDREN, *_REF_GROUPS)}
        row = cells.setdefault(labels[_CELL_CHILDREN], (labels.get(_WORLD_CHILDREN), []))
        kind = next(kind for kind in _REF_GROUPS if kind in labels)
        row[1].extend((kind, self.patch.packed(src, new, self._body(src, body))) for new, body in refs)

    def _cells(self, cells: dict) -> None:
        """Hand the patch the cells holding placed pairs, with their worldspaces, each a copy of its winning record."""
        worlds = {world for world, _refs in cells.values()} - {None}
        found = self.order.winners({'CELL', 'WRLD'}, set(cells) | worlds)
        for fid in worlds:
            self.patch.worlds[fid] = self._copied(found[fid][0])
        for fid, (world, refs) in cells.items():
            src, path = found[fid]
            blocks = [(kind, label) for kind, label in path if kind in _BLOCKS]
            self.patch.cells.append((self._copied(src), world, blocks, refs))

    def _copied(self, src: Source) -> tuple:
        """A cell's or worldspace's winning record, packed for the patch."""
        dropped = _WORLD_DROPPED if src.rec.type == 'WRLD' else ()
        return self.patch.packed(src, src.rec.form_id, self._body(src, [s for s in src.rec.subrecords if s.type not in dropped]))


def hand_slots(flags: int, side: int) -> int:
    """The slots one hand of an addon claims: its hand, its own forearm if the pair hid both, the right's jewelry."""
    sleeve = flags & _FOREARMS
    return (_RIGHT | (_RIGHT_FOREARM if sleeve else 0) | flags & _JEWELRY) if side else _LEFT | sleeve


def _counted(subs: list) -> list:
    """Subrecords with their item count (COCT) made that of the CNTO among them."""
    total = struct.pack('<I', sum(s.type == 'CNTO' for s in subs))
    return [t5r.Sub('COCT', total) if s.type == 'COCT' else s for s in subs]


def _kept_textures(data: bytes, kept: list) -> bytes:
    """An alternate-texture list for a model holding only the shapes numbered `kept`; b'' when none is left."""
    rows = [struct.pack('<I', len(name)) + name + data[at:at + 4] + struct.pack('<I', kept.index(shape))
            for name, at, shape in alt_textures(data) if shape in kept]
    return struct.pack('<I', len(rows)) + b''.join(rows) if rows else b''
