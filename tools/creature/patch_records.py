"""The records of a Skyrim load order as the body-slot patch reads and rewrites them.

See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

import os
import struct
from functools import lru_cache
from typing import NamedTuple

from asset_convert.sources.bsa_extract import read_bsa_files

#: Localized-string subrecords the patch copies -> the string table holding them.
_LSTRING_SUBS = {'FULL': 'strings', 'SHRT': 'strings', 'DESC': 'dlstrings'}

#: Master-index byte the patch's own new records carry until they are remapped.
PATCH_LOCAL = 0xFE


# ---------------------------------------------------------------------------
# String tables (.strings / .dlstrings, loose or in a BSA)
# ---------------------------------------------------------------------------

def _parse_strings_file(raw: bytes, length_prefixed: bool) -> dict:
    """Parse a Bethesda .strings/.dlstrings blob -> {id: bytes}."""
    count, _data_size = struct.unpack_from('<II', raw, 0)
    data_start = 8 + count * 8
    table = {}
    for i in range(count):
        sid, off = struct.unpack_from('<II', raw, 8 + i * 8)
        pos = data_start + off
        if length_prefixed:
            if pos + 4 > len(raw):
                continue
            (slen,) = struct.unpack_from('<I', raw, pos)
            table[sid] = raw[pos + 4:pos + 4 + slen].split(b'\x00')[0]
        else:
            end = raw.find(b'\x00', pos)
            table[sid] = raw[pos:end if end >= 0 else len(raw)]
    return table


def _string_langs(language: str) -> list:
    """`language` first, then every other shipped language as a fallback."""
    langs = [language.lower()]
    for fallback in ('english', 'french', 'german', 'italian', 'spanish',
                     'polish', 'russian', 'japanese', 'chinese'):
        if fallback not in langs:
            langs.append(fallback)
    return langs


def _bsa_strings(plugin_dir: str, stem: str, langs: list, missing: list) -> dict:
    """{ext: raw table} found in the BSAs beside the plugin, language order first."""
    found_raw = {}
    wanted = [f'strings\\{stem}_{lang}.{ext}' for ext in missing for lang in langs]
    bsas = sorted((f for f in os.listdir(plugin_dir) if f.lower().endswith('.bsa')),
                  key=lambda n: ('interface' not in n.lower(),
                                 not n.lower().startswith(stem.lower()), n.lower()))
    for bsa in bsas:
        try:
            found = read_bsa_files(os.path.join(plugin_dir, bsa), wanted)
        except Exception:
            continue
        for ext in missing:
            for lang in langs:
                key = f'strings\\{stem}_{lang}.{ext}'.lower()
                if ext not in found_raw and key in found:
                    found_raw[ext] = found[key]
        if all(ext in found_raw for ext in missing):
            break
    return found_raw


@lru_cache(maxsize=None)
def load_string_tables(plugin_path: str, language: str) -> dict:
    """{'strings': {id: bytes}, 'dlstrings': {id: bytes}} for a localized plugin; empty when absent."""
    plugin_dir = os.path.dirname(os.path.abspath(plugin_path))
    stem = os.path.splitext(os.path.basename(plugin_path))[0]
    langs = _string_langs(language)
    raws = {}
    for ext in ('strings', 'dlstrings'):
        for lang in langs:
            loose = os.path.join(plugin_dir, 'Strings', f'{stem}_{lang}.{ext}')
            if ext not in raws and os.path.exists(loose):
                with open(loose, 'rb') as f:
                    raws[ext] = f.read()
    missing = [ext for ext in ('strings', 'dlstrings') if ext not in raws]
    if missing:
        raws.update(_bsa_strings(plugin_dir, stem, langs, missing))
    return {'strings': _parse_strings_file(raws['strings'], False) if 'strings' in raws else {},
            'dlstrings': (_parse_strings_file(raws['dlstrings'], True)
                          if 'dlstrings' in raws else {})}


# ---------------------------------------------------------------------------
# Record helpers
# ---------------------------------------------------------------------------

class Source(NamedTuple):
    """A load-order-winning record and how to read it: its plugin's master map and strings."""

    rec: object
    plugin: str
    to_merged: dict
    tables: dict
    localized: bool


def zstring(data: bytes) -> str:
    """A null-terminated subrecord string."""
    return data.rstrip(b'\x00').decode('cp1252', errors='replace')


def biped_flags(rec):
    """(slot flags, the BOD2/BODT subrecord), or (None, None)."""
    sub = next((s for s in rec.subrecords if s.type in ('BOD2', 'BODT')), None)
    if sub is None or len(sub.data) < 4:
        return None, None
    return struct.unpack_from('<I', sub.data, 0)[0], sub


def with_biped_flags(sub, flags: int) -> bytes:
    """BOD2/BODT data with its slot flags replaced."""
    return struct.pack('<I', flags) + sub.data[4:]


def localized(sub, src: Source, warnings: list):
    """Subrecord data with a FULL/DESC string index inlined; None drops an unnamed FULL."""
    if not (src.localized and sub.type in _LSTRING_SUBS and len(sub.data) == 4):
        return sub.data
    (sid,) = struct.unpack_from('<I', sub.data, 0)
    text = src.tables[_LSTRING_SUBS[sub.type]].get(sid, b'') if sid else b''
    if sid and not text:
        warnings.append(f'{src.rec.type} {src.rec.form_id:08X}: {sub.type} string '
                        f'{sid:08X} not found in string tables -- emitting empty')
    if sub.type == 'FULL' and not text:
        return None
    return text + b'\x00'


def header_masters(header) -> list:
    """A plugin header's MAST list."""
    return [zstring(s.data) for s in header.subrecords if s.type == 'MAST']


def master_map(names: list, merged: list) -> dict:
    """{master index: merged index} of a plugin's masters `names`; Windows names one file in any letter case."""
    at = {name.lower(): i for i, name in enumerate(merged)}
    return {i: at[name.lower()] for i, name in enumerate(names)}


def merged_id(raw: int, to_merged: dict):
    """A FormID in a plugin's own master space moved to merged space, or None."""
    top = to_merged.get(raw >> 24)
    return None if top is None else (top << 24) | (raw & 0xFFFFFF)


def merged_refs(src: Source) -> list:
    """The merged FormIDs of an ARMO's armature (MODL) list."""
    out = []
    for sub in src.rec.subrecords:
        if sub.type == 'MODL' and len(sub.data) == 4:
            raw = struct.unpack_from('<I', sub.data)[0]
            if (raw >> 24) in src.to_merged:
                out.append((src.to_merged[raw >> 24] << 24) | (raw & 0xFFFFFF))
    return out
