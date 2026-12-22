"""Whole-animal body meshes: one merged NIF per NIFZ part set a CREA wears.

Serves a creature folder's own project, and a plugin whose creatures wear
their own parts on a MASTER's rig (`convert_rider_bodies`).
See: docs/commentary/asset_convert_creature.md#rider-bodies
"""

import os
import shutil
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from asset_convert.havok.creature_mesh import (merge_creature_body, source_attachment_node,
                                               source_hidden_attachment_nodes, split_rig_body)
from asset_convert.havok.hkx_behavior import project_layout
from asset_convert.havok.hkx_skeleton import RIG_NIF
from asset_convert.nif.nif_converter import convert_nif
from asset_convert.nif.shaders import master_texture_roots
from asset_convert.sources import source_files
from core.plugin_masters import export_root, masters_from_export_header
from output_layout import asset_root, assets_for
from tes5_import.actors.creature_projects import BODIES_NAME, load_projects
from tes5_import.base.artifact_schema import read_artifact, write_artifact
from tes5_import.base.text_reader import parse_export_file


# ---------------------------------------------------------------------------
# What the records wear
# ---------------------------------------------------------------------------

def model_dir(rec: dict) -> str:
    """The folder of a CREA's Model.MODL, lowercase and relative to `meshes`; '' without one."""
    parts = [p for p in (rec.get('Model.MODL') or '').replace('/', '\\').lower().split('\\') if p]
    if parts and parts[0] == 'meshes':
        parts = parts[1:]
    return '\\'.join(parts[:-1])


def rig_file(folder_files, named) -> str:
    """The rig among lowercase file names: `RIG_NIF`, else the first of the CREA-`named` models, else ''.

    See: docs/commentary/asset_convert_creature.md#named-rigs
    """
    return next((name for name in (RIG_NIF, *named) if name in folder_files), '')


def creature_records(export_dir: str) -> list:
    """The plugin's exported CREA records."""
    path = os.path.join(export_dir, 'CREA.txt')
    return parse_export_file(path) if os.path.exists(path) else []


def part_sets_by_dir(export_dir: str) -> dict:
    """{`model_dir`: [distinct NIFZ part set, a tuple of lowercase .nif names]}."""
    out = {}
    for rec in creature_records(export_dir):
        folder = model_dir(rec)
        names = ((rec.get(f'NIFZ[{i}]') or '').lower() for i in range(int(rec.get('NIFZCount', 0) or 0)))
        parts = tuple(name for name in names if name.endswith('.nif'))
        if folder and parts and parts not in out.setdefault(folder, []):
            out[folder].append(parts)
    return out


def part_sets_by_folder(export_dir: str) -> dict:
    """`part_sets_by_dir` keyed on the folder's leaf name, which names its project."""
    out = {}
    for folder, sets in part_sets_by_dir(export_dir).items():
        known = out.setdefault(folder.split('\\')[-1], [])
        known += [parts for parts in sets if parts not in known]
    return out


def rig_names_by_folder(export_dir: str) -> dict:
    """{creature folder's leaf name: [model file names its CREA records use, lowercase, most used first]}."""
    out = {}
    for rec in creature_records(export_dir):
        if folder := model_dir(rec):
            model = rec['Model.MODL'].replace('/', '\\').lower().split('\\')[-1]
            out.setdefault(folder.split('\\')[-1], Counter())[model] += 1
    return {folder: [name for name, _n in names.most_common()] for folder, names in out.items()}


# ---------------------------------------------------------------------------
# Merging
# ---------------------------------------------------------------------------

class PartStage:
    """Parts converted once each into a staging folder, then merged set by set.

    A merge never reads a file another merge wrote: part sets share parts.
    """

    def __init__(self, folder: str):
        """An empty stage in `folder`."""
        self.folder = folder
        self.converted, self.attachments, self.failures = {}, {}, []

    def add(self, src: str, owner: str = '') -> None:
        """Converts source part `src` of the source file `owner`; its attachment node is read first: convert_nif strips it."""
        name = os.path.basename(src).lower()
        dst = os.path.join(self.folder, name)
        try:
            self.attachments[dst] = source_attachment_node(src)
        except Exception:
            self.attachments.pop(dst, None)
        error = convert_nif(src, dst, creature=True, tex_fallback=master_texture_roots(owner or src)).get('error')
        if error:
            self.failures.append((name, error))
        else:
            self.converted[name] = dst

    def add_rig_body(self, rig: str) -> None:
        """Converts the body the source rig carries itself, if it does.

        See: docs/commentary/asset_convert_creature.md#rig-bodies
        """
        for part in split_rig_body(rig, os.path.join(self.folder, 'rig_body')):
            self.add(part, rig)

    def merge(self, part_sets: list, proj_dir: str, skeleton: str, hidden: set) -> tuple:
        """One skinned NIF per set in `proj_dir`, named after its first part.

        Returns ([file], {'|'.join(set): file}, {staged paths used}).
        """
        bodies, body_map, used = [], {}, set()
        for parts in part_sets:
            paths = [self.converted[part] for part in parts if part in self.converted]
            if not paths:
                continue
            stem, n = os.path.splitext(parts[0])[0], 2
            name = f'{stem}.nif'
            while name in bodies:
                name, n = f'{stem}_{n:02d}.nif', n + 1
            try:
                merge_creature_body(paths, os.path.join(proj_dir, name), skeleton_path=skeleton,
                                    attachments=self.attachments, hidden_nodes=hidden)
            except Exception as error:
                self.failures.append((name, f'{type(error).__name__}: {error}'))
                shutil.copy2(paths[0], os.path.join(proj_dir, name))
            bodies.append(name)
            body_map['|'.join(parts)] = name
            used.update(paths)
        return bodies, body_map, used


