"""The steps every Redguard Visual Overhaul build shares: archive references, source textures and publishing.

A model is replaced at every path the converted archive holds it under, found by model name, since the export writes
models that draw alike once and keeps the first path. See: docs/commentary/assets_redguard_visual_overhaul.md#paths
"""
from functools import lru_cache
import io
from pathlib import Path
import re

from PIL import Image

from asset_convert.nif.nif_converter_morrowind import moved_twin
from asset_convert.nif.render_shapes import nif_bytes
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.sources import output_files
from asset_convert.sources.bsa_extract import list_entries, read_bsa_files
from tes5_import.record_types.script_moved import twin_path

ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT / "output/Redguard.esm/Redguard.bsa"
OUTPUT = ROOT / "output/Redguard Visual Overhaul"
#: The node of a converted model that shows its frames in turn (redguard_nif.waving_nif).
FRAMES = b"RGFrames"


def model_path(name):
    """A pattern for every converted path of model `name` (`meshes/redguard/<folder>/<name>.nif`)."""
    return re.compile(rf"meshes/redguard/[^/]+/{re.escape(name.lower())}\.nif")


def model_references(archive, names):
    """{archive path: NIF bytes} for every path of each model in `names`, at rest; raises when one has none."""
    patterns = [model_path(name) for name in names]
    paths = {name.lower().replace(chr(92), "/") for name, *_ in list_entries(archive)[2]}
    wanted = {p for p in paths if any(pat.fullmatch(p) for pat in patterns)}
    missing = [name for name, pat in zip(names, patterns) if not any(pat.fullmatch(p) for p in wanted)]
    if missing:
        raise ValueError(f"{archive} holds no mesh for {', '.join(missing)}")
    return {name.replace(chr(92), "/"): at_rest(raw) for name, raw in read_bsa_files(archive, wanted).items()}


def at_rest(raw):
    """The NIF `raw` with only the first of the frames it shows in turn, and nothing left to turn them."""
    if FRAMES not in raw:
        return raw
    data = read_nif(raw)
    root = data.roots[0]
    turning = next(child for child in root.children if child.name == FRAMES)
    [first] = turning.children[0].children
    root.set_children([child for child in root.children if child is not turning] + list(first.children))
    root.controller = None
    kept = [extra for extra in root.get_extra_datas() if not isinstance(extra, NifFormat.BSBehaviorGraphExtraData)]
    root.num_extra_data_list = len(kept)
    root.extra_data_list.update_size()
    for i, extra in enumerate(kept):
        root.extra_data_list[i] = extra
    return nif_bytes(data)


def archive_files(archive, paths):
    """{forward-slash path: bytes} of the archive entries `paths`."""
    return {name.replace(chr(92), "/").lower(): raw for name, raw in read_bsa_files(archive, set(paths)).items()}


@lru_cache(None)
def source_image(stem, folder="island"):
    """The converted source texture `stem` as an RGB image, from scene `folder` when it has one there; "scene/stem" names the scene."""
    folder, stem = stem.split("/") if "/" in stem else (folder, stem)
    paths = [name.lower().replace(chr(92), "/") for name, *_ in list_entries(ARCHIVE)[2]]
    found = sorted((p for p in paths if p.endswith(f"/{stem}.dds")), key=lambda p: f"/{folder}/" not in p)
    with Image.open(io.BytesIO(archive_files(ARCHIVE, found[:1])[found[0]])) as image:
        return image.convert("RGB")


def movable_twins(files, archived):
    """{twin path: NIF bytes} for each mesh of `files` whose converted model has a movable twin in `archived`.

    See: docs/commentary/asset_convert_collision.md#moved-twin
    """
    return {twin_path(rel): moved_twin(raw) for rel, raw in files.items()
            if twin_path(Path(rel).as_posix().lower()) in archived}


def publish(output, files, names):
    """Write `files` ({relative path: bytes}) and their movable twins under `output`, first deleting the models' meshes no longer built."""
    files = files | movable_twins(files, {name.lower().replace(chr(92), "/") for name, *_ in list_entries(ARCHIVE)[2]})
    patterns = [model_path(name) for name in names]
    keep = {Path(rel).as_posix().lower() for rel in files}
    meshes = Path(output) / "meshes"
    for old in output_files.files_under(meshes, ".nif"):
        rel = "meshes/" + old.replace(chr(92), "/")
        if rel not in keep and any(pat.fullmatch(rel) for pat in patterns):
            output_files.discard(Path(output) / rel)
    for rel, raw in files.items():
        target = Path(output) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
