"""Asset conversion pipeline: BSA extraction → mesh/texture conversion → output.

Three separate callable steps:

  prepare_sources(source_file, data_path, extract_dir)
      Settle which loose and archived source files the plugin owns.

  convert_meshes(source_file, extract_dir, output_dir)
      Convert NIFs and copy textures into output/<source_name>/.

  convert_speedtrees(source_file, extract_dir, output_dir)
      Convert SpeedTree `.spt` files into NIFs under
      `output/<source_name>/meshes/tes4/speedtrees`.

  convert_sounds(source_file, extract_dir, output_dir)
      Convert sound files from extracted BSA into XWM and move into output_dir/<source_name>/sound/tes4/.
      Assumes prepare_sources has already been run."""
import os
import shutil
import tempfile
from pathlib import Path

from core.collision_options import TWO_SIDED_ENV_VAR
from core.plugin_masters import export_root, masters_from_export_header
from asset_convert.game_paths import (active_borrowed, ascii_dest, namespace_for,
                                       owns_namespace, remove_non_ascii,
                                       set_namespace)
from asset_convert.sources import base_plugins, source_files, source_registry, stage_stamp
from asset_convert.nif import grass_profile
from asset_convert.nif import morroblivion_textures
from asset_convert.character import hair_layers, hair_pipeline, head_parts
from asset_convert.texture import landscape_normals
from asset_convert.collision import mesh_scan_fragments
from asset_convert.nif import magic_art, nif_batch
from asset_convert.nif.shaders import master_texture_roots
from asset_convert.speedtree import spt_converter
from asset_convert.texture import texture_prune
from asset_convert.character.morrowind_armor import assemble_armor
from asset_convert.character import wearable_plan
from asset_convert.character.hair_plan import plugin_source_heads
from asset_convert.character.held_light_morrowind import HELD_LIGHT_PRN, held_light_models
from asset_convert.collision import clutter_plan
from asset_convert.collision import resting_items_plan
from asset_convert.nif import door_plan
from asset_convert.nif import fixture_plan
from asset_convert.nif import furniture_travel
from asset_convert.nif.moved_twin_meshes import twin_mesh_roots, write_master_twins
from asset_convert.hybrid_build import build_borrowed
from asset_convert.sources.hybrid_assets import MOD_NAME, is_hybrid
from asset_convert.texture.texture_repair import copy_repaired


from output_layout import (asset_root as _asset_root,
                           record_dir as record_dir,
                           plugin_out_root as _plugin_out_root)


# ---------------------------------------------------------------------------
# Output roots, extraction and the parallax notice
# ---------------------------------------------------------------------------

def _out_root(output_dir, source_name, extract_dir=None):
    """Folder in output/ receiving this plugin's converted artefacts."""
    return _plugin_out_root(output_dir, source_name,
                            str(extract_dir) if extract_dir else None)


_PARALLAX_NOTICE = """\
PARALLAX — READ THIS BEFORE PLAYING
===================================

This conversion was built with --parallax, so Oblivion's own parallax surfaces
(dungeon walls, rock, architecture) ship as Skyrim height maps.

YOU NEED ONE OF THESE INSTALLED:

  * Community Shaders  (verified in game with this conversion), or
  * ENB

WITHOUT ONE, THOSE SURFACES RENDER WRONG. Not flat -- wrong: the texture
visibly swims across the geometry as the camera moves. Tested on vanilla SSE,
and the "SSE Parallax Shader Fix" did NOT repair it. If you do not run
Community Shaders or an ENB, rebuild without --parallax; you lose the effect
and everything renders correctly.

WHAT WAS CONVERTED

Oblivion marks a surface for parallax per shape and keeps the height field in
the diffuse texture's alpha channel. Every shape carrying that mark whose
texture actually holds height data was rebuilt as a Skyrim heightmap shape,
with the height written out beside the diffuse as <name>_p.dds (BC4).

Shapes marked for parallax whose texture holds NO height data were left alone.
That is not a gap in the conversion: over half of Oblivion's flagged textures
ship no alpha channel at all, so Oblivion itself renders no parallax on them
either. Building a height map there would have invented data and produced the
swimming surface described above.
"""


def _write_parallax_notice(plugin_dir):
    """Ship the Community-Shaders requirement WITH the mod, not just in a repo
    README nobody downloading the output ever sees."""
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / 'PARALLAX-READ-ME.txt').write_text(
        _PARALLAX_NOTICE, encoding='utf-8')
    print('  Wrote PARALLAX-READ-ME.txt (Community Shaders / ENB required)')


