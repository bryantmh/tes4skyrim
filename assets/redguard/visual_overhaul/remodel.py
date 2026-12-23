"""The build every refined model family shares: read the sources, build, bake occlusion, write NIFs and textures.

A family names its models (a function from the source Shell to a Model), its skins (functions that paint a Skin) and
how each skin is lit. See: docs/commentary/assets_redguard_visual_overhaul.md
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
import os
from pathlib import Path
import subprocess

import numpy as np

from asset_convert.texture.image_transcode import encode_dds
from core.subprocess_flags import POPEN_FLAGS
from nif_export import build_shape, lighting, replace_geometry
from overhaul_build import ARCHIVE, OUTPUT, ROOT, model_references, publish
from refine import read_shell

BLENDER = ROOT / "temp/blender-4.5.17-windows-x64/blender.exe"
WORK = ROOT / "temp/redguard_remodels/build"
MOST_VERTICES = 60000


@dataclass
class Look:
    """How a skin is lit: seen from both sides, glossiness exponent, specular strength, light let through a leaf."""

    both_sides: bool = False
    glossiness: float = 14.0
    specular: float = .4
    through: float = 0.0


@dataclass
class Family:
    """One remodel family: texture folder, model builders, skin painters, looks, and occlusion distance and depth."""

    folder: str
    models: dict
    skins: dict
    looks: dict = field(default_factory=dict)
    reach: float = 60.0
    shade: float = .75

    @property
    def tex_dir(self):
        """The family's texture folder inside Data."""
        return Path("textures/redguard") / self.folder


class Model:
    """Triangles gathered per skin; a row is position, normal, uv and an rgb tint."""

    def __init__(self):
        """Start with no triangles."""
        self.rows = {}

    def add(self, skin, rows, tint=1.0):
        """Add (3n, 8) corner rows drawn with `skin`; `tint` is a gray, a color, or one of either per row."""
        tint = np.asarray(tint, float)
        tint = tint[:, None] if tint.shape == (len(rows),) else tint
        self.rows.setdefault(skin, []).append(np.column_stack([rows, np.broadcast_to(tint, (len(rows), 3))]))

    def joined(self):
        """{skin: (3n, 11) rows} without triangles that have no area."""
        out = {}
        for skin, parts in self.rows.items():
            tris = np.concatenate(parts).reshape(-1, 3, 11)
            out[skin] = tris[doubled_area(tris[:, :, :3]) > 1e-3].reshape(-1, 11)
        return out


def doubled_area(corners):
    """Twice the area of each (n,3,3) triangle."""
    return np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)


def bake_openness(models, blender, work, reach):
    """{model: openness per row, in skin order}, baked by Blender from the finished triangles."""
    jobs = {}
    for name, rows in models.items():
        jobs[name] = np.concatenate([r[:, :3] for r in rows.values()]).reshape(-1, 3, 3)
        jobs[name + ".reach"] = np.array(reach)
    work.mkdir(parents=True, exist_ok=True)
    np.savez(work / "corners.npz", **jobs)
    subprocess.run([str(blender), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                    str(Path(__file__).with_name("ao_blender.py")), "--", str(work / "corners.npz"),
                    str(work / "open.npz")], check=True, stdout=subprocess.DEVNULL, **POPEN_FLAGS)
    return {name: values.ravel() for name, values in np.load(work / "open.npz").items()}


def shaded(rows, openness, shade):
    """`rows` with their tint darkened where closed in; corners sharing a place and normal share one amount."""
    _, index = np.unique(rows[:, :6].round(2), axis=0, return_inverse=True)
    mean = (np.bincount(index, openness) / np.bincount(index))[index]
    out = rows.copy()
    out[:, 8:] = np.clip(rows[:, 8:] * (1 - shade * (1 - mean))[:, None], 0, 1).round(2)
    return out


def payloads(rows):
    """Indexed `build_shape` payloads for corner rows, each within one shape's vertex limit."""
    for part in np.array_split(rows.reshape(-1, 3, 11), len(rows) // MOST_VERTICES + 1):
        points, index = np.unique(part.reshape(-1, 11).round(4), axis=0, return_inverse=True)
        tris = index.reshape(-1, 3)
        yield {"verts": points.tolist(), "tris": tris[doubled_area(points[tris][:, :, :3]) > 2e-4].tolist()}


def build_shapes(family, name, rows):
    """The NIF shapes of one model."""
    shapes = []
    for skin, part in rows.items():
        look = family.looks.get(skin, Look())
        for payload in payloads(part):
            shader = lighting(family.tex_dir, skin, look.both_sides, look.glossiness, look.specular,
                              through=look.through)
            shapes.append(build_shape(f"{name}_{skin}", payload, shader))
    print(f"{name}: {sum(s.data.num_triangles for s in shapes):,} triangles, "
          f"{sum(s.data.num_vertices for s in shapes):,} vertices, {len(shapes)} shapes", flush=True)
    return shapes


def paint_job(job):
    """(key, color DDS, normal DDS) of one skin, in a worker."""
    key, painter = job
    color, normal = painter().images()
    return key, encode_dds(color), encode_dds(normal)


def skin_files(family, keys, workers=10):
    """{relative path: DDS bytes} of the family's skins named `keys`."""
    files = {}
    with ProcessPoolExecutor(min(workers, os.cpu_count())) as pool:
        for key, color, normal in pool.map(paint_job, [(key, family.skins[key]) for key in sorted(keys)]):
            files[family.tex_dir / f"{key}.dds"], files[family.tex_dir / f"{key}_n.dds"] = color, normal
    return files


def model_files(family, names, sources, blender):
    """({relative path: NIF bytes}, skins used) of the models `names`, over their `sources` ({path: NIF bytes})."""
    first = {Path(rel).stem: raw for rel, raw in sorted(sources.items(), reverse=True)}
    models = {name: family.models[name](read_shell(first[name])).joined() for name in names}
    openness, files, used = bake_openness(models, blender, WORK / family.folder, family.reach), {}, set()
    for name, rows in models.items():
        cuts = np.cumsum([len(part) for part in rows.values()])[:-1]
        lit = {skin: shaded(part, amount, family.shade)
               for (skin, part), amount in zip(rows.items(), np.split(openness[name], cuts))}
        shapes = build_shapes(family, name, lit)
        used |= set(rows)
        files.update({Path(rel): replace_geometry(raw, shapes) for rel, raw in sources.items()
                      if Path(rel).stem == name})
    return files, used


def build(family, args):
    """Build the chosen models and their textures and write them into the loose mod."""
    names = args.models or list(family.models)
    files, used = model_files(family, names, model_references(args.archive, names), args.blender)
    if not args.meshes_only:
        files.update(skin_files(family, used))
    publish(args.output, files, names)
    if not args.models and not args.meshes_only:
        drop_stale(Path(args.output) / family.tex_dir, files)
    print(f"Wrote {len(files)} files to {args.output}")


def drop_stale(folder, files):
    """Delete the textures in the family's own `folder` that the full build no longer writes."""
    keep = {Path(rel).name for rel in files}
    for old in folder.glob("*.dds"):
        if old.name not in keep:
            old.unlink()


def run(family, doc):
    """The command line of a family's build.py."""
    parser = argparse.ArgumentParser(description=doc)
    parser.add_argument("--models", nargs="*", choices=list(family.models), help="Only these models")
    parser.add_argument("--meshes-only", action="store_true", help="Keep the textures of the last build")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--archive", default=ARCHIVE, type=Path, help="Converted Redguard.bsa")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    build(family, parser.parse_args())
