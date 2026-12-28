#!/usr/bin/env python3
"""Generate the body-slot patch: a Skyrim load order made to share the conversion's body slots.

The conversion wears the lower body in slot 49, the left hand in 33 and the
right hand in 59 (Morrowind pauldrons in 57/58, which hide nothing). Vanilla
Skyrim draws the body and both hands as single files, so the patch points
every vanilla skin addon wearing them at the split meshes -- torso / legs,
left / right hand, first person included -- and adds the split-off section as
a new addon on the same skins. Every other slot-32 item also claims 49 and
every slot-33 item also claims 59, so Skyrim armor hides exactly what it hid;
every race drawing slot 33 in first person draws 59 and the pauldrons' 57/58
there too.

All input plugins merge into ONE patch, each a master, FormIDs remapped into
the merged master list and unreferenced masters dropped; each record is its
load-order winner. The conversion's own plugins already use the layout and are
skipped, but for the presets they add to a race. Localized FULL/DESC are inlined from the masters' string tables.

Usage:
    python tools/creature/patch_body_slots.py "C:/.../Data/Skyrim.esm" -o patch.esp
    python tools/creature/patch_body_slots.py Skyrim.esm Dawnguard.esm --meshes-root out/meshes
    python tools/creature/patch_body_slots.py Skyrim.esm --language german --no-esl

See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

import argparse
import mmap
import os
import struct
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _REPO_ROOT)

import tools.esm.tes5_esm_reader as t5r
from asset_convert import paths
from asset_convert.character.body_slots import SECTIONS, SPLIT_STEMS, split_mesh_path, write_split_meshes
from asset_convert.sources.skyrim_assets import set_skyrim_data
from core.python_cmd import read_names
from output_layout import BODY_SLOTS_PATCH
from tes4_export.derived_formids import derive_unique
from tes5_import.base.tes5_reader import records
from tes5_import.base.writer import (
    FORM_VERSION_SSE,
    HEDR_VERSION_SSE,
    count_records_and_groups,
    pack_group,
    pack_record,
    pack_string_subrecord,
    pack_subrecord,
    pack_top_group,
)
from tools.creature.formid_layout import formid_tops, remap
from tools.creature.patch_gauntlets import GauntletSplit, LoadOrder
from tools.creature.patch_models import WORN
from tools.creature.patch_records import (PATCH_LOCAL, Source, biped_flags, header_masters, load_string_tables, localized,
                                         master_map,                                         merged_id, merged_refs, with_biped_flags, zstring)
from tools.creature.patch_sleeves import split_sleeve_models

#: Letters of plugin names the patch's description holds; a field ends at 65,535 bytes.
LONGEST_LIST = 4000
#: Header author of the conversion's own plugins, which already use the layout.
CONVERTER_AUTHOR = 'TES4-to-TES5 Converter'

#: BOD2 bits of slots 32, 33, 34, 38, 49, 59 and 60.
_SLOT_32, _SLOT_33, _SLOT_34, _SLOT_38, _SLOT_49, _SLOT_59, _SLOT_60 = (1 << slot - 30 for slot in (32, 33, 34, 38, 49, 59, 60))

#: BOD2 bits of the pauldron slots 57 and 58.
_PAULDRONS = (1 << 27) | (1 << 28)

#: Split file suffix -> (the slot its new addon claims and its skin ARMO gains, EditorID suffix).
_ADDON_SPLITS = {'legs': (_SLOT_49, 'Legs'), 'calves': (_SLOT_38, 'Calves'), 'right': (_SLOT_59, 'RightHand')}

#: (slot an item claims, the slot it then also claims).
_ITEM_EXTRAS = ((_SLOT_32, _SLOT_49), (_SLOT_33, _SLOT_59))

#: The right forearm, for what draws it: an addon and a race.
_FOREARM_EXTRA = (_SLOT_34, _SLOT_60)

#: Record type -> its extras; a race's slots are the ones it draws in first person, so it gains 59, 60 and 57/58.
EXTRAS = {'ARMO': _ITEM_EXTRAS, 'ARMA': (*_ITEM_EXTRAS, _FOREARM_EXTRA),
          'RACE': ((_SLOT_33, _SLOT_59 | _PAULDRONS), _FOREARM_EXTRA)}

#: Record flag of a zlib-compressed record; the patch writes every record uncompressed.
_FLAG_COMPRESSED = 0x00040000

#: ARMA worn-model subrecords, and the texture hashes that describe the model they follow.
_MODEL_SUBS = frozenset({'MOD2', 'MOD3', 'MOD4', 'MOD5'})
_MODEL_HASHES = frozenset({'MO2T', 'MO3T', 'MO4T', 'MO5T'})

#: Records the patch reads: the armor, and the races and NPCs naming their skins (WNAM).
_READ_TYPES = {'ARMO', 'ARMA', 'RACE', 'NPC_'}

FLAG_ESL = 0x00000200

#: The patch's top groups, in the order the game's own files hold them.
_GROUP_ORDER = ('RACE', 'ARMO', 'CONT', 'NPC_', 'COBJ', 'LVLI', 'CELL', 'WRLD', 'ARMA', 'OTFT')

#: Group types: a worldspace's children and a cell's.
_WORLD_CHILDREN, _CELL_CHILDREN = 1, 6

# ---------------------------------------------------------------------------
# Record helpers
# ---------------------------------------------------------------------------

def _mesh(sub):
    """(stem, weight) of a worn model `<stem>_<weight>.nif`, or None."""
    base = zstring(sub.data).lower().replace('/', '\\').rsplit('\\', 1)[-1]
    stem, _, weight = os.path.splitext(base)[0].rpartition('_')
    return (stem, int(weight)) if stem and weight.isdigit() else None


def _skin_split(rec):
    """The split kind of an ARMA wearing a vanilla skin mesh the layout splits, or None."""
    for sub in rec.subrecords:
        mesh = _mesh(sub) if sub.type in ('MOD2', 'MOD3') else None
        if mesh and mesh[0] in SPLIT_STEMS:
            return SPLIT_STEMS[mesh[0]]
    return None


def _model_data(sub, suffix: str):
    """A worn model pointed at split file `suffix`; unsplit models stay on the vanilla addon ('') only."""
    mesh = _mesh(sub)
    if mesh and mesh[0] in SPLIT_STEMS:
        return split_mesh_path(mesh[0], mesh[1], suffix).encode('cp1252') + b'\x00'
    return None if suffix else sub.data


def _arma_sub_data(sub, flags: int, suffix: str, edid):
    """One ARMA subrecord's data in the split layout, or None to drop it."""
    if sub.type == 'EDID' and edid:
        return edid.encode('cp1252') + b'\x00'
    if sub.type in ('BOD2', 'BODT'):
        return with_biped_flags(sub, flags)
    if sub.type in _MODEL_SUBS:
        return _model_data(sub, suffix)
    return None if sub.type in _MODEL_HASHES else sub.data