# ---------------------------------------------------------------------------
# Asset namespace
# ---------------------------------------------------------------------------

def activate_namespace(rec_dir) -> str:
    """Install this plugin's asset namespace before any path is rewritten.

    The Morroblivion texture map is armed here too: it rewrites the same paths,
    and like the namespace it must reach every spawned worker.
    See: docs/commentary/asset_convert_texture.md#per-game-asset-namespace
    See: docs/commentary/asset_convert_texture.md#morroblivion-texture-substitution
    """
    ns = namespace_for(rec_dir)
    set_namespace(ns)
    morroblivion_textures.activate(rec_dir)
    return ns


# ---------------------------------------------------------------------------
# Mesh and texture conversion
# ---------------------------------------------------------------------------

def _persist_mesh_manifests(mesh_stats, manifest_dir, partial: bool) -> None:
    """Persist the texture sets mesh conversion harvested, for later phases.

    The prune and the texture pass both run after this, possibly in a separate
    invocation. `partial` (a --mesh-subdirs run) MERGES rather than replaces:
    that run saw only part of the tree, and overwriting would tell the prune
    nothing outside those folders uses a texture, so it would delete the rest.

    See: docs/commentary/asset_convert_shader.md#detail-overlay-diffuses
    """
    for key, name in (('textures_used', texture_prune.MANIFEST_NAME),
                      ('overlay_diffuses',
                       texture_prune.OVERLAY_MANIFEST_NAME)):
        refs = set(mesh_stats.pop(key, set()))
        if partial:
            refs |= texture_prune.read_manifest(manifest_dir, name)
        texture_prune.write_manifest(manifest_dir, refs, name)


def _exported_members(export_root, plugin) -> list:
    """The exported plugins of `plugin`'s mod, which share one mesh tree.

    See: docs/commentary/asset_convert_nif.md#one-plan-per-mod
    """
    members = [m for m in source_registry.group_members(export_root, plugin)
               if (record_dir(export_root, m) / '_HEADER.txt').is_file()]
    return members or [plugin]


def _mesh_plan(rec_dirs: list) -> dict:
    """The per-mesh conversion plan the records in `rec_dirs` call for, together."""
    plan = {}
    for d in rec_dirs:
        wearable_plan.merge_sibling(plan, wearable_plan.build_plan(d))
    print(f"  Wearable variant plan: {len(plan)} meshes referenced by ARMO/CLOT")
    prns = plan.setdefault(wearable_plan.WEAPON_PRN_KEY, {})
    for model in set().union(*map(held_light_models, rec_dirs)):
        prns.setdefault(model, HELD_LIGHT_PRN)
    heads = [plugin_source_heads(d) for d in rec_dirs]
    plan[wearable_plan.SOURCE_HEAD_KEY] = {f: next(filter(None, (h[f] for h in heads)), None) for f in (False, True)}
    masses = {}
    for d in rec_dirs:
        for path, kg in clutter_plan.build_clutter_masses(d).items():
            masses[path] = max(masses.get(path, kg), kg)
    plan[clutter_plan.CLUTTER_KEY] = masses
    print(f"  Dynamic clutter plan: {len(masses)} item models")
    plan[door_plan.DOOR_KEY] = set().union(*map(door_plan.build_door_models, rec_dirs))
    plan[door_plan.REACH_KEY] = any(map(door_plan.places_morrowind_doors, rec_dirs))
    print(f"  Door animation plan: {len(plan[door_plan.DOOR_KEY])} door models"
          f"{', Morrowind-placed' if plan[door_plan.REACH_KEY] else ''}")
    plan[fixture_plan.FIXTURE_KEY] = set().union(
        *map(fixture_plan.build_fixture_models, rec_dirs))
    fixture_plan.add_plain_forms(plan)
    plan[fixture_plan.ANIMATED_KEY] = set().union(
        *map(fixture_plan.build_animated_models, rec_dirs))
    plan[fixture_plan.MOVED_KEY] = set().union(*map(fixture_plan.build_moved_models, rec_dirs))
    plan[fixture_plan.SHARED_MOVED_KEY] = set().union(
        *(fixture_plan.build_shared_moved_models(d, twin_mesh_roots(d)) for d in rec_dirs))
    print(f"  Placed fixture plan: {len(plan[fixture_plan.FIXTURE_KEY])} scenery models,"
          f" {len(plan[fixture_plan.MOVED_KEY])} script-moved")
    travels = {}
    for d in rec_dirs:
        for marker, travel in furniture_travel.sit_travels(d).items():
            travels.setdefault(marker, travel)
    plan[furniture_travel.SIT_TRAVEL_KEY] = travels
    print(f"  Sit travel plan: {len(travels)} marker ids with an authored enter animation")
    return plan


