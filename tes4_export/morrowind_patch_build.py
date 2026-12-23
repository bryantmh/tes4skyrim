"""
The Morroblivion patch's Export step: the gap records and the raw assets they name.

Kept apart from `morrowind_patch` (the patch's names, ids and paths) because the
export flow needs the magic, pair-splitting and mesh-cutting modules, which no
plugin or pool worker that only reads the patch's names should import.
See: docs/commentary/tes4_export_morrowind.md#morroblivion-gap-patch
See: docs/commentary/performance.md#worker-import-trees
"""

import os
import shutil
import time
from pathlib import Path

from asset_convert.sources.bsa_extract_morrowind import is_morrowind_bsa, read_index
from asset_convert.sources import asset_refs, loose_assets, source_files
from asset_convert.sources.source_view import GENERATED, add_aliases, archive_members
from asset_convert.sources.source_registry import asset_root
from asset_convert.nif.morroblivion_textures import MAP_NAME, PATCH_NAME
from output_layout import record_dir

from .morroblivion import (MORROBLIVION_CREATURES, MorroblivionModels,
                           archive_path)
from .morroblivion_magic import restored_magic, start_scripts
from .morroblivion_pair_scripts import pair_scripts, swap_lines
from .morroblivion_pairs import (find_pairs, holder_overrides, left_half,
                                 restored_placements, right_half, split_pairs)
from .export_morrowind import morroblivion_exports
from .morroblivion_texture_map import prove_map
from .morrowind_armor import body_models_from
from .morrowind_ids import BASE_TYPES, START_SCRIPTS_SIG, IdIndex
from .morrowind_patch import (PAIR_SCRIPTS_DIR, PATCH_ARCHIVES, PATCH_SOURCES, blacklisted_bases,
                              missing_message, patch_dir, patch_formid, patch_masters, source_dir,
                              source_paths, supplied_index, unmangle_editor_id)
from .record_types.morrowind import as_dds, tes4_signature
from .record_types.morrowind_magic import effect_ranges, game_settings
from .tes3_reader import get_string, get_subrecord, read_file


#: Filled from vanilla even where Morroblivion supplies the id. Its signs are Oblivion's, its probes clutter.
ALWAYS_FILLED = frozenset({'GLOB', 'BSGN', 'PROB'})


#: Base object types a placement can name, and the always-filled ones; cells and terrain are never filled.
GAP_TYPES = (frozenset(BASE_TYPES) - {'CELL', 'LAND', 'WRLD'}) | ALWAYS_FILLED


#: What a voiced bark needs -- its topic stream and who may speak it -- plus the creature sound generators.
BARK_TYPES = frozenset({'DIAL', 'INFO', 'NPC_', 'CREA', 'SNDG'})


#: TES3 allocates this many magic effect indices.
_MAGIC_EFFECT_COUNT = 143


def collect_gap_records(sources, index: IdIndex, refused=()) -> dict:
    """{(type, record_id): TES3 record} for every object `index` cannot supply.

    Earlier sources win, and the key carries the type because Morrowind's ids
    are unique only within one. A creature the Morroblivion table pairs is
    skipped; an id in `refused` is filled although Morroblivion supplies it,
    as is every `ALWAYS_FILLED` type.
    See: docs/commentary/tes4_export_morrowind.md#per-type-id-namespaces
    See: docs/commentary/tes4_export_morrowind.md#globals-are-always-filled
    See: docs/audits/morroblivion_mesh_axis_rotation.md#base-objects-not-meshes
    """
    found = {}
    for path in sources:
        if not os.path.isfile(path):
            continue
        for rec in read_file(path)[1]:
            name = (rec.record_id or '').lower()
            key = (rec.type, name)
            if rec.deleted or not name or key in found or _paired_creature(rec):
                continue
            if rec.type not in GAP_TYPES:
                continue
            if (rec.type in ALWAYS_FILLED
                    or index.lookup(rec.record_id) is None
                    or unmangle_editor_id(name) in refused):
                found[key] = rec
    return found