# ---------------------------------------------------------------------------
# Riders: a plugin's own parts on a master's rig
# ---------------------------------------------------------------------------

def _rider_jobs(export_dir: str, out_meshes_dir: str, names, namespace: str) -> list:
    """The folders to build: (folder, part sets, [mesh folder to look for parts in], rig file, body dir, output folder)."""
    projects, owner_slot = load_projects(export_dir, own_bodies=False)
    masters, root, jobs = masters_from_export_header(export_dir), export_root(export_dir), []
    wanted = None if names is None else {name.lower() for name in names}
    for rel, sets in sorted(part_sets_by_dir(export_dir).items()):
        folder = rel.split('\\')[-1]
        if folder not in owner_slot or wanted is not None and folder not in wanted:
            continue
        roots = [asset_root(root, name) for name in masters]
        owner = os.path.join(str(roots[owner_slot[folder]]), 'meshes', rel)
        places = [os.path.join(str(place), 'meshes', rel) for place in (assets_for(export_dir), *reversed(roots))]
        built = projects[folder].get('body_map') or {}
        sets = [parts for parts in sets if '|'.join(parts) not in built]
        rig = os.path.join(owner, projects[folder].get('rig') or RIG_NIF)
        if sets and source_files.exists(rig):
            layout = project_layout(folder, namespace)
            jobs.append((folder, sets, places, rig, layout['body_dir'],
                         os.path.join(out_meshes_dir, layout['fs_dir'])))
    return jobs


def _convert_rider(job: tuple) -> tuple:
    """(folder, {'|'.join(set): meshes-relative body path}, failures) for one `_rider_jobs` entry."""
    folder, sets, places, rig, body_dir, out_dir = job
    stage = PartStage(os.path.join(out_dir, '_parts'))
    shutil.rmtree(out_dir, ignore_errors=True)
    for part in sorted({part for parts in sets for part in parts}):
        src = next((path for path in (os.path.join(place, part) for place in places) if source_files.exists(path)), None)
        if src is not None:
            stage.add(src)
    body_map = {}
    if stage.converted:
        skeleton = os.path.join(stage.folder, 'rig', RIG_NIF)
        convert_nif(rig, skeleton, creature=True, tex_fallback=master_texture_roots(os.path.dirname(rig)))
        body_map = stage.merge(sets, out_dir, skeleton, source_hidden_attachment_nodes(rig))[1]
    shutil.rmtree(stage.folder if body_map else out_dir, ignore_errors=True)
    return folder, {key: f'{body_dir}\\{name}' for key, name in body_map.items()}, stage.failures


def convert_rider_bodies(export_dir: str, out_meshes_dir: str, names, namespace: str, workers: int, log) -> None:
    """Builds the bodies no master has for the part sets this plugin's creatures wear on a master's rig.

    Writes `BODIES_NAME` beside the records; a run scoped to `names` keeps the other folders' entries.
    See: docs/commentary/asset_convert_creature.md#rider-bodies
    """
    path = os.path.join(export_dir, BODIES_NAME)
    plugin = os.path.basename(os.path.normpath(export_dir))
    jobs = _rider_jobs(export_dir, out_meshes_dir, names, namespace)
    made = read_artifact(path, plugin) if names is not None and os.path.exists(path) else {}
    if jobs:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
            for folder, bodies, failures in pool.map(_convert_rider, jobs):
                made[folder] = bodies
                log(f"  [ok] {folder}: {len(bodies)} bodies on a master's rig"
                    + (f', {len(failures)} failures: {failures[:3]}' if failures else ''))
    if made:
        write_artifact(path, plugin, made)
    elif os.path.exists(path):
        os.remove(path)