def mesh_plan(export_root, plugin) -> dict:
    """The conversion plan every member of `plugin`'s mod calls for, with its resting-items index."""
    members = _exported_members(export_root, plugin)
    if len(members) > 1:
        print(f"  Mesh plan from every member of the mod: {', '.join(members)}")
    plan = _mesh_plan([record_dir(export_root, m) for m in members])
    resting, stocked = resting_items_plan.write_index(export_root, members)
    plan[resting_items_plan.RESTING_KEY] = resting
    print(f"  Resting items plan: {stocked} fixture models share a cell "
          f"with an item")
    return plan


def _convert_mesh_tree(mesh_src, mesh_dst, asset_dir, plan,
                       mesh_subdirs, parallax, textures_only):
    """Run the NIF batch over `mesh_src`; return its stats dict.

    The wearable plan names which _0/_1/plain variants each mesh is actually
    referenced as -- without it the converter writes all three for every armor
    and clothing mesh and the plugin loads one or two.  `scan_dir` collects the
    bounds/collision entries the workers compute from the graphs they write;
    a previous run's fragments describe meshes this one replaces, so they are
    cleared first.
    See: docs/commentary/tes5_import_pipeline.md#producer-emitted-mesh-entries
    """
    mesh_scan_fragments.clear_fragments(asset_dir)
    return nif_batch.batch_convert(
        str(mesh_src), output_dir=str(mesh_dst),
        fix_textures=True, remap_skeleton=None,
        subdir_filter=mesh_subdirs,
        wearable_plan=plan,
        parallax=parallax,
        textures_only=textures_only,
        scan_dir=None if textures_only else str(asset_dir),
    )


def _convert_assembled(rec_dir, mesh_src: Path, mesh_dst: Path, plan: dict, options: tuple,
                       mesh_stats: dict) -> None:
    """Assemble Morrowind's worn armor in a temporary tree and convert it beside the plugin's meshes.

    `options` is (mesh_subdirs, parallax, textures_only); the result folds into `mesh_stats`.
    See: docs/commentary/asset_convert_armor.md#assembled-outside-the-export
    """
    mesh_subdirs, parallax, textures_only = options
    with tempfile.TemporaryDirectory(prefix='assembled_armor_') as tree:
        if not assemble_armor(rec_dir, mesh_src, tree):
            return
        result = nif_batch.batch_convert(
            tree, output_dir=str(mesh_dst), fix_textures=True, subdir_filter=mesh_subdirs, wearable_plan=plan,
            parallax=parallax, textures_only=textures_only,
            scan_dir=None if textures_only else str(mesh_src.parent),
            extra_textures=(str(mesh_src.parent / 'textures'), *master_texture_roots(mesh_src)))
    for key, value in result.items():
        if isinstance(value, int) and isinstance(mesh_stats.get(key, 0), int):
            mesh_stats[key] = mesh_stats.get(key, 0) + value
        elif isinstance(value, set):
            mesh_stats.setdefault(key, set()).update(value)