def _paired_creature(rec) -> bool:
    """Whether this CREA wears a vanilla mesh the Morroblivion table pairs."""
    sub = get_subrecord(rec, 'MODL') if rec.type == 'CREA' else None
    return sub is not None and archive_path(get_string(sub)) in MORROBLIVION_CREATURES


def _info_identity(rec) -> str:
    """An INFO's own INAM, which is what makes it unique; '' for other types."""
    sub = get_subrecord(rec, 'INAM') if rec.type == 'INFO' else None
    return get_string(sub) if sub is not None else ''


def collect_magic_effects(sources) -> tuple:
    """({effect index: TES3 MGEF}, {effect index: range bits}, {GMST: value}) over the vanilla masters.

    A TES3 MGEF has no record id, so `collect_gap_records` never sees one; the
    patch carries them so every Morroblivion-mode spell reads authored school,
    cost and flags instead of a stub. A later master's copy wins, and the
    ranges are every one vanilla casts the effect at, as a TES3 export adds.
    The GMSTs name the items the bound effects conjure.
    See: docs/commentary/tes4_export_morrowind.md#effects-come-from-the-patch
    """
    found, casters, settings = {}, [], []
    for path in sources:
        if not os.path.isfile(path):
            continue
        for rec in read_file(path)[1]:
            if rec.deleted:
                continue
            casters += [rec] if rec.type in ('SPEL', 'ENCH', 'ALCH') else []
            settings += [rec] if rec.type == 'GMST' else []
            index = get_subrecord(rec, 'INDX') if rec.type == 'MGEF' else None
            if index is not None and len(index.data) >= 4:
                found[int.from_bytes(index.data[:4], 'little', signed=True)] = rec
    return found, effect_ranges(casters), game_settings(settings)


def collect_bark_records(sources) -> list:
    """Every vanilla record the voiced-bark export needs, in file order.

    The DIAL/INFO stream the exporter walks, the actors its audiences resolve
    against, and the SNDG generators a gap creature's sound slots come from.
    See: docs/commentary/tes4_export_morrowind.md#the-patch-owns-vanilla-barks
    """
    out, seen = [], set()
    for path in sources:
        if not os.path.isfile(path):
            continue
        for rec in read_file(path)[1]:
            if rec.type not in BARK_TYPES or rec.deleted:
                continue
            key = (rec.type, (rec.record_id or '').lower(),
                   _info_identity(rec))
            if key in seen:
                continue
            seen.add(key)
            out.append(rec)
    return out


def gap_assets(records) -> set:
    """Every archive path the gap records name, lowercased and backslashed.

    Meshes from MODL and a land texture from LTEX's DATA. Inventory icons are
    deliberately absent: Skyrim renders the 3D model in the inventory and has
    no ICON field, so an extracted icon would ship as a dead asset.
    """
    wanted = set()
    for rec in records:
        _add_asset(wanted, rec, 'MODL', 'meshes')
        if rec.type == 'CREA':
            _add_animation_pair(wanted, rec)
        if rec.type == 'LTEX':
            _add_asset(wanted, rec, 'DATA', 'textures', dds=True)
    return wanted


def _add_animation_pair(wanted: set, rec) -> None:
    """Add the `x<model>.nif`/`.kf` pair a creature's animations may live in."""
    sub = get_subrecord(rec, 'MODL')
    if sub is None:
        return
    path = get_string(sub).replace('/', chr(92)).strip().lower().lstrip(chr(92))
    folder, name = os.path.split(path)
    stem = os.path.splitext(name)[0]
    for ext in ('.nif', '.kf'):
        wanted.add('meshes' + chr(92) + chr(92).join(
            p for p in (folder, 'x' + stem + ext) if p))


def _add_asset(wanted: set, rec, sig: str, subtree: str,
               dds: bool = False) -> None:
    """Add the archive path one subrecord names, if it names one."""
    sub = get_subrecord(rec, sig)
    if sub is None:
        return
    path = get_string(sub).replace('/', chr(92)).strip().lower()
    if not path:
        return
    if dds:
        path = as_dds(path)
    wanted.add('%s%s%s' % (subtree, chr(92), path.lstrip(chr(92))))


