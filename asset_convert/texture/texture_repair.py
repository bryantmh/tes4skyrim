"""
The repairs a texture needs before Skyrim reads it the same way the source game did, applied to each file's
bytes as it is written: uncompressed formats become BGRA, truncated mip chains keep their whole levels, a
.tga/.bmp without a .dds twin gains one, normal maps get a constant specular mask, and a diffuse whose alpha
became a `_p` height map drops to DXT1.

CLI: python -m asset_convert.texture.texture_repair <textures root> repairs a loose tree in place.

See: docs/commentary/asset_convert_texture.md#landscape-normal-maps-dxt1-shiny
"""

import os
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from asset_convert.game_paths import current_namespace
from asset_convert.nif.tex_paths import IMAGE_EXTS
from asset_convert.sources import output_files, source_files
from asset_convert.texture import image_transcode, landscape_normals, uncompressed_textures
from asset_convert.texture import parallax as _parallax
from core.worker_budget import io_map


class _Write(NamedTuple):
    """One repair run: the texture root, the textures it writes, the .dds it transcodes, the opacity keeps."""
    root: Path
    written: frozenset
    transcoded: frozenset
    keep: frozenset
    prefix: str


def copy_repaired(jobs: list, tex_dst, stats: dict) -> None:
    """Write each (source, dest) of `jobs` under the texture root `tex_dst` repaired, through `write_output`.

    A dest that is its own source is rewritten only when a repair changed it. The counts land in `stats`
    and are printed. See: docs/commentary/asset_convert_bsa.md#straight-to-archive
    """
    root = Path(tex_dst)
    written = frozenset(_rel(root, dest) for _src, dest in jobs)
    run = _Write(root, written,
                 frozenset(_twin(rel) for rel in written if _is_image(rel) and not _shipped(root, written, rel)),
                 frozenset(k.replace('/', '\\').lower()
                           for k in stats.get('mesh_conversion', {}).get('alpha_opacity_diffuse', ())),
                 'textures\\' + current_namespace() + '\\')
    _report(sum(io_map(lambda job: _write_one(job, run), jobs), Counter()), stats)


def repair_texture_tree(tex_dst, stats: dict) -> None:
    """Repair the loose texture tree `tex_dst` in place; re-running is a no-op."""
    root = Path(tex_dst)
    files = [Path(d) / name for d, _dirs, names in os.walk(root) for name in names] if root.is_dir() else []
    copy_repaired([(str(path), path) for path in files], root, stats)


def _rel(root: Path, dest) -> str:
    """`dest` relative to the texture root, lower case with backslashes."""
    return os.path.relpath(dest, root).replace('/', '\\').lower()


def _is_image(rel: str) -> bool:
    """Whether `rel` is a .tga/.bmp the repair transcodes."""
    return rel.rpartition('.')[2] in IMAGE_EXTS


def _twin(rel: str) -> str:
    """The .dds beside the image `rel`."""
    return rel.rpartition('.')[0] + '.dds'


def _shipped(root: Path, written: frozenset, rel: str) -> bool:
    """Whether the image `rel` has its .dds twin in this write or already in the output."""
    return _twin(rel) in written or output_files.exists(root / _twin(rel))


def _write_one(job: tuple, run: _Write) -> Counter:
    """Repair and write one (source, dest); the counts it adds."""
    src, dest = job
    data = source_files.read_source(src)
    rel, counts = _rel(run.root, dest), Counter()
    fixed = repair_dds(rel, data, run, counts) if rel.endswith('.dds') else data
    if fixed is not data or os.path.normcase(str(src)) != os.path.normcase(str(dest)):
        output_files.write_output(dest, fixed)
    if _is_image(rel):
        counts['tga_found'] += 1
        if _twin(rel) in run.transcoded:
            dds = image_transcode.transcode_bytes(data, Path(dest).name)
            counts['tga_written' if dds else 'tga_failed'] += 1
            if dds:
                output_files.write_output(Path(dest).with_suffix('.dds'), repair_dds(_twin(rel), dds, run, counts))
    return counts