def convert_meshes(source_file, extract_dir='export', output_dir='output',
                   mesh_subdirs=None, parallax=False, textures_only=False,
                   skip_hair=False):
    """Convert extracted NIFs and copy textures into `output_dir/<source_name>/`.

    Needs prepare_sources run first. `mesh_subdirs` converts ONLY the NIFs under
    those meshes/ prefixes and skips every whole-tree pass and the texture
    copy. `parallax` ships height maps; `textures_only` ships only textures;
    `skip_hair` skips the hair pass. The mod's shared work is skipped while its
    stamp is current. Returns stats keyed 'mesh_conversion', 'textures_copied',
    'other_copied'.
    See: docs/commentary/asset_convert_stage_stamps.md#what-a-stamp-covers
    """
    extract_dir, output_dir = Path(extract_dir), Path(output_dir)
    source_name = Path(source_file).name
    asset_dir = _asset_root(extract_dir, source_name)
    rec_dir = record_dir(extract_dir, source_name)
    plugin_dir = _out_root(output_dir, source_name, extract_dir)
    ns = activate_namespace(rec_dir)
    stats = {'mesh_conversion': {}, 'textures_copied': 0, 'other_copied': 0}

    print("\n" + "=" * 60 + "\nNIF Mesh Conversion\n" + "=" * 60)
    mesh_src, mesh_dst = asset_dir / 'meshes', plugin_dir / 'meshes' / ns
    options = (mesh_subdirs, parallax, textures_only)
    plan = mesh_plan(extract_dir, source_name)
    stamp = None if mesh_subdirs else _mesh_stamp(asset_dir, ns, textures_only, parallax)
    shared = _claim_shared(plugin_dir, stamp)
    stats['mesh_conversion'] = _shared_mesh_tree(shared, mesh_src, mesh_dst, asset_dir, plan, options)
    if source_files.is_dir(mesh_src):
        _convert_assembled(rec_dir, mesh_src, mesh_dst, plan, options, stats['mesh_conversion'])
        if parallax:
            _write_parallax_notice(plugin_dir)
        _persist_mesh_manifests(stats['mesh_conversion'], asset_dir, bool(mesh_subdirs) or not shared)
    if source_files.is_dir(mesh_src) and not textures_only:
        _split_magic_art(rec_dir, mesh_src, mesh_dst, stats)
    if mesh_subdirs:
        return stats
    if not textures_only:
        stats['master_twins'] = write_master_twins(rec_dir, mesh_dst, plan)
    stats['borrowed'] = build_borrowed(rec_dir, output_dir, plugin_dir, plan, parallax, textures_only)
    if not textures_only:
        _profile_hair_and_grass(
            rec_dir, plugin_dir, stats, skip_hair or not source_files.is_dir(mesh_src),
            _master_meshes(rec_dir, output_dir, extract_dir))
    _textures_and_stamp(shared, stamp, (asset_dir, rec_dir, plugin_dir, output_dir, ns), stats)
    return stats


def _chain_roots(chain) -> list:
    """The distinct asset folders of the record folders in `chain`, in order."""
    roots = (_asset_root(export_root(rec), os.path.basename(rec)) for rec in chain)
    return list(dict.fromkeys(Path(r) for r in roots))


def _chain_stamp(stage: str, asset_dir, options: dict, subdirs: tuple) -> tuple:
    """(stage, options, trees, files) for a stage reading `subdirs` of every asset folder its records reach.

    The files are every record dump of the mod and its masters, less the texture manifests the mesh stage
    writes there itself.
    """
    chain = base_plugins.record_chain_for_assets(asset_dir)
    own = {texture_prune.MANIFEST_NAME.lower(), texture_prune.OVERLAY_MANIFEST_NAME.lower()}
    files = sorted(os.path.join(rec, n) for rec in chain if os.path.isdir(rec)
                   for n in os.listdir(rec) if n.lower().endswith('.txt') and n.lower() not in own)
    trees = [root / sub for root in _chain_roots(chain) for sub in subdirs]
    return stage, options, trees, files


def _mesh_stamp(asset_dir, ns: str, textures_only: bool, parallax: bool) -> tuple:
    """The stamp inputs of the mod's NIF batch and texture copy into namespace `ns`."""
    options = {'textures_only': textures_only, 'parallax': parallax,
               'two_sided': os.environ.get(TWO_SIDED_ENV_VAR, ''),
               'texture_map': stage_stamp.digest(morroblivion_textures.active_rows()),
               'borrowed': stage_stamp.digest(active_borrowed())}
    return _chain_stamp('meshes:' + ns, asset_dir, options, ('meshes', 'textures'))


def _claim_shared(plugin_dir, stamp) -> bool:
    """Whether this run must do the shared work `stamp` describes; a stale stamp is dropped first."""
    if stamp is None:
        return True
    if stage_stamp.is_current(plugin_dir, *stamp):
        return False
    stage_stamp.forget(plugin_dir, stamp[0])
    return True


def _shared_mesh_tree(shared: bool, mesh_src, mesh_dst, asset_dir, plan, options) -> dict:
    """The NIF batch's stats; zero counts when there is no tree or the mod's converted tree is current."""
    if not source_files.is_dir(mesh_src):
        print(f"  No meshes found at {mesh_src}")
    elif shared:
        return _convert_mesh_tree(mesh_src, mesh_dst, asset_dir, plan, *options)
    else:
        print("  The mod's converted meshes and textures are current: NIF batch and texture copy skipped")
    return {'converted': 0, 'skipped': 0, 'errors': 0}