def run_patch_export(export_dir: str, progress=print) -> bool:
    """The patch's Export step, against the registered folder and converted Morroblivion.

    See: docs/commentary/tes4_export_morrowind.md#the-patch-builds-its-own-plugin
    """
    result = export_patch(source_dir(export_dir), export_dir,
                          morroblivion_exports(export_dir), progress)
    if not result['ok']:
        progress(f"[{PATCH_NAME}] ERROR: {result['error']}")
        return False
    progress(f"[{PATCH_NAME}] Export complete in {result['seconds']:.1f}s -- "
             f"{result['records']} records, {result['assets']} assets")
    return True


def export_patch(data_dir: str, export_dir: str, morroblivion_exports,
                 progress=print) -> dict:
    """Export the patch's records and raw assets from a Morrowind Data folder; report what it wrote.

    `morroblivion_exports` are the converted Morroblivion plugins whose records
    define the gap: anything they already supply is not filled.
    """
    start = time.time()
    esms, missing = source_paths(data_dir, PATCH_SOURCES)
    if missing:
        return {'ok': False, 'error': missing_message(data_dir, missing)}
    if not morroblivion_exports:
        return {'ok': False, 'error': _no_morroblivion_message()}

    progress(f'Indexing {len(morroblivion_exports)} converted Morroblivion '
             f'plugin(s)...')
    index = supplied_index(export_dir, morroblivion_exports)
    progress(f'  {len(index)} objects already supplied')
    refused = blacklisted_bases(export_dir, morroblivion_exports)
    if refused:
        progress(f'  {len(refused)} supplied on a mesh we refuse, filled here')

    progress(f'Scanning {len(esms)} vanilla master(s) for gaps...')
    gaps = collect_gap_records(esms, index, refused)
    progress(f'  {len(gaps)} base records Morroblivion does not supply')
    if not gaps:
        return {'ok': True, 'records': 0, 'assets': 0,
                'seconds': time.time() - start}

    assets = _extract_assets(gaps.values(), esms, data_dir, export_dir, progress)
    prove_map(export_dir, morroblivion_exports, esms[0], index, progress)
    (Path(patch_dir(export_dir)) / MAP_NAME).unlink(missing_ok=True)
    assets += _copy_gap_sounds(gaps.values(), data_dir, export_dir, progress)
    pairs = _split_pairs(esms, index, export_dir, morroblivion_exports, gaps,
                         progress)
    progress('Collecting vanilla voiced barks...')
    barks = collect_bark_records(esms)
    _out_dir, scripts = _write_records(gaps, export_dir, progress, barks,
                                       morroblivion_exports, esms, pairs)
    _save_pair_scripts(scripts, export_dir, progress)
    assets += _stage_bark_voices(data_dir, export_dir, progress)
    return {'ok': True, 'records': len(gaps), 'assets': assets,
            'seconds': time.time() - start}


def _split_pairs(esms, index, export_dir: str, morroblivion, gaps,
                 progress) -> list:
    """The left/right pairs Morroblivion merged, each whose worn models split written as two halves.

    See: docs/commentary/tes4_export_morrowind.md#split-pairs
    """
    found = find_pairs(esms, index, export_dir, morroblivion, gaps)
    pairs = split_pairs(found, asset_root(export_dir, PATCH_NAME) / GENERATED / 'meshes',
                        progress)
    source_files.forget()
    progress(f'  Split {len(pairs)} of {len(found)} merged left/right pairs')
    return pairs


def _save_pair_scripts(scripts: dict, export_dir: str, progress) -> None:
    """Keep the split pairs' child scripts in the export, replacing the last build's.

    See: docs/commentary/tes4_export_morrowind.md#split-pair-scripts
    """
    folder = Path(patch_dir(export_dir)) / PAIR_SCRIPTS_DIR
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for name, text in sorted(scripts.items()):
        (folder / f'{name}.psc').write_text(text + chr(10), encoding='utf-8')
    progress(f'  {len(scripts)} split-pair child script(s)')