def _arma_subs(rec, flags: int, suffix: str, edid=None) -> bytes:
    """An ARMA's subrecords wearing split file `suffix` (see _arma_sub_data)."""
    return b''.join(pack_subrecord(sub.type, data) for sub in rec.subrecords
                    if (data := _arma_sub_data(sub, flags, suffix, edid)) is not None)


def extended(flags: int, extras=_ITEM_EXTRAS) -> int:
    """Slot flags with each (claimed, extra) pair's extra added."""
    for have, extra in extras:
        flags |= extra if flags & have else 0
    return flags


# ---------------------------------------------------------------------------
# Load order
# ---------------------------------------------------------------------------

def _is_converted(header) -> bool:
    """True for the conversion's own plugins and an earlier patch."""
    return any(s.type == 'CNAM' and zstring(s.data) == CONVERTER_AUTHOR
               for s in header.subrecords)


def _merged_masters(plugins: list) -> list:
    """Every plugin's masters and the plugin itself, each after its own masters."""
    merged = {}
    for path, header in plugins:
        for name in header_masters(header) + [os.path.basename(path)]:
            merged.setdefault(name.lower(), name)
    return list(merged.values())


def _patched_plugins(input_paths: list) -> list:
    """[(path, header)] of the plugins the patch covers: readable, and not already in the layout."""
    plugins = []
    for path in input_paths:
        try:
            header = t5r.read_header(path)
        except (OSError, ValueError, struct.error) as exc:
            print(f'  WARNING: {os.path.basename(path)} cannot be read ({exc}) -- skipped')
            continue
        if _is_converted(header):
            print(f'{os.path.basename(path)}: a converted plugin, already in the layout -- skipped')
        else:
            plugins.append((path, header))
    return plugins


