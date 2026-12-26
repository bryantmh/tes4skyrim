"""
Which loose files in a shared Data folder a plugin owns.

A loose file belongs to a plugin when:

* it overrides a path in an archive the plugin claims (`get_bsa_files`): the
  engine always loads the loose copy;
* the plugin names it (`asset_refs`, with the engine's naming rules) and no
  master names it or ships it in a claimed archive;
* it sits in the plugin's own voice folder, `sound\\voice\\<plugin>\\`;
* it is a texture a mesh the plugin owns names, and nothing above claimed it.

Every key is a normalized path (`asset_refs.normalize`); files are found
through an index of real names, so the lookup never depends on how the
filesystem folds case.

See: docs/commentary/asset_convert_loose_files.md
"""

import functools
import os
import re
from pathlib import Path

from asset_convert.sources import asset_refs, source_registry
from asset_convert.sources.bsa_extract import get_bsa_files, list_entries, should_extract_file
from core.plugin_masters import master_chain, master_dir
from source_paths import resolve_plugin_path

#: Top-level Data folders whose files a record can name.
ASSET_TOPS = ('meshes', 'textures', 'icons', 'bookart', 'sound', 'music', 'trees', 'video')

#: The folders a path of each extension is resolved under when it names none.
_ROOTS = {'.nif': ('meshes',), '.kf': ('meshes',), '.egm': ('meshes',), '.tri': ('meshes',),
          '.egt': ('meshes', 'textures'), '.dds': ('textures', 'icons'), '.tga': ('textures', 'icons'),
          '.bmp': ('textures', 'icons'), '.spt': ('trees',), '.wav': ('sound', 'music'),
          '.mp3': ('sound', 'music'), '.ogg': ('sound', 'music'), '.xwm': ('sound', 'music'),
          '.bik': ('video',)}

#: Morrowind's voice folder: staged per speaker by `stage_voices`, never copied as sound effects.
_TES3_VOICE_PREFIX = 'sound\\vo\\'

#: Bookkeeping an older build left in an asset folder, listing the loose files it copied there.
COPIES_NAME = '.loose_copies.json'

#: A texture path inside mesh bytes; a printable length byte may lead it, so `texture_names` trims one.
_NIF_TEXTURE = re.compile(rb'[\x21-\x7e][\x20-\x7e]{0,250}?\.(?:dds|tga|bmp)', re.I)


# ---------------------------------------------------------------------------
# Keys and the loose index
# ---------------------------------------------------------------------------

def forget() -> None:
    """Drop every loose index this process built."""
    _index_of.cache_clear()


def loose_index(data_dir) -> dict:
    """{key: real path} of the asset files in `data_dir`, built once per process (`_index_of`)."""
    return _index_of(os.path.abspath(str(data_dir)))


@functools.lru_cache(maxsize=None)
def _index_of(data_dir: str) -> dict:
    """{key: real path} of every asset file under the asset folders of `data_dir`.

    Takes what archive extraction takes (`should_extract_file`): no `.lip`, and
    no extensionless file such as a mod manager's folder marker. Callers never
    change the dict.
    """
    try:
        return _walk_index(data_dir, [e.path for e in os.scandir(data_dir)
                                      if e.is_dir() and e.name.lower() in ASSET_TOPS])
    except OSError:
        return {}


def index_under(data_dir, under: tuple) -> dict:
    """`loose_index` of the folders `under` alone (keys ending in a backslash), read afresh."""
    data_dir = os.path.abspath(str(data_dir))
    return _walk_index(data_dir, [os.path.join(data_dir, *lead.strip('\\').split('\\')) for lead in under])


def _walk_index(data_dir: str, folders: list) -> dict:
    """{key: real path} of every asset file under `folders`, keyed from `data_dir`."""
    index = {}
    for folder in folders:
        for root, _dirs, files in os.walk(folder):
            lead = os.path.relpath(root, data_dir)
            for name in files:
                if os.path.splitext(name)[1] and should_extract_file(name):
                    index[asset_refs.normalize(f'{lead}\\{name}')] = Path(root, name)
    return index