def _stage_bark_voices(data_dir: str, export_dir: str, progress) -> int:
    """Point at the recordings the patch's barks name, from the voice layout; how many.

    A bark record without its audio is a silent line with a moving mouth, so
    this runs off the INFO dump `_write_records` just produced.
    See: docs/commentary/tes4_export_morrowind.md#the-patch-owns-vanilla-barks
    """
    from asset_convert.audio.morrowind_voice import bark_aliases
    from asset_convert.sources.bsa_extract_morrowind_sounds import (
        collect_bark_voices)
    rows = bark_aliases(collect_bark_voices(export_dir, PATCH_NAME), Path(data_dir) / 'Sound', PATCH_NAME)
    _point(export_dir, {path: (str(src), '') for path, src in rows.items()})
    progress(f'  Pointed at {len(rows)} bark recording(s)')
    return len(rows)


def _copy_gap_sounds(records, data_dir: str, export_dir: str,
                     progress) -> int:
    """Point at the loose sounds the gap SOUNs name; how many.

    Sounds are the one asset class the BSA does not hold, so `_extract_assets`
    cannot reach them. The gap records already ARE "what Morroblivion lacks",
    so their filenames need no further subtraction.
    See: docs/commentary/tes4_export_morrowind.md#which-sounds-a-plugin-ships
    """
    index = loose_assets.loose_index(data_dir)
    owned = set()
    for rec in records:
        sub = get_subrecord(rec, 'FNAM') if rec.type == 'SOUN' else None
        if sub is not None and get_string(sub).strip():
            owned.add('sound\\' + asset_refs.normalize(get_string(sub)))
    found = sorted(owned & set(index))
    _point(export_dir, {asset_refs.spell(os.path.relpath(index[k], data_dir)): (str(index[k]), '') for k in found})
    progress(f'  Pointed at {len(found)} of {len(owned)} gap sound file(s)')
    return len(found)


def _patch_ownership(export_dir: str) -> MorroblivionModels:
    """Ownership for the patch: the meshes it extracted, and no replacements."""
    return MorroblivionModels(export_dir, [], '',
                              asset_root(export_dir, PATCH_NAME) / 'meshes')


def _patch_context(gaps: dict, export_dir: str, vanilla, morroblivion,
                   esms=()) -> tuple:
    """`(ctx, ids)`: a context that resolves through Morroblivion, and each gap's id.

    Gap ids are reserved before anything is derived, since they share the span
    a bark is minted in; `vanilla` supplies the SNDG generators a gap creature's
    sound slots come from, `esms` the BODY meshes a gap wearable is dressed in.
    See: docs/commentary/tes4_export_morrowind.md#the-patch-masters-morroblivion

    Imported inside the function to break the cycle with `export_morrowind`,
    which needs PATCH_NAME from this module at its own import time.
    """
    from .export_morrowind import load_context, register_magic_effects
    from .record_types.morrowind_actors import register_sound_gens
    from .record_types.morrowind_magic import effect_editor_id

    ctx = load_context(export_dir, [(name, str(record_dir(export_dir, name)))
                                    for name in morroblivion],
                       patch_masters(export_dir, morroblivion))
    ids = {key: patch_formid(key, ctx.own_index) for key in gaps}
    ctx.taken.update(ids.values())
    ctx.morroblivion = _patch_ownership(export_dir)
    ctx.body_models = body_models_from(esms)
    register_magic_effects(list(gaps.values()), ctx)
    for index in range(_MAGIC_EFFECT_COUNT):
        edid = effect_editor_id(index)
        ctx.gap_ids[('MGEF', edid.lower())] = patch_formid(
            ('MGEF', edid), ctx.own_index)
    for key, rec in gaps.items():
        signature = tes4_signature(rec)
        ctx.register_own(rec.record_id, signature)
        ctx.gap_ids[(signature, key[1])] = ids[key]
    register_sound_gens(vanilla, ctx)
    return ctx, ids