def _textures_and_stamp(shared: bool, stamp, dirs: tuple, stats: dict) -> None:
    """Copy and repair the textures when `shared`, finish the plugin's output, then stamp a clean shared run.

    `dirs` is (asset_dir, rec_dir, plugin_dir, output_dir, ns). A skipped copy still writes the namespace
    root's default normal.
    """
    asset_dir, rec_dir, plugin_dir, output_dir, ns = dirs
    print("\n" + "=" * 60 + "\nCopy Textures to Output\n" + "=" * 60)
    if shared:
        _copy_and_fix_textures(asset_dir, plugin_dir, ns, stats, rec_dir)
    elif owns_namespace(rec_dir):
        landscape_normals.write_default_normal(plugin_dir / 'textures')
    _finish_output(rec_dir, plugin_dir, output_dir, ns, stats)
    if shared and stamp and stats['mesh_conversion'].get('errors', 0) == 0:
        stage_stamp.record(plugin_dir, *stamp)


def _finish_output(rec_dir, plugin_dir, output_dir, ns, stats):
    """Write the missing LTEX normals, then drop files an older build named non-ASCII."""
    checked, written = landscape_normals.ensure_ltex_normals(
        rec_dir, plugin_dir / 'textures', output_dir)
    stats['ltex_normals_written'] = written
    print(f"  LTEX normals: {checked} land textures, {written} flat normals "
          f"written for textures shipping none")
    stale = sum(remove_non_ascii(plugin_dir / sub / ns)
                for sub in ('meshes', 'textures'))
    print(f"  Non-ASCII names from an older build removed: {stale}")


def _master_meshes(rec_dir, output_dir, extract_dir) -> list:
    """Each direct master's converted meshes root, in header order."""
    return [_out_root(output_dir, name, extract_dir) / 'meshes'
            for name in masters_from_export_header(str(rec_dir))]


def _profile_hair_and_grass(rec_dir, plugin_dir, stats, skip_hair,
                            master_meshes=()):
    """Run the hair (unless `skip_hair`) and grass post-passes over the converted mesh tree.

    A grass model may be a master's converted mesh, found under `master_meshes`.
    """
    print("  Hair and grass...")
    if not skip_hair:
        stats['hair'] = hair_pipeline.run(rec_dir, plugin_dir / 'meshes')
        stats['head_parts'] = head_parts.run(rec_dir, plugin_dir / 'meshes')
    processed, modified, missing = grass_profile.run(
        rec_dir, plugin_dir / 'meshes', master_meshes,
        plugin_dir.parent / MOD_NAME / 'meshes' if is_hybrid(rec_dir) else None)
    stats['grass_profile'] = {
        'processed': processed, 'modified': modified, 'missing': missing}
    print(f"  Grass models: {processed} placed under landscape\\grass"
          + (f", {missing} missing" if missing else ""))


def _split_magic_art(rec_dir, mesh_src, mesh_dst, stats):
    """Derive the per-phase meshes of every magic effect this run converted, a scoped run included."""
    stats['magic_art'] = magic_art.split_effect_meshes(rec_dir, mesh_src, mesh_dst)
    print(f"  Magic effect phase meshes: {stats['magic_art']['written']} written "
          f"from {stats['magic_art']['sources']} models "
          f"({stats['magic_art']['missing']} not converted)")


def _copy_and_fix_textures(asset_dir, plugin_dir, ns, stats, rec_dir):
    """Copy the texture tree, then repair what Skyrim reads differently.

    Uncompressed formats Skyrim cannot read become BGRA, truncated mip chains
    keep their whole levels, DXT1 landscape normals gain a real alpha mask,
    a diffuse whose alpha became a `_p` height map drops to DXT1, and hair gets
    its strand layer. Only the
    namespace's ROOT plugin writes the shared `default_n.dds`. Every pass runs
    AFTER the copy, so a re-copy cannot resurrect the originals and re-running
    is a no-op.
    See: docs/commentary/asset_convert_texture.md#landscape-normal-maps-dxt1-shiny
    """
    tex_src = asset_dir / 'textures'
    if not source_files.is_dir(tex_src):
        return
    tex_dst = plugin_dir / 'textures' / ns
    jobs = _tree_jobs(tex_src, tex_dst)
    stats['textures_copied'] = len(jobs)
    print(f"  Textures: {len(jobs)} files -> {tex_dst}")
    copy_repaired(jobs, tex_dst, stats)
    stats['hair_layers'] = hair_layers.run(tex_src, tex_dst)
    if owns_namespace(rec_dir):
        landscape_normals.write_default_normal(tex_dst.parent)


