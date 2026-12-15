"""
The asset files a plugin's records name, collected from its source binary.

The export reads every record of a plugin anyway, so it collects these as it
goes and writes them beside the record dumps as `_ASSET_REFS.txt`. A path is
any string in any subrecord, script text included, that ends in an asset
extension. Each is stored as written, normalized (`normalize`), never resolved
against a folder: which folder holds it is the reader's question
(`loose_assets`).

See: docs/commentary/asset_convert_loose_files.md#what-a-plugin-names
"""

import os
import re

from tes4_export import tes3_reader, tes4_reader, text_encoding

#: File the export writes into each plugin's record folder.
REFS_NAME = '_ASSET_REFS.txt'

#: Extensions of files a record or script names by path.
EXTENSIONS = ('.nif', '.kf', '.dds', '.tga', '.bmp', '.spt', '.egm', '.egt',
              '.tri', '.wav', '.mp3', '.ogg', '.xwm', '.bik')

#: Texture extensions; a name in one of the others also resolves as `.dds`.
_SWAPPED_TEXTURE_EXTS = ('.tga', '.bmp')

#: Characters that end one string inside a subrecord or one token of script text.
_SPLIT = re.compile(r'[\x00\r\n"]')

_PATH_END = re.compile(r'\.(?:' + '|'.join(e[1:] for e in EXTENSIONS) + r')$', re.I)

#: The same extensions in raw bytes: a subrecord without one is never decoded.
_RAW_EXT = re.compile(rb'\.(?:' + b'|'.join(e[1:].encode() for e in EXTENSIONS) + rb')', re.I)


def subrecord_refs(signature: str, field: str, data: bytes, decode) -> list:
    """The keys one subrecord names; `decode` turns its bytes into text."""
    folder = sound_folder(signature, field, decode(data)) if signature == 'SOUN' else None
    if folder:
        return [folder]
    if not _RAW_EXT.search(data):
        return []
    return list(strings_in(decode(data)))


def spell(path: str) -> str:
    """One asset path in its authored case: single backslashes, unrooted; `normalize` lowercases it."""
    key = path.strip().replace('/', '\\')
    while '\\\\' in key:
        key = key.replace('\\\\', '\\')
    return key.strip('\\')


def normalize(path: str) -> str:
    """One asset path as a comparison key: lowercase, single backslashes, unrooted."""
    return spell(path).lower()


def strings_in(text: str):
    """Yield every asset path `text` names, one subrecord's or one script's worth.

    A token may carry a script command before an unquoted path
    (`StreamMusic Special\\a.mp3`), so each suffix after a space is yielded too;
    only names that exist ever resolve.
    """
    for token in _SPLIT.split(text):
        token = token.strip()
        if not token or not _PATH_END.search(token):
            continue
        yield normalize(token)
        for i, ch in enumerate(token):
            if ch == ' ':
                yield normalize(token[i + 1:])


def sound_folder(signature: str, field: str, text: str):
    """The folder key a TES4-family SOUN's extensionless `FNAM` names, else None.

    Such a sound plays a file from that folder, so the folder is the reference.
    See: docs/commentary/tes5_import_sound.md#anam-paths
    """
    if signature != 'SOUN' or field != 'FNAM':
        return None
    name = text.split('\x00', 1)[0].strip()
    if not name or os.path.splitext(name)[1]:
        return None
    return normalize(name) + '\\'


def record_refs(strings) -> set:
    """The keys one record names, with bare names also read beside its other paths.

    A creature's body parts and animations (`NIFZ`, `KFFZ`) are named relative
    to its model's folder, so every bare name is also joined to each folder the
    record's own paths sit in.
    """
    names = set(strings)
    folders = {n.rsplit('\\', 1)[0] for n in names if '\\' in n}
    for name in [n for n in names if '\\' not in n]:
        names.update(f'{folder}\\{name}' for folder in folders)
    return names


def record_keys(rec, decode) -> set:
    """Every key one parsed record (TES3 or TES4 family) names."""
    found = []
    for sub in rec.subrecords:
        found.extend(subrecord_refs(rec.type, sub.type, sub.data, decode))
    return record_refs(found)


def collect(records, decode) -> set:
    """Every key the parsed `records` name."""
    found = set()
    for rec in records:
        found |= record_keys(rec, decode)
    return found


def variants(key: str, tes3: bool) -> list:
    """`key` and the other files the engine loads for it by its naming rules.

    Every game: a `.tga`/`.bmp` texture is also looked up as `.dds`. Morrowind:
    an animated model `d\\m.nif` loads `d\\xm.nif` and `d\\xm.kf`. TES4 and
    Fallout: a model's `_far.nif` distant copy and FaceGen `.egm`/`.tri`, a
    texture's `_n`/`_g` maps and `.egt`.
    See: docs/commentary/asset_convert_loose_files.md#naming-rules
    """
    stem, ext = os.path.splitext(key)
    out = [key]
    if ext in _SWAPPED_TEXTURE_EXTS:
        out.append(stem + '.dds')
        ext = '.dds'
    if ext == '.nif':
        if tes3:
            folder, _sep, base = stem.rpartition('\\')
            x_stem = f'{folder}\\x{base}' if folder else f'x{base}'
            out.extend((x_stem + '.nif', x_stem + '.kf'))
        else:
            out.extend((stem + '_far.nif', stem + '.egm', stem + '.tri'))
    elif ext == '.dds' and not tes3:
        out.extend((stem + '_n.dds', stem + '_g.dds', stem + '.egt'))
    return out


def write(record_dir, refs) -> None:
    """Write `refs` (keys) as `record_dir`/`REFS_NAME`, sorted, one per line."""
    os.makedirs(record_dir, exist_ok=True)
    with open(os.path.join(record_dir, REFS_NAME), 'w', encoding='utf-8') as fh:
        fh.write(''.join(f'{key}\n' for key in sorted(refs)))


def read(record_dir):
    """The keys `record_dir`'s plugin names; None when its export predates the file."""
    path = os.path.join(str(record_dir), REFS_NAME)
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as fh:
        return {line.rstrip('\n') for line in fh if line.strip()}


def _header_codec(record_dir) -> str:
    """The text code page `record_dir`'s export recorded, else Western."""
    try:
        with open(os.path.join(str(record_dir), '_HEADER.txt'), encoding='utf-8') as fh:
            for line in fh:
                key, _eq, value = line.partition('=')
                if key == text_encoding.HEADER_KEY and value.strip():
                    return value.strip()
    except OSError:
        pass
    return 'cp1252'


def from_binary(source_path, codec: str) -> set:
    """Every key the plugin binary at `source_path` names, decoded in `codec`."""
    decode = lambda data: data.decode(codec, 'replace')
    if tes3_reader.is_tes3(source_path):
        return collect(tes3_reader.read_file(source_path)[1], decode)
    return collect(tes4_reader.read_file(source_path)[1], decode)


def ensure(record_dir, source_path):
    """The keys `record_dir`'s plugin names, collected once from `source_path` when no `REFS_NAME` holds them.

    The binary is read when the export predates the collection or is its first
    one, still being written, and the result is written to `record_dir` (made if
    need be), so every later run reads the file. None when neither exists.
    """
    refs = read(record_dir)
    if refs is None and source_path and os.path.isfile(source_path):
        print(f"  Collecting the asset paths {os.path.basename(str(source_path))} names from its binary")
        refs = from_binary(source_path, _header_codec(record_dir))
        write(record_dir, refs)
    return refs
