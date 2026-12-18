"""The steps every Redguard Visual Overhaul build shares: Blender export, archive references and publishing.

A model is replaced at every path the converted archive holds it under, found by model name, since the export writes
models that draw alike once and keeps the first path. See: docs/commentary/assets_redguard_visual_overhaul.md#paths
"""
import json
from pathlib import Path
import re
import subprocess

from asset_convert.sources.bsa_extract import list_entries, read_bsa_files
from core.subprocess_flags import POPEN_FLAGS

ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT / "output/Redguard.esm/Redguard.bsa"
OUTPUT = ROOT / "output/Redguard Visual Overhaul"


def blender_geometry(blender, blend, exporter, scratch):
    """Run `exporter` on `blend` in background Blender, writing into `scratch`; its geometry.json."""
    subprocess.run([blender, "--background", "--factory-startup", str(blend), "--python-exit-code", "1",
                    "--python", str(exporter), "--", str(scratch)], check=True, **POPEN_FLAGS)
    return json.loads((Path(scratch) / "geometry.json").read_text())


def model_path(name):
    """A pattern for every converted path of model `name` (`meshes/redguard/<folder>/<name>.nif`)."""
    return re.compile(rf"meshes/redguard/[^/]+/{re.escape(name.lower())}\.nif")


def model_references(archive, names):
    """{archive path: NIF bytes} for every path of each model in `names`; raises when one has none."""
    patterns = [model_path(name) for name in names]
    paths = {name.lower().replace(chr(92), "/") for name, *_ in list_entries(archive)[2]}
    wanted = {p for p in paths if any(pat.fullmatch(p) for pat in patterns)}
    missing = [name for name, pat in zip(names, patterns) if not any(pat.fullmatch(p) for p in wanted)]
    if missing:
        raise ValueError(f"{archive} holds no mesh for {', '.join(missing)}")
    return {name.replace(chr(92), "/"): raw for name, raw in read_bsa_files(archive, wanted).items()}


def publish(output, files, names):
    """Write `files` ({relative path: bytes}) under `output`, first deleting the models' meshes no longer built."""
    patterns = [model_path(name) for name in names]
    keep = {Path(rel).as_posix().lower() for rel in files}
    meshes = Path(output) / "meshes"
    for old in meshes.rglob("*.nif") if meshes.is_dir() else ():
        rel = old.relative_to(output).as_posix().lower()
        if rel not in keep and any(pat.fullmatch(rel) for pat in patterns):
            old.unlink()
    for rel, raw in files.items():
        target = Path(output) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
