"""FO3/FNV dismemberment gore caps, kept hidden as the FO3 engine loads them.

FO3/FNV hide BSDismemberSkinInstance partitions typed 101-113 (section caps)
and 201-213 (torso caps) at load and reveal one when a limb comes off.
Skyrim has no limb dismemberment and the converter rebuilds partitions from
the wearing record's slot, so the caps would render permanently; the hidden
bit keeps them off and the geometry prep carries it through.

See: docs/commentary/asset_convert_falloutnv.md#dismemberment-gore-caps
"""

from collections import Counter
from itertools import groupby

from asset_convert.nif.nifcore import NifFormat

from asset_convert.character.skyrim_overrides import SBP_34_FOREARMS
from asset_convert.collision.collision_falloutnv import is_fallout_source
from asset_convert.nif.nif_flags import NIF_FLAG_HIDDEN

#: BSDismemberBodyPartType values FO3/FNV hide until that limb is severed.
_CAP_RANGE = range(100, 1000)

#: The extra data LegacyRuntime reads a shape's authored body sections from (sever_mesh.h, kSectionsName).
SECTIONS_NAME = b'TESSections'

#: Shape-name prefixes of the cut sleeve FO3/FNV show under a Pip-Boy and the full sleeve it shows without one.
_PIPBOY_ON, _PIPBOY_OFF = b'pipboyon', b'pipboyoff'


def hide_pipboy_sleeves(data) -> int:
    """Set the hidden bit on every `PipBoyOn*` shape of a FO3/FNV model; the number hidden.

    See: docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves
    """
    if not is_fallout_source():
        return 0
    hidden = 0
    for root in filter(None, data.roots):
        for block in root.tree():
            if isinstance(block, NifFormat.NiGeometry) and bytes(block.name).lower().startswith(_PIPBOY_ON):
                block.flags = int(block.flags) | NIF_FLAG_HIDDEN
                hidden += 1
    return hidden


def forearm_pipboy_sleeves(data) -> int:
    """Put every `PipBoyOff*` shape of a FO3/FNV model in the forearm partition (34); the number moved.

    Anything that wins slot 34 over the outfit (the Pip-Boy, a gauntlet) then hides the full sleeve.
    See: docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves
    """
    if not is_fallout_source():
        return 0
    moved = 0
    for root in filter(None, data.roots):
        for block in root.tree():
            skin = getattr(block, 'skin_instance', None)
            if (isinstance(skin, NifFormat.BSDismemberSkinInstance)
                    and bytes(block.name).lower().startswith(_PIPBOY_OFF)):
                for part in skin.partitions:
                    part.body_part = SBP_34_FOREARMS
                moved += 1
    return moved


def _cap_triangle_share(skin) -> float:
    """Fraction of a dismember skin's triangles that lie in cap partitions."""
    parts = [int(p.body_part) for p in skin.partitions]
    blocks = (list(skin.skin_partition.skin_partition_blocks)
              if skin.skin_partition is not None else [])
    if len(blocks) != len(parts):
        return sum(bp in _CAP_RANGE for bp in parts) / len(parts) if parts else 0.0
    total = sum(int(b.num_triangles) for b in blocks)
    caps = sum(int(b.num_triangles) for bp, b in zip(parts, blocks)
               if bp in _CAP_RANGE)
    return caps / total if total else 0.0


def is_cap_skin(skin) -> bool:
    """Whether a skin is a gore cap: at least half its triangles sit in cap partitions."""
    return isinstance(skin, NifFormat.BSDismemberSkinInstance) and _cap_triangle_share(skin) >= 0.5


def authored_cap_partitions(skin):
    """A FO3/FNV gore-cap shape's authored (triangles, body parts), kept through a partition rebuild; else None.

    The runtime reveals one cap partition by its FO3 number when that limb comes off.
    See: docs/commentary/asset_convert_falloutnv.md#dismemberment-gore-caps
    """
    if (not is_fallout_source() or not isinstance(skin, NifFormat.BSDismemberSkinInstance)
            or skin.skin_partition is None or _cap_triangle_share(skin) < 0.5):
        return None
    return skin.get_dismember_partitions()


def hide_dismember_caps(data) -> int:
    """Set the hidden bit on every gore-cap shape; the number hidden.

    A shape is a cap when at least half its triangles sit in cap partitions.
    See: docs/commentary/asset_convert_falloutnv.md#dismemberment-gore-caps
    """
    hidden = 0
    for root in data.roots:
        if root is None:
            continue
        for block in root.tree():
            skin = getattr(block, 'skin_instance', None)
            if not isinstance(skin, NifFormat.BSDismemberSkinInstance):
                continue
            if _cap_triangle_share(skin) >= 0.5:
                block.flags = int(block.flags) | NIF_FLAG_HIDDEN
                hidden += 1
    return hidden


def authored_sections(data) -> dict:
    """{id of a FO3/FNV dismember skin: (the skin, {its triangle's points: body section})}, gore caps left out.

    Taken before the rebuild gives every partition one Skyrim slot; `write_sections` puts it back on the shape.
    See: docs/commentary/asset_convert_falloutnv.md#cutting-the-mesh
    """
    found = {}
    if not is_fallout_source():
        return found
    for root in filter(None, data.roots):
        for block in root.tree():
            skin = getattr(block, 'skin_instance', None)
            if (isinstance(skin, NifFormat.BSDismemberSkinInstance) and skin.skin_partition is not None
                    and not is_cap_skin(skin)):
                triangles, sections = skin.get_dismember_partitions()
                found[id(skin)] = (skin, {frozenset(t): int(s) for t, s in zip(triangles, sections)})
    return found


def write_sections(data, found: dict) -> int:
    """Put the sections `authored_sections` took on each shape that still has its skin; the shapes written.

    Runs of `section << 16 | triangles` in the order the finished partitions list the triangles.
    See: docs/commentary/asset_convert_falloutnv.md#cutting-the-mesh
    """
    written = 0
    for root in filter(None, data.roots):
        for block in list(root.tree()) if found else ():
            _, sections = found.get(id(getattr(block, 'skin_instance', None)), (None, None))
            order = sections and _section_order(block.skin_instance.skin_partition, sections)
            if not order:
                continue
            runs = [section << 16 | len(list(run)) for section, run in groupby(order)]
            extra = NifFormat.NiIntegersExtraData()
            extra.name = SECTIONS_NAME
            extra.num_integers = len(runs)
            extra.data.update_size()
            for i, run in enumerate(runs):
                extra.data[i] = run
            block.add_extra_data(extra)
            written += 1
    return written


def _section_order(partition, sections: dict) -> list:
    """The section of each triangle of `partition` in turn; a triangle the source lacks takes its points' commonest."""
    of_point = {}
    for points, section in sections.items():
        for point in points:
            of_point.setdefault(point, Counter())[section] += 1
    order = []
    for part in partition.skin_partition_blocks if partition is not None else ():
        for triangle in part.get_mapped_triangles():
            section = sections.get(frozenset(triangle))
            if section is None:
                votes = sum((of_point.get(point, Counter()) for point in triangle), Counter())
                if not votes:
                    return []
                section = votes.most_common(1)[0][0]
            order.append(section)
    return order
