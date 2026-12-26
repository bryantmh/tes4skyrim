"""FO3/FNV biped bits as the converter reads them: body parts and gender.

FO3/FNV shares only bits 0-2 with Oblivion's BMDT, so reading its flags
through the Oblivion table turns a glove into a lower-body piece, a backpack
into a ring and an earring into a shield.  The table below mirrors the
importer's FNV_BIPED_SLOT_MAP: each body part is that slot number, and head
gear takes the converter's hair partition 131.

See: docs/commentary/tes4_export_falloutnv.md#fnv-biped-slots
"""

from asset_convert.collision.collision_falloutnv import is_fallout_source

#: FO3/FNV BMDT bit -> Skyrim body part; head-ward entries first so they win.
FNV_BIPED_BIT_BODY_PART = [
    (0, 131), (1, 131), (10, 131),
    (9, 42), (11, 42), (14, 44),
    (12, 43), (13, 43), (16, 43),
    (2, 32),
    (3, 33), (4, 59),
    (6, 34),
    (7, 46),
    (8, 35), (15, 35),
    (17, 47), (18, 48), (19, 54),
]


#: BMDT bit of an amulet; Morrowind's hangs on Skyrim's necklace, which has a mesh per weight.
_AMULET_BIT = 1 << 8

#: BMDT bits the weight slider applies to: Oblivion's body, hands, feet; FO3/FNV's body, hands, Pip-Boy.
_SLIDER_BITS = {False: 0b111100, True: 0b1011100}


def uses_weight_slider(rec: dict) -> bool:
    """Whether a wearable record's worn meshes take `_0`/`_1` weight variants.

    FO3/FNV armor carries `DNAM.DR`, which no TES3/TES4 record has; its bit 5 is the weapon, 6 the Pip-Boy. Redguard's
    clothes say it outright (`Skyrim.WeightSlider`), jewelry and hats included.
    See: docs/commentary/asset_convert_armor.md#weight-slider-variants
    """
    try:
        flags = int(rec.get('BMDT.BipedFlags', '0') or 0)
    except ValueError:
        return False
    if 'Skyrim.WeightSlider' in rec:
        return True
    morrowind = 'MorrowindWearableType' in rec
    return bool(flags & (_SLIDER_BITS['DNAM.DR' in rec] | _AMULET_BIT * morrowind))


#: What the EditorID of a Fallout child's outfit starts with.
_KID = 'KID'


def with_childrens(wearables) -> list:
    """[(record, whether only children wear it)]: named a KID's, or sharing the men's mesh of one that is (the player's
    child outfit in Tranquility Lane).

    See: docs/commentary/asset_convert_falloutnv.md#childrens-clothes
    """
    wearables = list(wearables)
    model = lambda rec: rec.get('Male.BipedModel.MODL', '').lower()
    kids = {model(rec) for rec in wearables if rec.get('EditorID', '').startswith(_KID)} - {''}
    return [(rec, model(rec) in kids) for rec in wearables]


#: FO3/FNV RACE DATA flag bit 0: playable.
_RACE_PLAYABLE = 1


def _body_model(rec: dict, key: str) -> str:
    """A RACE's body part 0 model; the export writes the face (NAM0) and body (NAM1) parts under one key, body last."""
    value = rec.get(key) or ''
    return (value[-1] if isinstance(value, list) else value).strip()


def cap_bodies(races) -> tuple:
    """(male, female) upper body of the first playable FO3/FNV race, the gore caps a capless body borrows; else ('', '').

    See: docs/commentary/asset_convert_falloutnv.md#borrowed-gore-caps
    """
    for rec in races:
        flags = rec.get('DATA.Flags') or '0'
        if int(flags[-1] if isinstance(flags, list) else flags) & _RACE_PLAYABLE:
            return _body_model(rec, 'MalePart[0].Model'), _body_model(rec, 'FemalePart[0].Model')
    return '', ''


def biped_bit_body_parts(oblivion_table: list) -> list:
    """The source game's (biped bit, body part) table."""
    return FNV_BIPED_BIT_BODY_PART if is_fallout_source() else oblivion_table


def shield_flags(biped_flags: int) -> bool:
    """Oblivion bit 13 is Shield; FO3/FNV has no shield slot (13 is Earrings)."""
    return bool(biped_flags & (1 << 13)) and not is_fallout_source()