def rooted(key: str) -> list:
    """The Data-relative keys `key` can mean: itself when it names a top folder, else under each root."""
    if key.endswith('\\'):
        return [key] if key.split('\\', 1)[0] in ASSET_TOPS else ['sound\\' + key]
    if key.split('\\', 1)[0] in ASSET_TOPS:
        return [key]
    return [f'{root}\\{key}' for root in _ROOTS.get(os.path.splitext(key)[1], ())]


def expand(refs, tes3: bool) -> set:
    """Every Data-relative key `refs` can resolve to, naming rules included."""
    out = set()
    for ref in refs:
        for variant in asset_refs.variants(ref, tes3):
            out.update(rooted(variant))
    return out


def archive_keys(data_dir, plugin) -> dict:
    """{key: archive name} of every file in the archives `plugin` claims, later archives winning."""
    keys = {}
    for bsa in get_bsa_files(data_dir, plugin):
        try:
            entries = list_entries(bsa)[2]
        except (OSError, ValueError) as exc:
            print(f"  WARNING: cannot list {bsa.name}: {exc}")
            continue
        keys.update((asset_refs.normalize(entry[0]), bsa.name) for entry in entries)
    return keys


# ---------------------------------------------------------------------------
# Ownership
# ---------------------------------------------------------------------------

def plugin_refs(folder, plugin: str, export_dir) -> set:
    """The keys `plugin`'s export at `folder` names, collected from its binary if the export predates them.

    An empty set, with a warning, when neither the file nor the binary exists.
    """
    refs = asset_refs.ensure(folder, resolve_plugin_path(plugin, None, str(export_dir)))
    if refs is None:
        print(f"  WARNING: no asset paths for {plugin}: neither its export nor its binary was found")
        return set()
    return refs


def master_claims(rec_dir, export_dir, tes3: bool) -> set:
    """Every key a master of `rec_dir`'s plugin names or ships in a claimed archive."""
    claimed = set()
    for name in master_chain(rec_dir):
        claimed |= expand(plugin_refs(master_dir(rec_dir, name), name, export_dir), tes3)
        folder = source_registry.directory_for(export_dir, name)
        if folder:
            claimed |= set(archive_keys(folder, name))
    return claimed


def _named(refs, index: dict, tes3: bool) -> set:
    """The index keys `refs` name, whole folders for a folder reference."""
    found = set()
    for key in expand(refs, tes3):
        if key.endswith('\\'):
            found.update(k for k in index if k.startswith(key) and '\\' not in k[len(key):])
        elif key in index:
            found.add(key)
    return found


def owned_keys(plugin: str, index: dict, claimed: dict, masters: set, tes3: bool, refs) -> set:
    """The keys of `index` that `plugin` owns, before the texture closure.

    `claimed` is `archive_keys` of the plugin's own archives, `masters` what
    `master_claims` gives its masters (None for a masterless plugin, which also
    owns the loose `music` folder), `refs` the keys its records name.
    """
    named = _named(refs, index, tes3) - (masters or set())
    voice = f'sound\\voice\\{plugin.lower()}\\'
    music = 'music\\' if masters is None else None
    owned = named | {k for k in index if k in claimed or k.startswith(voice) or (music and k.startswith(music))}
    if tes3:
        owned = {k for k in owned if not k.startswith(_TES3_VOICE_PREFIX)}
    return owned


def texture_names(data: bytes, tes3: bool):
    """Yield every key the texture paths inside one mesh's bytes can mean."""
    for match in _NIF_TEXTURE.finditer(data):
        raw = match.group(0).decode('cp1252', 'replace')
        for text in (raw, raw[1:]):
            yield from expand([asset_refs.normalize(text)], tes3)


def texture_closure(meshes, free: set, tes3: bool) -> set:
    """The keys of `free` (loose textures nobody owns) that the mesh bytes `meshes` (an iterable) name."""
    found = set()
    for data in meshes:
        if not free - found:
            break
        found.update(k for k in texture_names(data, tes3) if k in free)
    return found