def _added_presets(input_paths: list) -> list:
    """[(path, header, {race FormID: its new RPRM FormIDs})] of the converted plugins adding presets to the race menu.

    See: docs/commentary/asset_convert_armor.md#added-presets
    """
    found = []
    for path in input_paths:
        header = t5r.read_header(path)
        if not _is_converted(header):
            continue
        own, races = len(header_masters(header)), {}
        with open(path, 'rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as raw:
            for rec in records(raw, b'RACE'):
                presets = [struct.unpack('<I', data)[0] for tag, data in rec.subs() if tag == b'RPRM' and data[3] == own]
                if presets and rec.form_id >> 24 != own:
                    races[rec.form_id] = presets
        found += [(path, header, races)] if races else []
    return found


def list_presets(resolved: dict, added: list, merged: list) -> None:
    """Append each plugin's `added` presets to the load-order winner of their race."""
    for path, header, races in added:
        to_merged = master_map(header_masters(header) + [os.path.basename(path)], merged)
        own = to_merged[len(to_merged) - 1]
        for fid, presets in races.items():
            src = resolved[merged_id(fid, to_merged)]
            slot = max(src.to_merged) + 1
            last = max(i for i, sub in enumerate(src.rec.subrecords) if sub.type == 'RPRM')
            src.rec.subrecords[last + 1:last + 1] = [t5r.Sub('RPRM', struct.pack('<I', slot << 24 | preset & 0xFFFFFF))
                                                     for preset in presets]
            src.to_merged[slot] = own


def _resolve(plugins: list, merged: list, language: str) -> tuple:
    """(merged FormID -> Source of every ARMO/ARMA/RACE's load-order winner, the skins RACE/NPC_ name)."""
    resolved, skins = {}, set()
    for path, _header in plugins:
        header, records, localized = t5r.read_tes5_file(path, parse_types=_READ_TYPES)
        to_merged = master_map(header_masters(header) + [os.path.basename(path)], merged)
        tables = load_string_tables(path, language) if localized else {}
        for rec in records:
            if rec.type in EXTRAS:
                resolved[merged_id(rec.form_id, to_merged)] = Source(
                    rec, os.path.basename(path), dict(to_merged) if rec.type == 'RACE' else to_merged, tables, localized)
            skins.update(merged_id(struct.unpack_from('<I', s.data)[0], to_merged)
                         for s in rec.subrecords if s.type == 'WNAM' and len(s.data) == 4)
    return resolved, skins


# ---------------------------------------------------------------------------
# Patching
# ---------------------------------------------------------------------------

class _Patch:
    """The patch's records, each in its source plugin's master space with its map into merged space.

    A merged index can pass 255 before unreferenced masters are dropped, so
    records are only renumbered once the final master list is known.
    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """

    def __init__(self, resolved: dict, patch_index: int):
        """Empty patch over `resolved`; its own records take merged master index `patch_index`."""
        self.resolved = resolved
        self.patch_index = patch_index
        self.records = {}
        self.cells, self.worlds = [], {}
        self.next_id = 0x800
        self.minted, self.derived = set(), {}
        self.warnings = []

    def packed(self, src: Source, form_id: int, subs: bytes, sig: str = None) -> tuple:
        """(a record built in `src`'s own master space, the map of that space); of `src`'s type and flags unless `sig`."""
        flags = 0 if sig else src.rec.flags & ~_FLAG_COMPRESSED
        rec_bytes = pack_record(sig or src.rec.type, form_id, flags, subs, src.rec.form_version or FORM_VERSION_SSE)
        return rec_bytes, {**src.to_merged, PATCH_LOCAL: self.patch_index}

    def emit(self, src: Source, form_id: int, subs: bytes, sig: str = None) -> None:
        """Queue a `packed` record in its type's group."""
        self.records.setdefault(sig or src.rec.type, []).append(self.packed(src, form_id, subs, sig))

    def new_id(self, key: str) -> int:
        """The FormID of the record `key` names: the same whatever else the load order holds."""
        return int(derive_unique(key, PATCH_LOCAL, self.minted, self.derived), 16)

    def every_record(self) -> list:
        """Every queued record: the plain groups', then the cells', references' and worldspaces'."""
        placed = [row for cell, _world, _blocks, refs in self.cells for row in (cell, *(ref for _kind, ref in refs))]
        return [row for group in self.records.values() for row in group] + placed + list(self.worlds.values())

    def split_skins(self) -> dict:
        """Split every skin addon wearing a split mesh; {its merged FormID: [(new addon's local id, its bit)]}."""
        added = {}
        for fid, src in self.resolved.items():
            kind = _skin_split(src.rec) if src.rec.type == 'ARMA' else None
            flags, _bod = biped_flags(src.rec)
            if kind is None or flags is None:
                continue
            splits = [_ADDON_SPLITS[suffix] + (suffix,) for suffix in SECTIONS[kind] if suffix]
            drop = sum(bit for bit, _tag, _suffix in splits)
            self.emit(src, src.rec.form_id, _arma_subs(src.rec, extended(flags, (_FOREARM_EXTRA,)) & ~drop, ''))
            edid = next((zstring(s.data) for s in src.rec.subrecords if s.type == 'EDID'),
                        f'{src.rec.form_id:08X}')
            added[fid] = []
            for bit, tag, suffix in splits:
                new_id = (PATCH_LOCAL << 24) | self.next_id
                self.next_id += 1
                self.emit(src, new_id, _arma_subs(src.rec, bit, suffix, f'TES4{edid}{tag}'))
                added[fid].append((new_id, bit))
        return added

    def rearmature(self, added: dict) -> set:
        """Append the new addons, and their skin bits, to every ARMO wearing a split addon.

        An addon draws only when its slots share a bit with its ARMO's, and an
        armor wearing a naked addon (Astrid's) still claims the item slots;
        returns the ARMOs patched.
        See: docs/commentary/asset_convert_armor.md#body-slot-layout
        """
        patched = set()
        for fid, src in self.resolved.items():
            refs = [ref for r in merged_refs(src) if r in added for ref in added[r]] \
                if src.rec.type == 'ARMO' else []
            flags, bod = biped_flags(src.rec)
            if not refs or flags is None:
                continue
            flags = extended(flags)
            for _new_id, skin_bit in refs:
                flags |= skin_bit
            last = [s for s in src.rec.subrecords if s.type == 'MODL'][-1]
            subs = b''
            for sub in src.rec.subrecords:
                data = with_biped_flags(sub, flags) if sub is bod else localized(sub, src, self.warnings)
                if data is not None:
                    subs += pack_subrecord(sub.type, data)
                if sub is last:
                    subs += b''.join(pack_subrecord('MODL', struct.pack('<I', r)) for r, _bit in refs)
            self.emit(src, src.rec.form_id, subs)
            patched.add(fid)
        return patched

    def extend_items(self, skip: set, sleeves: dict) -> int:
        """Give every record its `EXTRAS`, skins aside, and an addon its models in `sleeves`; how many changed.

        See: docs/commentary/asset_convert_armor.md#body-slot-layout
        """
        changed = 0
        for fid, src in self.resolved.items():
            flags, bod = biped_flags(src.rec)
            new = flags if fid in skip or flags is None else extended(flags, EXTRAS[src.rec.type])
            if new == flags:
                continue
            models = {sig: model.encode('cp1252') + b'\x00' for sig, model in sleeves.get(fid, {}).items()}
            stale = {WORN[sig][0] for sig in models}
            subs = b''.join(pack_subrecord(s.type, with_biped_flags(s, new) if s is bod else models.get(s.type, d))
                            for s in src.rec.subrecords
                            if s.type not in stale and (d := localized(s, src, self.warnings)) is not None)
            self.emit(src, src.rec.form_id, subs)
            changed += 1
        return changed


def _skin_parts(resolved: dict, skins: set) -> set:
    """The skins races and NPCs wear and every addon they hold: never given item slots."""
    parts = set(skins)
    for fid in skins:
        if fid in resolved:
            parts.update(merged_refs(resolved[fid]))
    return parts


def _finalize(patch: _Patch, merged: list) -> tuple:
    """(final masters, the packed top groups) with unreferenced masters dropped."""
    used = {to_merged.get(top, top) for rec_bytes, to_merged in patch.every_record() for top in formid_tops(rec_bytes)}
    final = [m for i, m in enumerate(merged) if i in used]
    to_final = {old: new for new, old in enumerate(i for i in range(len(merged)) if i in used)}
    to_final[patch.patch_index] = len(final)
    if len(final) > 254:
        raise SystemExit(f'ERROR: the patch needs {len(final)} masters; a plugin can have 254. '
                         f'Deselect plugins that carry no armor.')

    def moved(packed: tuple) -> bytes:
        """A queued record in the final master space."""
        return remap(packed[0], {src: to_final[m] for src, m in packed[1].items() if m in to_final})

    groups = {sig: b''.join(map(moved, group)) for sig, group in patch.records.items()}
    groups |= _cell_groups([(moved(cell), world, blocks, [(kind, moved(ref)) for kind, ref in refs])
                            for cell, world, blocks, refs in patch.cells],
                           {fid: moved(world) for fid, world in patch.worlds.items()})
    return final, b''.join(pack_top_group(sig, groups[sig]) for sig in _GROUP_ORDER if groups.get(sig))


def _cell_groups(cells: list, worlds: dict) -> dict:
    """{'CELL': interior cells, 'WRLD': worldspaces} as group contents, from final records in the blocks they came from."""
    tree = {}
    for cell, world, blocks, refs in cells:
        label = cell[12:16]
        inner = b''.join(pack_group(kind, label, b''.join(ref for at, ref in refs if at == kind))
                         for kind in sorted({at for at, _ref in refs}))
        tree.setdefault(world, {}).setdefault(tuple(blocks), []).append(cell + pack_group(_CELL_CHILDREN, label, inner))
    out = {'CELL': _blocks(tree.pop(None, {})), 'WRLD': b''}
    for world, held in tree.items():
        out['WRLD'] += worlds[world] + pack_group(_WORLD_CHILDREN, worlds[world][12:16], _blocks(held))
    return out


def _blocks(held: dict) -> bytes:
    """Packed cells inside their blocks and sub-blocks; a worldspace's persistent cell, in neither, comes first."""
    out, blocks = b''.join(held.get((), [])), {}
    for path, cells in sorted(row for row in held.items() if row[0]):
        blocks.setdefault(path[0], []).append(pack_group(*path[1], b''.join(cells)))
    return out + b''.join(pack_group(*block, b''.join(parts)) for block, parts in blocks.items())


def _pack_header(masters: list, num_records: int, next_object_id: int, esl: bool,
                 description: str) -> bytes:
    """The patch's TES4 header record."""
    subs = pack_subrecord('HEDR', struct.pack('<fII', HEDR_VERSION_SSE, num_records,
                                              next_object_id))
    subs += pack_string_subrecord('CNAM', CONVERTER_AUTHOR)
    subs += pack_string_subrecord('SNAM', description)
    for m in masters:
        subs += pack_string_subrecord('MAST', m)
        subs += pack_subrecord('DATA', b'\x00' * 8)
    return pack_record('TES4', 0, FLAG_ESL if esl else 0, subs, FORM_VERSION_SSE)


def patch_plugins(input_paths: list, output_path: str, language: str = 'english', esl: bool = True, meshes_root=None,
                  gauntlets: bool = False, folders: list = None) -> int:
    """Write ONE body-slot patch over `input_paths` (load order); how many records it holds.

    `meshes_root`: the folder the sleeves' and gauntlets' models are written under, neither split without it. A patch
    that splits the `gauntlets` is never light: a light plugin has too few ids for its records to keep theirs in every
    rebuild. `folders`: where the game's files are, winner first (default: the first plugin's folder).
    """
    plugins = _patched_plugins(input_paths)
    presets = _added_presets(input_paths)
    merged = _merged_masters(plugins + [(path, header) for path, header, _races in presets])
    resolved, skins = _resolve(plugins, merged, language)
    list_presets(resolved, presets, merged)
    patch = _Patch(resolved, len(merged))
    added = patch.split_skins()
    rearmatured = patch.rearmature(added)
    done = _skin_parts(resolved, skins) | set(added) | rearmatured
    files = folders or os.path.dirname(input_paths[0]), [os.path.basename(path) for path in input_paths], meshes_root
    if gauntlets:
        split = GauntletSplit(patch, LoadOrder(plugins, merged, language))
        split.choose(done, *files)
        split.run()
        done |= set(split.items)
    items = patch.extend_items(done, split_sleeve_models(resolved, done, *files) if meshes_root else {})
    for warning in patch.warnings[:20]:
        print(f'  WARNING: {warning}')
    total = len(patch.every_record())
    print(f'{len(added)} skin addons split, {len(rearmatured)} skins re-armatured, '
          f'{items} items given the split slots, {total} records')
    if not total:
        return 0
    masters, groups = _finalize(patch, merged)
    next_id = max([patch.next_id] + [(int(fid, 16) & 0xFFFFFF) + 1 for fid in patch.minted])
    out = _pack_header(masters, count_records_and_groups(groups), next_id, esl and not gauntlets,
                       'TES4 conversion body-slot patch over '
                       + ', '.join(os.path.basename(p) for p, _h in plugins)[:LONGEST_LIST] + '.')
    out += groups
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, 'wb') as f:
        f.write(out)
    print(f'Written: {output_path} ({total} records, masters: {masters})')
    return total