def _write_records(gaps: dict, export_dir: str, progress,
                   barks=(), morroblivion=(), esms=(), pairs=()) -> str:
    """Export every gap record under its shared derived FormID.

    The Morroblivion plugins are declared as MASTERS, so a gap record or a bark
    can name the factions, classes and actors only Morroblivion holds. Split
    pairs are written too. Returns (export folder, {child script: .psc}).
    See: docs/commentary/tes4_export_morrowind.md#the-patch-masters-morroblivion

    Imported inside the function to break the cycle with `export_morrowind`,
    which needs PATCH_NAME from this module at its own import time.
    """
    from .export_morrowind import export_record, write_export, write_header
    from .record_types.morrowind import filled_soulgem_id, filled_soulgems

    ctx, ids = _patch_context(gaps, export_dir, barks, morroblivion, esms)
    records = list(gaps.values())
    halves = {(p.left.type, p.left.record_id.lower()): p for p in pairs}
    out = {}
    for key, rec in sorted(gaps.items()):
        lines = export_record(rec, ctx)
        if lines and key in halves:
            lines = left_half(lines, halves[key])
        if lines:
            out.setdefault(tes4_signature(rec), []).append((ids[key], lines))
    out['MGEF'] = _magic_effects(*collect_magic_effects(esms), records, ctx)
    for gem_id, soul, lines in filled_soulgems(records):
        edid = filled_soulgem_id(gem_id, soul)
        out.setdefault('SLGM', []).append(
            (patch_formid(('SLGM', edid), ctx.own_index), lines))
    scripts = _add_pair_halves(
        out, pairs, esms, ctx,
        {p.left.record_id.lower(): ids[key] for key, p in halves.items()})
    for sig, fid, lines in restored_magic(esms, ctx, export_record):
        out.setdefault(sig, []).append((fid, lines))
    out[START_SCRIPTS_SIG] = [(name, [f'EditorID={name}']) for name in start_scripts(esms)]
    ctx.taken.update(fid for rows in out.values() for fid, _lines in rows)
    _add_barks(out, ctx, barks, progress)
    out_dir = patch_dir(export_dir)
    counts = write_export(out, out_dir)
    write_header(out_dir, patch_masters(export_dir, morroblivion), sum(counts.values()),
                 'Objects Morroblivion does not convert', flags=1, source='')
    progress(f'  Wrote {sum(counts.values())} records to {out_dir}')
    return out_dir, scripts


def _magic_effects(authored: dict, ranges: dict, settings: dict, records: list,
                   ctx) -> list:
    """`(form_id, lines)` for all 143 effects: vanilla's authored ones, then stubs for the rest.

    Imported inside the function to break the cycle with `export_morrowind`,
    which needs PATCH_NAME from this module at its own import time.
    """
    from .export_morrowind import export_record, magic_effect_records
    from .record_types.morrowind_magic import effect_editor_id

    for index, bits in ranges.items():
        ctx.effect_ranges[index] = ctx.effect_ranges.get(index, 0) | bits
    ctx.game_settings.update(settings)
    out = []
    for index, rec in sorted(authored.items()):
        lines = export_record(rec, ctx)
        if lines:
            out.append((ctx.gap_ids[('MGEF', effect_editor_id(index).lower())],
                        lines))
    return out + magic_effect_records(records + list(authored.values()), ctx)


def _add_pair_halves(out: dict, pairs, esms, ctx, left_fids: dict) -> dict:
    """Add every split pair's records; return the child scripts they bind.

    The right half, the holders re-listed with the left and the records
    swapped to a child script override Morroblivion's; the left's restored
    placements are keyed on their authoring file and reference number.
    See: docs/commentary/tes4_export_morrowind.md#split-pairs

    Imported inside the function to break the cycle with `export_morrowind`,
    which needs PATCH_NAME from this module at its own import time.
    """
    from .export_morrowind import export_record, ref_lines

    for pair in pairs:
        out.setdefault(tes4_signature(pair.right), []).append(
            right_half(pair, export_record(pair.right, ctx), ctx))
    overrides = {(sig, fid): lines for sig, fid, lines
                 in holder_overrides(esms, pairs, ctx, left_fids)}
    scripts, swaps = pair_scripts(ctx, pairs, left_fids, PATCH_NAME)
    for key, (rec, swap) in swaps.items():
        overrides[key] = swap_lines(overrides.get(key), rec, swap)
    for (sig, fid), lines in sorted(overrides.items()):
        out.setdefault(sig, []).append((fid, lines))
    for key, ref, parent in restored_placements(esms, pairs, ctx):
        lines = ref_lines(ref, parent, ctx)
        if lines:
            out.setdefault('REFR', []).append(
                (patch_formid(('REFR', '%s:%d' % key), ctx.own_index), lines))
    return scripts


