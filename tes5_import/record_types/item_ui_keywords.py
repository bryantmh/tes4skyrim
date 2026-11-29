"""Type and icon keywords SkyUI's item lists read through TESRuntime's hook.

`prepare` decides each item's keywords from its authored data and writes (or
adopts from a master) one KYWD per EditorID; the item converters add
`item_keywords(rec)` to their KWDA. `write_icon_movie` packs the Pip-Boy
pictures a Fallout plugin's items name into that plugin's icon movie.

See: docs/commentary/asset_convert_ui_item_icons.md#keywords
"""

import os
from pathlib import Path

from asset_convert.character.morrowind_coverage import wearable_kind
from asset_convert.sources import source_registry
from asset_convert.sources.bsa_extract import get_bsa_files, read_bsa_files
from asset_convert.ui.item_icons import (GLYPH_MOVIE, icon_keyword, icon_movie,
                                         icon_movie_path, keyword_safe, type_keyword)
from asset_convert.ui.ui_menus import to_image
from core.plugin_masters import export_root

from .common import get_formid, get_int, get_str, pack_record, pack_string_subrecord
from .equipment_falloutnv import is_gun
from .world_falloutnv import is_fallout_export

#: (signature, Morrowind armor/clothing type) -> type key.
MORROWIND_TYPES = {
    ('ARMO', 2): 'LeftPauldron', ('ARMO', 3): 'RightPauldron', ('ARMO', 4): 'Greaves',
    ('ARMO', 6): 'LeftGauntlet', ('ARMO', 7): 'RightGauntlet',
    ('ARMO', 9): 'LeftBracer', ('ARMO', 10): 'RightBracer',
    ('CLOT', 0): 'Pants', ('CLOT', 5): 'RightGlove', ('CLOT', 6): 'LeftGlove',
    ('CLOT', 7): 'Skirt',
}

#: FO3/FNV gun anim type (DNAM.FalloutAnimType) -> type key.
GUN_TYPES = {3: 'Pistol', 4: 'Pistol', 5: 'Rifle', 6: 'AutomaticRifle', 7: 'Rifle',
             9: 'Launcher', 10: 'Thrown', 11: 'Mine', 12: 'Mine', 13: 'Thrown'}

#: Oblivion biped bits: upper body, lower body.
_UPPER_BODY, _LOWER_BODY = 1 << 2, 1 << 3

#: Record types whose items can carry these keywords.
ITEM_SIGNATURES = ('ARMO', 'CLOT', 'WEAP', 'AMMO', 'ALCH', 'MISC', 'BOOK', 'KEYM')

#: The folder below which a Pip-Boy picture's path names its frame.
_PIPBOY_DIR = 'pipboyimages\\'

#: Source FormID -> its keyword FormIDs, for this run.
_ITEM_KEYWORDS: dict = {}


# ---------------------------------------------------------------------------
#  What each item is
# ---------------------------------------------------------------------------

def type_key(rec: dict, sig: str, fallout: bool):
    """The item's type key from its authored data, or None; `fallout` for a FO3/FNV source."""
    if fallout:
        if sig == 'WEAP' and is_gun(rec):
            return GUN_TYPES.get(get_int(rec, 'DNAM.FalloutAnimType', -1))
        return 'Ammo' if sig == 'AMMO' else None
    kind = wearable_kind(rec)
    if kind is not None:
        return MORROWIND_TYPES.get((sig, kind[1]))
    biped = get_int(rec, 'BMDT.BipedFlags')
    if sig in ('ARMO', 'CLOT') and biped & _LOWER_BODY and not biped & _UPPER_BODY:
        return 'Greaves' if sig == 'ARMO' else 'Pants'
    return None


def picture_path(rec: dict) -> str:
    """The Fallout item's own inventory picture (below textures\\), lowercased, or ''."""
    path = (get_str(rec, 'ICON') or get_str(rec, 'Male.Icon') or get_str(rec, 'Female.Icon'))
    return path.replace('/', '\\').replace('\\\\', '\\').lower().strip()


def picture_frame(path: str) -> str:
    """A picture's frame name: its path below `pipboyimages\\`, without extension, keyword-safe."""
    stem = os.path.splitext(path)[0]
    return keyword_safe(stem.partition(_PIPBOY_DIR)[2] or stem).lower()