def main():
    """CLI: patch the given load order, and write the split skin meshes on request."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('plugins', nargs='+', help='TES5 plugins to patch, in load order')
    parser.add_argument('--data-folders', nargs='+', default=None,
                        help="the folders the game reads, winner first, its Data folder last (default: the first plugin's)")
    parser.add_argument('-o', '--output', default=None,
                        help=f'patch path (default: output/<finished mods>/{BODY_SLOTS_PATCH}.esp)')
    parser.add_argument('--meshes-root', default=None,
                        help='also write the split skin meshes, and sleeves with their arms apart, under this folder')
    parser.add_argument('--language', default='english',
                        help='string-table language for localized masters (default: english)')
    parser.add_argument('--no-esl', action='store_true', help='do not flag the patch ESL')
    parser.add_argument('--split-gauntlets', action='store_true',
                        help='also split gauntlets into a left and a right item; needs --meshes-root')
    args = parser.parse_args()
    args.plugins = read_names(args.plugins)
    if args.split_gauntlets and not args.meshes_root:
        parser.error('--split-gauntlets needs --meshes-root')
    missing = [p for p in args.plugins if not os.path.exists(p)]
    if missing:
        print(f'ERROR: plugin not found: {missing[0]}')
        return 1
    folders = read_names(args.data_folders) if args.data_folders else [os.path.dirname(os.path.abspath(args.plugins[0]))]
    set_skyrim_data(folders[-1])
    if args.meshes_root:
        written = write_split_meshes(args.meshes_root)
        print(f'{len(written)} split skin meshes written under {args.meshes_root}')
    out = args.output or os.path.join(paths.OUTPUT, BODY_SLOTS_PATCH, f'{BODY_SLOTS_PATCH}.esp')
    patch_plugins(args.plugins, out, language=args.language, esl=not args.no_esl,
                  meshes_root=args.meshes_root, gauntlets=args.split_gauntlets, folders=folders)
    return 0


if __name__ == '__main__':
    sys.exit(main())
