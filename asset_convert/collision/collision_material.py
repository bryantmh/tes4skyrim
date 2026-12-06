"""Oblivion and Fallout havok material enums -> Skyrim CRC material values.

Split out of collision.py.  Oblivion and FO3/FNV store a material as a small
enum index; Skyrim stores a CRC of the material's name.  A source index (TES4
<= 31, Fallout < 128) is converted and anything larger is already a Skyrim
CRC, which makes the conversion idempotent -- safe to call on a partially
converted tree.
See: docs/commentary/asset_convert_falloutnv.md#materials--128-values-32-bases
"""

from asset_convert.collision.collision_falloutnv import is_fallout_source

OB_TO_SK_MATERIAL = {
    0:  3741512247,  # Stone            → SKY_HAV_MAT_STONE
    1:  3839073443,  # Cloth            → SKY_HAV_MAT_CLOTH
    2:  3106094762,  # Dirt             → SKY_HAV_MAT_DIRT
    3:  3739830338,  # Glass            → SKY_HAV_MAT_GLASS
    4:  1848600814,  # Grass            → SKY_HAV_MAT_GRASS
    5:  1288358971,  # Metal            → SKY_HAV_MAT_SOLID_METAL
    6:  2974920155,  # Organic          → SKY_HAV_MAT_ORGANIC
    7:  591247106,   # Skin             → SKY_HAV_MAT_SKIN
    8:  1024582599,  # Water            → SKY_HAV_MAT_WATER
    9:  500811281,   # Wood             → SKY_HAV_MAT_WOOD
    10: 1570821952,  # Heavy Stone      → SKY_HAV_MAT_HEAVY_STONE
    11: 2229413539,  # Heavy Metal      → SKY_HAV_MAT_HEAVY_METAL
    12: 3070783559,  # Heavy Wood       → SKY_HAV_MAT_HEAVY_WOOD
    13: 3074114406,  # Chain            → SKY_HAV_MAT_MATERIAL_CHAIN
    14: 398949039,   # Snow             → SKY_HAV_MAT_SNOW
    15: 899511101,   # Stone Stairs     → SKY_HAV_MAT_STAIRS_STONE
    16: 1461712277,  # Cloth Stairs     → SKY_HAV_MAT_STAIRS_WOOD (carpeted)
    17: 899511101,   # Dirt Stairs      → SKY_HAV_MAT_STAIRS_STONE
    18: 880200008,   # Glass Stairs     → SKY_HAV_MAT_STAIRS_GLASS
    19: 899511101,   # Grass Stairs     → SKY_HAV_MAT_STAIRS_STONE
    20: 899511101,   # Metal Stairs     → SKY_HAV_MAT_STAIRS_STONE (no metal stairs)
    21: 1461712277,  # Organic Stairs   → SKY_HAV_MAT_STAIRS_WOOD
    22: 1461712277,  # Skin Stairs      → SKY_HAV_MAT_STAIRS_WOOD
    23: 899511101,   # Water Stairs     → SKY_HAV_MAT_STAIRS_STONE
    24: 1461712277,  # Wood Stairs      → SKY_HAV_MAT_STAIRS_WOOD
    25: 899511101,   # Heavy Stone Strs → SKY_HAV_MAT_STAIRS_STONE
    26: 899511101,   # Heavy Metal Strs → SKY_HAV_MAT_STAIRS_STONE
    27: 1461712277,  # Heavy Wood Strs  → SKY_HAV_MAT_STAIRS_WOOD
    28: 899511101,   # Chain Stairs     → SKY_HAV_MAT_STAIRS_STONE
    29: 1560365355,  # Snow Stairs      → SKY_HAV_MAT_STAIRS_SNOW
    30: 1288358971,  # Elevator         → SKY_HAV_MAT_SOLID_METAL
    31: 2974920155,  # Rubber           → SKY_HAV_MAT_ORGANIC
}

#: Skyrim plain material -> its stairs variant: TES4's paired enums (i, i + 15), and broken stone.
STAIRS_OF = {**{OB_TO_SK_MATERIAL[i]: OB_TO_SK_MATERIAL[i + 15] for i in range(15)}, 131151687: 2892392795}

#: SKY_HAV_MAT_STAIRS_STONE, the stairs variant of a plain material with no stairs pair.
_STAIRS_STONE = 899511101

