"""
The Morroblivion patch: one shared master holding every object Morroblivion
never converted.

Morroblivion resolves 89.3% of vanilla Morrowind's base records, so in
Morroblivion mode a dependent plugin routinely places objects its master
cannot supply. Dropping those placements loses authored content; minting them
in each plugin's own space makes every plugin needing the same object ship a
rival copy of it.

So the gap is filled ONCE, by a standalone plugin built from the vanilla ESMs
holding every base record Morroblivion lacks. Every Morroblivion-mode
conversion declares it as a master and borrows from it exactly as it borrows
from Morroblivion itself, and a conversion that cannot find it is refused like
any other missing master.

Only the assets those records name are extracted, so the patch ships the ~10%
of Morrowind's tree Morroblivion is missing rather than all of it.

This module holds the patch's names, ids and paths, which plugins and the
GUI read; `morrowind_patch_build` is its Export step. Every later step is the
ordinary pipeline stage run with `-f <patch>`, so `--build-morrowind-patch` is
those stages in order, and each also runs alone.

See: docs/commentary/tes4_export_morrowind.md#morroblivion-gap-patch
"""
import hashlib
import os
import re
import shutil
from pathlib import Path

from asset_convert.sources.source_registry import add_directory, directory_for
from core.plugin_masters import masters_from_export_header
from asset_convert.nif.morroblivion_textures import PATCH_NAME
from output_layout import plugin_out_root, record_dir
from tes5_import.base.text_reader import parse_export_file

from .morroblivion import archive_path
from .morroblivion_axis import SUBSTITUTION_BLACKLIST
from .morrowind_ids import IdIndex, load_index


#: Morroblivion's EditorID separators: a leading '0' and '_' written 'U'.
_EDID_SEP = re.compile(r'[_u]')


#: Derivation site for a gap fill; fixed so ids never move between builds.
PATCH_SITE = 'mwpatch'


#: The vanilla ESMs the patch is built from, in load order.
PATCH_SOURCES = ('Morrowind.esm', 'Tribunal.esm', 'Bloodmoon.esm')


#: The BSAs holding the assets those ESMs name.
PATCH_ARCHIVES = ('Morrowind.bsa', 'Tribunal.bsa', 'Bloodmoon.bsa')


#: Export subfolder holding the split pairs' child scripts until the Scripts step stages them.
PAIR_SCRIPTS_DIR = 'pair_scripts'


#: Derived ids live above Morroblivion's blocks, matching the export's own span.
_DERIVED_BASE = 0x00200000


_DERIVED_SPAN = 0x00D00000


def patch_formid(key, own_index: int = 0, site: str = PATCH_SITE) -> str:
    """The FormID of one gap fill, hashed from its (type, id) authored key within `site`.

    Keyed on authored data alone, so an id survives a rebuild and a plugin
    exported against an earlier patch still resolves. The type is part of the
    key because Morrowind's ids are unique only within one. `own_index` is the
    patch's load-order byte: how many masters it declares (`patch_masters`).
    See: docs/commentary/tes4_export_morrowind.md#per-type-id-namespaces
    """
    signature, record_id = key
    payload = ('%s\x00%s\x00%s' % (site, signature,
                                   record_id.lower())).encode('utf-8')
    offset = int.from_bytes(hashlib.md5(payload).digest()[:4], 'little')
    return '%08X' % ((own_index << 24)
                     | (_DERIVED_BASE + offset % _DERIVED_SPAN))


def patch_masters(export_dir: str, morroblivion) -> list:
    """The patch's master list: each Morroblivion plugin after its own masters.

    The patch overrides Morroblivion's records, which name its masters'
    objects, so it declares them too -- as xEdit's copy-as-override does.
    See: docs/commentary/tes4_export_morrowind.md#the-patch-masters-morroblivion
    """
    names = []
    for name in morroblivion:
        for master in masters_from_export_header(str(record_dir(export_dir, name))) + [name]:
            if master.lower() not in (n.lower() for n in names):
                names.append(master)
    return names


