"""The death a TES4 ghost or wraith dissolves in: a race ability dropping its ectoplasm.

A creature project whose death.kf hides the body (asset_convert.havok.hkx_behavior
.detect_dissolve) gets three records per mesh folder: an ACTI wrapping the pile
mesh lifted out of its own skeleton, a constant Script MGEF carrying
TES4_GhostDissolve bound to that pile, and an ability SPEL the generated RACE
lists in SPLO. Vanilla does the same for IceWraithRace (AbIceWraithFX) and
WispRace (AbWisp); a race reaches every leveled spawn through its template,
which a script on the CREA's own NPC_ never does.

See: docs/commentary/tes5_import_actors.md#ghost-dissolve
"""

import math
import os
import struct

from asset_convert.game_paths import find_nocase
from asset_convert.sources import output_files

from ..base.owned_records import perk_spell, script_effect
from ..base.writer import pack_obnd, pack_record, pack_string_subrecord, pack_subrecord
from ..overrides.adoption import generated_formid

#: Skyrim.esm ACTI DefaultAshPileGhost, the pile of a creature whose skeleton carries none of its own.
DEFAULT_ASH_PILE_GHOST = 0x00101048

#: The ActiveMagicEffect the ability runs.
DISSOLVE_SCRIPT = 'TES4_GhostDissolve'

#: Run state: the output root death-pile meshes are read from, and {folder: ability SPEL FormID or 0}.
_STATE = {'out_root': None, 'abilities': {}}


def reset(out_root: str = None) -> None:
    """Forget the previous plugin's abilities; `out_root` holds the shipped pile meshes."""
    _STATE['out_root'] = out_root
    _STATE['abilities'] = {}


def _pile_mesh_file(proj, pile_name, out_root):
    """The first output folder's death-pile NIF under `out_root`, loose or archived, or None.

    See: docs/commentary/asset_convert_bsa.md#archive-only-output
    """
    if not out_root or not os.path.isdir(out_root):
        return None
    rel = ('meshes', proj.get('body_dir', ''), pile_name)
    for plugin in sorted(os.listdir(out_root)):
        folder = os.path.join(out_root, plugin)
        path = find_nocase(folder, *rel) or os.path.join(folder, '\\'.join(rel))
        if output_files.exists(path):
            return path
    return None


def _read_nif(path):
    """The pyffi NIF data of `path`, or None when it cannot be read."""
    try:
        from asset_convert.nif.pyffi_monkey_patch import apply_patches
        apply_patches()
        from pyffi.formats.nif import NifFormat
        data = NifFormat.Data()
        with output_files.open_binary(path) as f:
            data.read(f)
    except Exception:
        return None
    return data, NifFormat


def _geometry_points(data, nif_format):
    """Every triangle-geometry vertex of the NIF, placed by its block's scale and translation."""
    seen = set()
    for root in data.roots:
        for blk in (root.tree() if root is not None else ()):
            if not isinstance(blk, nif_format.NiTriBasedGeom) or id(blk) in seen:
                continue
            seen.add(id(blk))
            geom = getattr(blk, 'data', None)
            s = float(getattr(blk, 'scale', 1.0) or 1.0)
            t = blk.translation
            for v in (getattr(geom, 'vertices', None) or () if geom else ()):
                yield (v.x * s + t.x, v.y * s + t.y, v.z * s + t.z)


def pile_mesh_bounds(proj, pile_name, out_root):
    """Integer OBND bounds of an emitted death-pile NIF in `out_root`, or None.

    Read from the shipped mesh rather than assumed: the two piles differ by
    4x in size, and the activation target the engine builds from OBND has to
    cover the geometry the player is looking at.
    """
    path = _pile_mesh_file(proj, pile_name, out_root)
    read = _read_nif(path) if path else None
    points = list(_geometry_points(*read)) if read else []
    if not points:
        return None
    return ([int(math.floor(min(p[i] for p in points))) for i in range(3)],
            [int(math.ceil(max(p[i] for p in points))) for i in range(3)])


def _build_pile(writer, folder: str, proj: dict) -> int:
    """The ACTI wrapping this folder's extracted pile mesh; DefaultAshPileGhost when it has none.

    ACTI, NOT STAT: a static cannot be activated, and all six `DefaultAshPile*`
    records in Skyrim.esm are ACTI. Layout copied from DefaultAshPileGhost:
    EDID OBND FULL MODL PNAM FNAM; OBND is read from the shipped mesh.
    See: docs/commentary/asset_convert_creature.md#pile-acti-record-fields
    """
    pile = proj.get('death_pile')
    if not pile:
        return DEFAULT_ASH_PILE_GHOST
    edid = f'TES4Cr{folder.capitalize()}DeathPile'
    fid = generated_formid(writer, 'ACTI', edid, 'CREA_PILE', folder)
    subs = pack_string_subrecord('EDID', edid)
    bounds = pile_mesh_bounds(proj, pile, _STATE['out_root'])
    (x1, y1, z1), (x2, y2, z2) = bounds or ((-24, -24, -4), (24, 24, 16))
    subs += pack_obnd(x1, y1, z1, x2, y2, z2)
    subs += pack_string_subrecord('FULL', 'Ectoplasm')
    subs += pack_string_subrecord('MODL', f"{proj['body_dir']}\\{pile}")
    subs += pack_subrecord('PNAM', b'\x00\x00\x00\x00')
    subs += pack_subrecord('FNAM', struct.pack('<H', 0))
    writer.add_record('ACTI', pack_record('ACTI', fid, 0, subs))
    return fid


def _build_ability(writer, folder: str, proj: dict) -> int:
    """Pile ACTI, TES4_GhostDissolve MGEF and its ability SPEL for one folder; the SPEL FormID."""
    from script_convert.pipeline import build_vmad_object_script
    name = f'TES4Cr{folder.capitalize()}Dissolve'
    vmad = build_vmad_object_script(
        DISSOLVE_SCRIPT, object_props={'AshPile': _build_pile(writer, folder, proj)},
        value_props={'DeathAnimSeconds': ('float', float(proj.get('death_duration') or 1.2))})
    mgef = generated_formid(writer, 'MGEF', name + 'Effect', 'CREA_DISSOLVE_MGEF', folder)
    writer.add_record('MGEF', script_effect(mgef, name + 'Effect', vmad))
    spel = generated_formid(writer, 'SPEL', name, 'CREA_DISSOLVE_SPEL', folder)
    writer.add_record('SPEL', perk_spell(spel, name, mgef, ability=True))
    return spel


def dissolve_abilities(writer, folder: str, proj: dict) -> list:
    """[ability SPEL] for a race whose death clip dissolves the body, written once per folder; else [].

    The trigger is the authored death.kf (`dissolves_on_death`), never a name.
    """
    if not proj.get('dissolves_on_death'):
        return []
    made = _STATE['abilities']
    if folder not in made:
        made[folder] = _build_ability(writer, folder, proj)
    return [made[folder]]