#: FO3/FNV plain materials 14-31 (nif.xml Fallout3HavokMaterial); 0-13 mean what TES4's do.
_FO_PLAIN = {
    14: 3589100606,  # Bottlecap        → SKY_HAV_MAT_MATERIAL_COIN
    15: 1288358971,  # Elevator         → SKY_HAV_MAT_SOLID_METAL
    16: 1288358971,  # Hollow Metal     → SKY_HAV_MAT_SOLID_METAL
    17: 1288358971,  # Sheet Metal      → SKY_HAV_MAT_SOLID_METAL
    18: 2168343821,  # Sand             → SKY_HAV_MAT_SAND
    19: 131151687,   # Broken Concrete  → SKY_HAV_MAT_BROKEN_STONE
    20: 2229413539,  # Vehicle Body     → SKY_HAV_MAT_HEAVY_METAL
    21: 1288358971,  # Vehicle Solid    → SKY_HAV_MAT_SOLID_METAL
    22: 1288358971,  # Vehicle Hollow   → SKY_HAV_MAT_SOLID_METAL
    23: 732141076,   # Barrel           → SKY_HAV_MAT_BARREL
    24: 493553910,   # Bottle           → SKY_HAV_MAT_BOTTLE
    25: 1288358971,  # Soda Can         → SKY_HAV_MAT_SOLID_METAL
    26: 1288358971,  # Pistol           → SKY_HAV_MAT_SOLID_METAL
    27: 1288358971,  # Rifle            → SKY_HAV_MAT_SOLID_METAL
    28: 1288358971,  # Shopping Cart    → SKY_HAV_MAT_SOLID_METAL
    29: 1288358971,  # Lunchbox         → SKY_HAV_MAT_SOLID_METAL
    30: 2974920155,  # Baby Rattle      → SKY_HAV_MAT_ORGANIC
    31: 2974920155,  # Rubber Ball      → SKY_HAV_MAT_ORGANIC
}


def skyrim_material(value: int) -> int:
    """The Skyrim CRC of a source material value; a value already a CRC is returned as is.

    FO3/FNV: the low five bits name the material, +32 marks a platform, +64 stairs.
    See: docs/commentary/asset_convert_falloutnv.md#materials--128-values-32-bases
    """
    if is_fallout_source() and 0 <= value < 128:
        plain = _FO_PLAIN.get(value & 31) or OB_TO_SK_MATERIAL[value & 31]
        return STAIRS_OF.get(plain, _STAIRS_STONE) if value & 64 else plain
    if 0 <= value <= 31:
        return OB_TO_SK_MATERIAL[value]
    return value


def set_havok_material(hm, value):
    """Write `value` raw into every material item of a HavokMaterial.

    See: docs/commentary/asset_convert_collision.md#havok-material-crc
    """
    for it in getattr(hm, '_items', []):
        if it.__class__.__name__.endswith('HavokMaterial'):
            it._value = int(value)


def get_havok_material(hm):
    """Return the raw material int stored in a HavokMaterial struct."""
    for it in getattr(hm, '_items', []):
        if it.__class__.__name__.endswith('HavokMaterial'):
            return int(it.get_value())
    return 0


def convert_materials(shape, _seen=None):
    """Recursively map Oblivion / Fallout material enums to Skyrim CRC values.

    Idempotent: a value that is already a CRC is left alone.
    See: docs/commentary/asset_convert_collision.md#havok-material-crc
    """
    if shape is None:
        return
    if _seen is None:
        _seen = set()
    if id(shape) in _seen:
        return
    _seen.add(id(shape))

    hm = getattr(shape, 'material', None)
    if hm is not None and hasattr(hm, '_items'):
        set_havok_material(hm, skyrim_material(get_havok_material(hm)))

    for attr in ('shape',):
        convert_materials(getattr(shape, attr, None), _seen)
    for list_attr in ('sub_shapes',):
        subs = getattr(shape, list_attr, None)
        if subs is not None:
            for s in subs:
                convert_materials(s, _seen)
    data = getattr(shape, 'data', None)
    if data is not None:
        subs = getattr(data, 'sub_shapes', None)
        if subs is not None:
            for s in subs:
                convert_materials(s, _seen)