def patch_dir(export_dir: str) -> str:
    """Where the shared patch's export lives."""
    return str(record_dir(export_dir, PATCH_NAME))


def patch_exists(export_dir: str) -> bool:
    """Whether the shared patch has been built and can be borrowed from."""
    return os.path.isfile(os.path.join(patch_dir(export_dir), '_HEADER.txt'))


def source_paths(data_dir: str, names) -> tuple:
    """(present paths, missing names) for `names` in a Morrowind Data folder."""
    found, missing = [], []
    for name in names:
        path = os.path.join(data_dir or '', name)
        if os.path.isfile(path):
            found.append(path)
        else:
            missing.append(name)
    return found, missing


def supplied_index(export_dir: str, exports) -> IdIndex:
    """What the converted Morroblivion exports can already supply.

    Read unremapped: the patch asks only WHETHER an object exists, never
    under which load-order byte, so the borrower's own re-keying does not
    apply here.
    """
    index = IdIndex()
    for name in exports:
        index.merge(load_index(str(record_dir(export_dir, name))))
    return index


def blacklisted_bases(export_dir: str, exports) -> set:
    """Normalized ids Morroblivion supplies wearing a mesh we refuse.

    The base belongs to Morroblivion, so no mesh substitution reaches it; the
    only way to ship the authored object is to fill it from vanilla instead.
    See: docs/audits/morroblivion_mesh_axis_rotation.md#base-objects-not-meshes
    """
    out = set()
    for name in exports:
        directory = str(record_dir(export_dir, name))
        if not os.path.isdir(directory):
            continue
        for entry in os.listdir(directory):
            if not entry.endswith('.txt') or entry.startswith('_'):
                continue
            for rec in parse_export_file(os.path.join(directory, entry)):
                mesh = archive_path(rec.get('Model.MODL') or '')
                if mesh.replace(chr(92), chr(47)) in SUBSTITUTION_BLACKLIST \
                        and rec.get('EditorID'):
                    out.add(unmangle_editor_id(rec['EditorID']))
    return out


def unmangle_editor_id(editor_id: str) -> str:
    """Morroblivion's EditorID reduced to the Morrowind id it was made from.

    See: docs/audits/morroblivion_mesh_axis_rotation.md#pairing-the-bases
    """
    return _EDID_SEP.sub('', editor_id.lower()).lstrip('0')


def register_source(export_dir: str, data_dir: str) -> str:
    """Register the Morrowind Data Files folder the patch exports from; '' or the refusal.

    Registered so the Export step finds it and later conversions find vanilla meshes.
    """
    missing = source_paths(data_dir, PATCH_SOURCES)[1]
    if missing:
        return missing_message(data_dir, missing)
    add_directory(export_dir, data_dir)
    return ''


def source_dir(export_dir: str) -> str:
    """The registered Morrowind Data Files folder, or ''."""
    return directory_for(export_dir, PATCH_SOURCES[0]) or ''


def stage_pair_scripts(export_dir: str, out_root) -> int:
    """The patch's Scripts step: copy the saved child scripts to its script source; how many.

    See: docs/commentary/tes4_export_morrowind.md#split-pair-scripts
    """
    saved = sorted((Path(patch_dir(export_dir)) / PAIR_SCRIPTS_DIR).glob('*.psc'))
    dest = plugin_out_root(out_root, PATCH_NAME, export_dir) / 'scripts' / 'source'
    dest.mkdir(parents=True, exist_ok=True)
    for path in saved:
        shutil.copyfile(path, dest / path.name)
    return len(saved)


def missing_message(data_dir: str, missing: list) -> str:
    """The refusal naming each vanilla master the chosen folder lacks."""
    lines = ['That folder is not a Morrowind Data Files directory.', '',
             f'Looked in: {data_dir or "(nothing chosen)"}', '', 'Missing:']
    lines += [f'  {name}' for name in missing]
    return '\n'.join(lines)