def _keyword_names(rec: dict, sig: str, movie: str, frames: dict, fallout: bool) -> list:
    """The type and icon keyword EditorIDs of one item; a Fallout icon only when `frames` holds its picture."""
    key = type_key(rec, sig, fallout)
    names = [type_keyword(key)] if key else []
    if fallout:
        frame = picture_frame(picture_path(rec))
        if frame in frames:
            names.append(icon_keyword(movie, frame))
    elif key:
        names.append(icon_keyword(GLYPH_MOVIE, key))
    return names


# ---------------------------------------------------------------------------
#  The keywords
# ---------------------------------------------------------------------------

def _keyword_fid(edid: str, writer, master_index, made: dict) -> int:
    """A master's keyword of this EditorID, else this plugin's own, written once."""
    if edid not in made:
        found = master_index.find_by_edid(b'KYWD', edid) if master_index is not None else 0
        if not found:
            found = writer.derive_formid('KYWD_ITEM_UI', edid)
            writer.add_record('KYWD', pack_record('KYWD', found, 0, pack_string_subrecord('EDID', edid)))
        made[edid] = found
    return made[edid]


def movie_name(plugin: str) -> str:
    """The icon movie name of `plugin`: its keyword-safe stem."""
    return keyword_safe(Path(plugin).stem)


def prepare(by_type: dict, writer, master_index, plugin: str, frames: dict) -> int:
    """Decide every item's keywords and write the ones the masters lack; returns the keyword count.

    `frames` holds the Fallout pictures `icon_frames` found; an item whose
    picture is missing keeps SkyUI's own icon.
    """
    _ITEM_KEYWORDS.clear()
    made: dict = {}
    movie, fallout = movie_name(plugin), is_fallout_export(by_type)
    for sig in ITEM_SIGNATURES:
        for rec in by_type.get(sig, []):
            names = _keyword_names(rec, sig, movie, frames, fallout)
            if names:
                _ITEM_KEYWORDS[get_formid(rec, 'FormID')] = [
                    _keyword_fid(n, writer, master_index, made) for n in names]
    return len(made)


def item_keywords(rec: dict) -> list:
    """The keyword FormIDs `prepare` chose for this item; empty when none."""
    return _ITEM_KEYWORDS.get(get_formid(rec, 'FormID'), [])


# ---------------------------------------------------------------------------
#  The Fallout icon movie
# ---------------------------------------------------------------------------

def _wanted_pictures(by_type: dict) -> dict:
    """{frame: texture path} of every picture this plugin's items name."""
    wanted = {}
    for sig in ITEM_SIGNATURES:
        for rec in by_type.get(sig, []):
            path = picture_path(rec)
            if path:
                wanted.setdefault(picture_frame(path), 'textures\\' + path)
    return wanted


def _read_pictures(data_dir: Path, plugins: list, wanted: set) -> dict:
    """{texture path: DDS bytes} of each wanted picture, loose files first, then each plugin's archives."""
    found = {}
    for rel in wanted:
        loose = data_dir / rel.replace('\\', '/')
        if loose.is_file():
            found[rel] = loose.read_bytes()
    for plugin in plugins:
        for bsa in get_bsa_files(data_dir, plugin):
            missing = wanted - set(found)
            if not missing:
                return found
            found.update(read_bsa_files(bsa, missing))
    return found


def icon_frames(by_type: dict, export_dir: str, plugin: str, masters: list) -> dict:
    """{frame: image} of the Pip-Boy pictures a Fallout plugin's items name and its install holds."""
    wanted = _wanted_pictures(by_type) if is_fallout_export(by_type) else {}
    data_dir = source_registry.directory_for(export_root(export_dir), plugin) if wanted else None
    if not data_dir:
        return {}
    data = _read_pictures(Path(data_dir), [plugin] + list(masters), set(wanted.values()))
    frames = {frame: to_image(data[path]) for frame, path in wanted.items() if path in data}
    print(f"  Item icons: {len(frames)} of {len(wanted)} Pip-Boy pictures found")
    return frames


def write_icon_movie(frames: dict, plugin: str, plugin_out_dir: str) -> str:
    """Write the plugin's icon movie into its output; the path, or '' with no frames."""
    if not frames:
        return ''
    out = Path(plugin_out_dir) / icon_movie_path(movie_name(plugin))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(icon_movie(frames))
    return str(out)
