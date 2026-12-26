"""Building the visual overhaul's plugin on a converted Redguard.esm.

Its garments and recipes convert like any plugin's. A record of Redguard.esm it changes is that file's converted record
byte for byte, but for the one field changed: an actor's outfit, a shop chest's contents, a form list's members.
See: docs/commentary/assets_redguard_visual_overhaul.md#overhaul-plugin
"""
import json
from pathlib import Path
import struct

from asset_convert.game_paths import namespace_for, set_namespace
from core.plugin_masters import get_masters_from_binary, masters_from_export_header
from tes4_export.redguard_overhaul_plugin import CHANGES

from .base.text_reader import get_formid, group_records_by_type, parse_export_directory, set_formid_index_offset
from .base.tes5_reader import records
from .base.writer import PluginWriter, pack_record, pack_subrecord
from .overrides.master_index import load_master_index
from .record_types.actor_common import build_outfit
from .record_types.item_ui_keywords import prepare
from .registry import IMPORT_DISPATCH

#: The record types the plugin adds, and those among them whose converter takes the writer.
TYPES, WEARABLE = ('ARMO', 'CLOT', 'COBJ'), ('ARMO', 'CLOT')


def import_overhaul(export_dir, redguard: Path, output_path: Path, output_root) -> None:
    """Write the plugin exported at `export_dir`, below Redguard's export, to `output_path`, over the converted `redguard`.

    Its other masters are found converted in `output_root`.
    """
    set_namespace(namespace_for(Path(export_dir).parent))
    names = [*get_masters_from_binary(str(redguard)), Path(redguard).name]
    authored = len(masters_from_export_header(str(export_dir)))
    set_formid_index_offset(len(names) - authored)
    try:
        writer = _built(export_dir, Path(redguard).read_bytes(), names, load_master_index(names, authored, str(output_root)))
    finally:
        set_formid_index_offset(0)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    writer.write(str(output_path))


def _built(export_dir, raw: bytes, names: list, index):
    """A writer holding the plugin's records, over the converted Redguard.esm `raw`; `names` are its masters, `index` theirs."""
    writer = PluginWriter(masters=names, is_esm=False, description='Redguard Visual Overhaul')
    by_type = group_records_by_type(parse_export_directory(str(export_dir), type_filter=set(TYPES)))
    writer.reserve_source_ids({get_formid(rec, 'FormID') for recs in by_type.values() for rec in recs})
    prepare(by_type, writer, index, 'Redguard Visual Overhaul', {})
    for sig in TYPES:
        for rec in by_type.get(sig, ()):
            made = IMPORT_DISPATCH[sig](rec, writer=writer) if sig in WEARABLE else IMPORT_DISPATCH[sig](rec)
            writer.add_record(made[:4].decode('ascii'), made)
    _change(raw, writer, json.loads((Path(export_dir) / CHANGES).read_text('utf-8')))
    return writer


def _form(fid: str) -> int:
    """An exported FormID as the converted plugin numbers it."""
    return get_formid({'at': fid}, 'at')


def _change(raw: bytes, writer, changes: dict) -> None:
    """Add every record of the converted Redguard.esm `raw` that `changes` names, changed; raises when one is not there."""
    outfits, stock, lists = ({_form(fid): value for fid, value in changes[kind].items()} for kind in ('outfits', 'stock', 'lists'))
    left = {*outfits, *stock, *lists}
    for rec in records(raw, b'NPC_', b'CONT', b'FLST'):
        if rec.form_id not in left:
            continue
        left.remove(rec.form_id)
        if rec.form_id in outfits:
            subs = _dressed(rec, writer, [_form(fid) for fid in outfits[rec.form_id]])
        elif rec.form_id in stock:
            subs = _stocked(rec.subs(), {_form(fid): count for fid, count in stock[rec.form_id].items()})
        else:
            subs = _listed(rec.subs(), [_form(fid) for fid in lists[rec.form_id]])
        body = b''.join(pack_subrecord(tag.decode('ascii'), data) for tag, data in subs)
        writer.add_record(rec.sig.decode('ascii'), pack_record(rec.sig.decode('ascii'), rec.form_id, rec.flags & ~COMPRESSED, body))
    if left:
        raise ValueError(f'Redguard.esm holds no {", ".join(f"{fid:08X}" for fid in sorted(left))}: import it again')


#: Record flag of a zlib-packed body; the copy is written plain.
COMPRESSED = 0x00040000


def _dressed(rec, writer, worn: list) -> list:
    """An actor's subrecords with an outfit of the garments `worn` in place of the one it has."""
    edid = rec.string(b'EDID')
    outfit = struct.pack('<I', build_outfit(writer, f'{edid}OverhaulOutfit', worn, rec.form_id))
    if rec.sub(b'DOFT') is None:
        raise ValueError(f'{edid} has no outfit to change')
    return [(tag, outfit if tag == b'DOFT' else data) for tag, data in rec.subs()]


def _stocked(subs: list, added: dict) -> list:
    """A chest's subrecords with the `added` {item: count} after what it holds."""
    last = max(i for i, (tag, _) in enumerate(subs) if tag in (b'CNTO', b'COED'))
    held = sum(tag == b'CNTO' for tag, _ in subs) + len(added)
    out = [(tag, struct.pack('<I', held) if tag == b'COCT' else data) for tag, data in subs]
    return out[:last + 1] + [(b'CNTO', struct.pack('<Ii', *entry)) for entry in added.items()] + out[last + 1:]


def _listed(subs: list, members: list) -> list:
    """A form list's subrecords with `members` in place of its own."""
    return [(tag, data) for tag, data in subs if tag != b'LNAM'] + [(b'LNAM', struct.pack('<I', fid)) for fid in members]