def _master_tree_dirs(extract_dir, rec_dirs: list, own_trees: Path) -> list:
    """The `trees/` folders of every member's masters, in header order, less the mod's own."""
    dirs = (_asset_root(extract_dir, name) / 'trees'
            for rec in rec_dirs for name in masters_from_export_header(str(rec)))
    return [d for d in dict.fromkeys(dirs) if source_files.is_dir(d) and d != own_trees]


#: Folder of an older version's cached tree geometry, beside a mod's `trees/`; deleted when its trees convert.
OLD_TREE_DUMPS = 'spt_engine_dumps'


def convert_speedtrees(source_file, extract_dir='export', output_dir='output'):
    """Convert the mod's SpeedTree `.spt` files into NIFs under `<output>/meshes/<ns>/speedtrees`.

    The TREE records of every exported member of the mod together pick the NIFs, so any member writes the
    same set, and the stage is skipped while its stamp is current.
    See: docs/commentary/asset_convert_stage_stamps.md#speedtrees-one-set-per-mod
    """
    extract_dir, output_dir = Path(extract_dir), Path(output_dir)
    source_name = Path(source_file).name
    plugin_dir = _out_root(output_dir, source_name, extract_dir)
    spt_stats = {'spt_conversion': {'ok': 0, 'fail': 0, 'skip': 0}}
    spt_src = _asset_root(extract_dir, source_name) / 'trees'
    if not source_files.is_dir(spt_src):
        print(f"  No trees/ directory found at {spt_src}")
        return spt_stats
    rec_dir = record_dir(extract_dir, source_name)
    ns = activate_namespace(rec_dir)
    stamp = _chain_stamp('speedtrees:' + ns, spt_src.parent, {}, ('trees', 'textures'))
    if not _claim_shared(plugin_dir, stamp):
        print("  The mod's converted SpeedTrees are current: skipped")
        return spt_stats
    shutil.rmtree(spt_src.parent / OLD_TREE_DUMPS, ignore_errors=True)
    rec_dirs = [record_dir(extract_dir, m) for m in _exported_members(extract_dir, source_name)]
    spt_stats['spt_conversion'] = counts = spt_converter.convert_spt_directory(
        spt_src, plugin_dir / 'meshes' / ns / 'speedtrees', export_dir=rec_dir,
        master_tree_dirs=_master_tree_dirs(extract_dir, rec_dirs, spt_src),
        manifest=spt_converter.merge_tree_manifests(map(spt_converter.load_tree_manifest, rec_dirs)),
        scan_dir=spt_src.parent)
    if counts['fail'] == 0:
        stage_stamp.record(plugin_dir, *stamp)
    return spt_stats


def convert_sounds(source_file, extract_dir='export', output_dir='output',
                   ffmpeg_path='ffmpeg'):
    """`audio_converter.convert_sounds` for the plugin; counts converted, copied, failed, total."""
    from asset_convert.audio.audio_converter import convert_sounds as _ac_convert
    return _ac_convert(source_file, extract_dir=extract_dir,
                       output_dir=output_dir, ffmpeg_path=ffmpeg_path)


def _tree_jobs(src, dst) -> list:
    """(source, dest) for every source file under `src` (real or in the plugin's view) copied into `dst`;
    of sources sharing one destination only the last, as a serial copy left it."""
    jobs = {}
    for rel, source in source_files.files_under(src).items():
        dest = ascii_dest(dst, Path(*rel.split('\\')))
        jobs[os.path.normcase(str(dest))] = (source, dest)
    return list(jobs.values())


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(
        description="Asset pipeline: convert a plugin's assets")
    sub = parser.add_subparsers(dest='cmd')

    p_convert = sub.add_parser('convert', help='Convert extracted assets (meshes + speedtrees)')
    p_convert.add_argument('source_file')
    p_convert.add_argument('--extract-dir', default='export')
    p_convert.add_argument('--output-dir', default='output')

    p_sounds = sub.add_parser('sounds', help='Copy sound files to output')
    p_sounds.add_argument('source_file')
    p_sounds.add_argument('--extract-dir', default='export')
    p_sounds.add_argument('--output-dir', default='output')

    args = parser.parse_args()
    if args.cmd == 'convert':
        convert_meshes(args.source_file,
                       extract_dir=args.extract_dir, output_dir=args.output_dir)
        convert_speedtrees(args.source_file,
                           extract_dir=args.extract_dir, output_dir=args.output_dir)
    elif args.cmd == 'sounds':
        convert_sounds(args.source_file,
                    extract_dir=args.extract_dir, output_dir=args.output_dir)
    else:
        parser.print_help()
