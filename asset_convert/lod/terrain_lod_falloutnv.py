"""
FO3/FNV distant-LOD layout.

Oblivion keys its shipped LOD tiles by the worldspace's decimal FormID, flat in
one directory. FO3/FNV key them by EDITORID, one directory per worldspace, so
the FormID scan sees nothing and every FO3/FNV worldspace looks like it ships no
LOD at all.

See: docs/commentary/asset_convert_terrain.md#fo3fnv-keys-lod-by-editorid
"""

from collections import Counter

#: FO3/FNV LOD roots, each holding one directory per worldspace EditorID.
LOD_ROOTS = ('meshes/landscape/lod', 'textures/landscape/lod')


def edid_keyed_lod_tiles(tiles: dict) -> Counter:
    """{lowercase worldspace edid: tile count} from `tiles` (`names_under` of `LOD_ROOTS`)."""
    return Counter(name.split('\\', 1)[0] for sub in LOD_ROOTS for name in sorted(tiles[sub]) if '\\' in name)


def resolve_edid_keyed(by_edid, edid_by_fid, to_converted, already):
    """[(edid, formid)] for EditorID-keyed worldspaces, busiest first.

    Skips any worldspace the FormID-keyed scan already reported, and any whose
    EditorID no WRLD record claims.
    """
    fid_by_edid = {e.lower(): f for f, e in edid_by_fid.items()}
    named = [(edid_by_fid[fid_by_edid[e]], fid_by_edid[e], n)
             for e, n in by_edid.items() if e in fid_by_edid]
    named.sort(key=lambda t: -t[2])
    return [(to_converted(edid), fid)
            for edid, fid, _n in named if fid not in already]
