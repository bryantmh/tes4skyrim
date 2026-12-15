"""FO3/FNV addon models: Skyrim attaches an ADDN's model as a BSMasterParticleSystem.

The engine treats an addon model's root as a BSMasterParticleSystem and writes
into it past a plain node's end, so a model whose root is anything else
(FO3/FNV FireSmall01, `Effects\\ExplosionFireSmall01.NIF`) gets a master root
laid out like all 89 vanilla ADDN models.
See: docs/commentary/asset_convert_falloutnv.md#addon-model-roots
"""

import os

from asset_convert.nif.nifcore import NifFormat

#: Vanilla BSMasterParticleSystem values: 90 of 90 cap emitters at 20, and every root's flags are 14.
_MAX_EMITTERS = 20
_ROOT_FLAGS = 14

#: Export folder -> the mesh paths (lower case, relative to meshes/) its ADDN records name.
_MODELS: dict = {}


def _mesh_key(path: str) -> str:
    """`path` relative to its `meshes/` folder, lower case with forward slashes."""
    path = path.replace('\\\\', '/').replace('\\', '/').lower()
    return path.split('/meshes/', 1)[-1]


def addon_models(export_dir: str) -> frozenset:
    """The mesh paths the export's ADDN records name; read once per export folder."""
    if export_dir not in _MODELS:
        path = os.path.join(export_dir, 'ADDN.txt')
        models = set()
        if os.path.isfile(path):
            with open(path, encoding='utf-8', errors='replace') as f:
                models = {_mesh_key(line.split('=', 1)[1].strip()) for line in f if line.startswith('Model.MODL=')}
        _MODELS[export_dir] = frozenset(models)
    return _MODELS[export_dir]


def wrap_addon_root(data, src_path: str) -> bool:
    """Give an ADDN model with a plain root a BSMasterParticleSystem root over it; True when wrapped."""
    norm = src_path.replace('\\', '/')
    cut = norm.lower().find('/meshes/')
    root = data.roots[0] if data.roots else None
    if (cut < 0 or isinstance(root, NifFormat.BSMasterParticleSystem)
            or _mesh_key(norm) not in addon_models(norm[:cut])):
        return False
    root.__class__ = NifFormat.NiNode
    master = NifFormat.BSMasterParticleSystem()
    master.name, master.flags, master.max_emitter_objects = root.name, _ROOT_FLAGS, _MAX_EMITTERS
    master.num_children = 1
    master.children.update_size()
    master.children[0] = root
    systems = [b for b in data.blocks if isinstance(b, NifFormat.NiParticleSystem)]
    master.num_particle_systems = len(systems)
    master.particle_systems.update_size()
    for i, system in enumerate(systems):
        master.particle_systems[i] = system
    data.roots = [master]
    return True