def repair_dds(rel: str, data: bytes, run: _Write, counts: Counter) -> bytes:
    """`data` (the DDS at texture path `rel`) with every repair applied; what each did lands in `counts`."""
    data, result = uncompressed_textures.repair_bytes(data)
    counts['dds_checked'] += 1
    if result:
        counts[result] += 1
    if rel.endswith('_n.dds'):
        data = _normal_mask(rel, data, counts)
    height = rel[:-4] + '_p.dds'
    if not rel.endswith('_p.dds') and (height in run.written or height in run.transcoded
                                       or output_files.exists(run.root / height)):
        data = _strip_alpha(rel, data, run, counts)
    return data


def _normal_mask(rel: str, data: bytes, counts: Counter) -> bytes:
    """A normal map with the constant specular mask it needs: the landscape one in `landscape\\`, else the
    default where `spec_mask` finds no real mask."""
    blob = landscape_normals.top_mip_bytes(data)
    if rel.startswith('landscape\\'):
        counts['land_checked'] += 1
        alpha, kind = landscape_normals.SPECULAR_ALPHA, 'land'
        if blob is not None and landscape_normals.is_constant_alpha(_parallax.classify_alpha(blob), alpha):
            return data
    elif '\\landscape\\' in '\\' + rel:
        return data
    else:
        counts['spec_checked'] += 1
        alpha, kind = landscape_normals.DEFAULT_MASK_ALPHA, 'spec'
        verdict = None if blob is None else landscape_normals.spec_verdict(blob, alpha)
        if verdict is not None:
            counts['kind_' + verdict] += 1
        if verdict in (None, 'mask', 'already'):
            return data
    fixed = landscape_normals.constant_alpha_bytes(data, alpha)
    if fixed is None:
        return data
    counts[kind + '_fixed'] += 1
    return fixed


def _strip_alpha(rel: str, data: bytes, run: _Write, counts: Counter) -> bytes:
    """A diffuse beside a `_p` height map dropped to DXT1, unless a shape reads its alpha as opacity."""
    if run.prefix + rel in run.keep or rel in run.keep:
        counts['diffuse_kept'] += 1
        return data
    blob = _parallax.strip_alpha_to_bc1(data)
    if blob is None:
        counts['diffuse_skipped'] += 1
        return data
    counts['diffuse_bc1'] += 1
    counts['diffuse_saved'] += len(data) - len(blob)
    return blob


def _report(c: Counter, stats: dict) -> None:
    """Store and print the repair counts."""
    stats['tga_transcoded'] = c['tga_written']
    if c['tga_found']:
        print(f"  Loose TGA/BMP: {c['tga_found']} found, {c['tga_written']} transcoded to DDS"
              + (f", {c['tga_failed']} failed" if c['tga_failed'] else ""))
    stats['uncompressed_textures'] = {'checked': c['dds_checked'], 'transcoded': c['transcoded'],
                                      'trimmed': c['trimmed']}
    print(f"  Uncompressed textures: {c['transcoded']} transcoded to BGRA (L8, 16- and 24-bit), "
          f"{c['trimmed']} truncated mip chains trimmed")
    stats['landscape_normals_fixed'] = c['land_fixed']
    print(f"  Landscape normals: {c['land_checked']} checked, {c['land_fixed']} given the mask")
    stats['spec_alpha_fixed'] = c['spec_fixed']
    print(f"  Specular masks: {c['spec_checked']} normal maps checked, {c['spec_fixed']} given a constant mask "
          f"(alpha {landscape_normals.DEFAULT_MASK_ALPHA}/255)")
    kinds = {k[5:]: v for k, v in c.items() if k.startswith('kind_')}
    if kinds:
        print('    ' + ', '.join(f'{k}={v}' for k, v in sorted(kinds.items())))
    n, skip, kept = c['diffuse_bc1'], c['diffuse_skipped'], c['diffuse_kept']
    if n or skip or kept:
        stats['parallax_diffuse_bc1'] = n
        print(f"  Parallax diffuse: {n} DXT5->DXT1 ({c['diffuse_saved'] / (1024 * 1024):.1f} MB saved)"
              + (f", {kept} kept (read as opacity)" if kept else "")
              + (f", {skip} already stripped" if skip else ""))


if __name__ == '__main__':
    repair_texture_tree(sys.argv[1], {})
