"""Vanilla Skyrim asset lookup, read straight from the game's archives.

THIS MODULE IS FOR THE RUNTIME PIPELINE ONLY -- i.e. code that must ship a
vanilla Skyrim file into the converted output (body/hands/feet meshes for skin
splicing, the book reading templates, ...).  Such code must never resolve
through references/, because references/ is a comparison tree that is not
guaranteed to be present.  Those callers read the game's own SSE BSA
archives (auto-detected via registry); no copy is kept in export/.

DO NOT USE THIS MODULE TO ANSWER "what does vanilla do here?" WHILE DEBUGGING.
That is the exact opposite rule: CLAUDE.md forbids reading the live SSE install
for anything but Papyrus logs and Skyrim.esm, and forbids digging through
SSE-format assets/BSAs at all.  For investigation, read `references/Skyrim
Meshes` and the `references/Skyrim.esm` dump instead -- they exist precisely so
no one has to touch the install.  A cache miss here is NOT permission to go
hunting through the archives for the right path; go to references/.

BSA-sourced files are SSE-format; read them with asset_convert.nif.sse_nif
(pyffi Patch 8 + BSTriShape->NiTriShape conversion).
"""

import functools
import os
import shutil
from pathlib import Path

from asset_convert.sources import asset_refs
from asset_convert.sources.output_files import read_member
from asset_convert.sources.source_view import archive_members
from source_paths import data_folder, find_game_path, load_config

#: Folder under the export root where older builds cached extracted vanilla files.
LEGACY_CACHE = 'skyrim_assets'

_skyrim_data_override = None
_skyrim_data_cached = False
_skyrim_data = None


def set_skyrim_data(path):
    """Explicitly set the SSE Data folder (overrides registry detection).

    PIPELINE USE ONLY -- see the module docstring. Pointing this at the live
    install to go looking at vanilla assets is the forbidden use.
    """
    global _skyrim_data_override, _skyrim_data_cached
    _skyrim_data_override = str(path) if path else None
    _skyrim_data_cached = False


def find_skyrim_data():
    """SSE Data folder: explicit override, else the configured or registered one (`find_game_path`).

    PIPELINE USE ONLY: this is the LIVE, modded install. Never use it to look at
    vanilla assets or check a deployment; investigate with `references/` instead.
    """
    global _skyrim_data_cached, _skyrim_data
    if _skyrim_data_cached:
        return _skyrim_data
    _skyrim_data_cached = True
    _skyrim_data = None
    override = data_folder(_skyrim_data_override)
    if override and os.path.isdir(override):
        _skyrim_data = override
    else:
        _skyrim_data = find_game_path("skyrimse", load_config()) or None
    return _skyrim_data


def _bsa_globs_for(rel):
    """BSA name patterns that may hold this file, in search order.

    PIPELINE USE ONLY. Widening these patterns to hunt for a file you want to
    LOOK AT is the forbidden use -- SSE-format assets/BSAs are off-limits for
    investigation (CLAUDE.md). If a lookup misses, the answer is in
    `references/`, not in another archive.

    Behaviour graphs and animations live under `meshes\\` but ship in
    `Skyrim - Animations.bsa`, NOT the mesh archives — so a .hkx lookup has to
    try both or it silently returns None (which is what hid the animated-
    activator behaviour graphs).
    """
    norm = rel.replace('/', '\\').lstrip('\\').lower()
    top = norm.split('\\', 1)[0]
    if norm.endswith('.hkx'):
        return ['Skyrim - Animations.bsa', 'Skyrim - Meshes*.bsa']
    return {
        'meshes': ['Skyrim - Meshes*.bsa'],
        'textures': ['Skyrim - Textures*.bsa'],
    }.get(top, ['Skyrim - *.bsa'])


def get_asset_bytes(rel):
    """Return the bytes of a vanilla Skyrim file, or None.

    PIPELINE USE ONLY -- call this when the converter must SHIP a vanilla file
    into output/.  It is not a research tool: answering "how does vanilla author
    X?" by pulling assets out of the SSE BSAs is forbidden (CLAUDE.md), and if
    what comes back will not survive a parse, that is the rule telling you to go
    to references/, not a problem to work around.

    **A parse failure here is the guardrail. Do not engineer past it.**
    Recorded failure (2026-08-05): a session pulled the vanilla draugr/human
    `skeleton.nif` from the BSAs to survey weapon attachment nodes, hit pyffi's
    block-size error on their bhkRigidBody/bhkCapsuleShape layouts, and
    hand-rolled a bespoke NIF header parser to read them anyway. Three rules
    broken at once: SSE assets were off-limits for investigation to begin with,
    `references/nifskope` + `references/nif [version].xml` are the sanctioned
    answer for NIF structure questions, and `tools/` was never checked first.

    rel: data-relative path, e.g. r'meshes\\actors\\character\\character
    assets\\malebody_0.nif', looked up in the game's BSAs (SSE format).
    """
    member = _member(rel)
    return None if member is None else read_member(member)


def has_asset(rel) -> bool:
    """Whether the game's own archives hold the data-relative path `rel`."""
    return _member(rel) is not None


def _member(rel):
    """The archive member of a data-relative path in the game's own archives, or None."""
    data_dir = find_skyrim_data()
    if not data_dir:
        return None
    key = asset_refs.normalize(rel)
    for pattern in _bsa_globs_for(key):
        for bsa in sorted(Path(data_dir).glob(pattern)):
            member = _members(str(bsa)).get(key)
            if member is not None:
                return member
    return None


@functools.lru_cache(maxsize=None)
def _members(bsa: str) -> dict:
    """{key: Member} of one game archive, listed once per process."""
    return archive_members(bsa)


def drop_legacy_cache(export_dir) -> None:
    """Delete the vanilla files older builds extracted into `export/skyrim_assets`."""
    shutil.rmtree(Path(export_dir, LEGACY_CACHE), ignore_errors=True)


def get_body_nif_bytes(basename):
    """Vanilla character-asset NIF (malebody_0.nif etc.) as bytes, or None.

    PIPELINE USE ONLY -- this exists so skin splicing can ship a vanilla body
    mesh into output/. Do NOT call it to inspect how a vanilla mesh is built;
    read `references/Skyrim Meshes` instead (see get_asset_bytes).
    """
    return get_asset_bytes(
        'meshes\\actors\\character\\character assets\\' + basename)