def _add_barks(out: dict, ctx, barks, progress) -> None:
    """Merge the vanilla voiced barks into the patch's own records.

    The audience resolves against the bark records' OWN actors -- vanilla's,
    which the patch carries -- so the gate names the same speakers Morrowind
    filtered on.
    See: docs/commentary/tes4_export_morrowind.md#the-patch-owns-vanilla-barks
    """
    from .record_types.morrowind_dialog import dialogue_records
    if not barks:
        return
    produced = dialogue_records(barks, ctx, say=False)
    for sig in ('DIAL', 'INFO', 'GLOB'):
        rows = produced.get(sig) or []
        if rows:
            out.setdefault(sig, []).extend(rows)
    progress(f"  Voiced barks: {len(produced.get('INFO') or [])} lines "
             f"under {len(produced.get('DIAL') or [])} topic(s); "
             f"{ctx.unresolved['bark audience']} name a class, faction or "
             f"actor only Morroblivion holds, "
             f"{ctx.unresolved['bark rule']} state a rule Skyrim cannot ask")


def orphan_meshes(sources, data_dir: str) -> set:
    """Archive meshes no vanilla record names, as `meshes\\...` keys.

    Morroblivion can replace only what a record names, so these are the
    patch's to convert. `base_anim*` and a creature's `x<model>` animation
    pair are not objects and stay out.
    See: docs/commentary/tes4_export_morrowind.md#morroblivion-meshes
    """
    named = set()
    for path in sources:
        if not os.path.isfile(path):
            continue
        for rec in read_file(path)[1]:
            _add_asset(named, rec, 'MODL', 'meshes')
    stored = set()
    for name in PATCH_ARCHIVES:
        path = os.path.join(data_dir, name)
        if os.path.isfile(path) and is_morrowind_bsa(path):
            stored.update(k for k in read_index(path)
                          if k.startswith('meshes' + chr(92)) and k.endswith('.nif'))
    orphans = set()
    for key in stored:
        base = os.path.basename(key)
        paired = key[:-len(base)] + base[1:]
        if key in named or base.startswith('base_anim') \
                or (base.startswith('x') and paired in stored):
            continue
        orphans.add(key)
    return orphans


def _extract_assets(records, sources, data_dir: str, export_dir: str,
                    progress) -> int:
    """Point at the patch's assets inside the vanilla archives; how many.

    The meshes the gap records name, the ownerless vanilla meshes, and EVERY
    texture: third-party content names vanilla textures from meshes and records
    that are not gap records. Each archive's name table is listed, never its
    payloads; the first archive holding a path wins.
    See: docs/commentary/tes4_export_morrowind.md#morroblivion-gap-patch
    """
    wanted = gap_assets(records) | orphan_meshes(sources, data_dir)
    progress(f'  {len(wanted)} meshes wanted; pointing at those and all textures')
    rows = {}
    for name in PATCH_ARCHIVES:
        path = os.path.join(data_dir, name)
        if os.path.isfile(path) and is_morrowind_bsa(path):
            names = {}
            for key in archive_members(path, names):
                if key in wanted or key.startswith('textures' + chr(92)):
                    rows.setdefault(key, (names.get(key, key), (path, key)))
    _point(export_dir, dict(rows.values()))
    progress(f'  Pointed at {len(rows)} archived files')
    return len(rows)


def _point(export_dir: str, rows: dict) -> None:
    """Add `rows` ({asset path: (file, archive entry or '')}) to the patch's pointers."""
    add_aliases(record_dir(export_dir, PATCH_NAME), rows)
    source_files.forget()


def _no_morroblivion_message() -> str:
    """The refusal when nothing defines what the gap actually is."""
    return ('No converted Morroblivion plugin was found.\n\n'
            'The patch holds what Morroblivion does NOT supply, so '
            'Morroblivion has to be converted first:\n\n'
            '  python convert.py -f Morrowind_ob.esm')
