"""FO3/FNV actor templates: resolving TPLT so a spawn stub knows what it is.

FO3/FNV actors inherit by category. A spawn stub owns nothing but a TPLT and
the ACBS Template Flags naming the categories it takes from that template, so
its model, name, AI data and stats all live one or more links away. Nothing
here writes TPLT into the output, so an unflattened category is lost outright.

Also holds the AIDT combat tiers, which FO3/FNV stores in the same enums TES5
uses and Oblivion stores as 0-100 scalars.

See: docs/commentary/tes5_import_falloutnv_actors.md
"""

from ..base.text_reader import get_formid, get_int, get_str

#: Template Flags bits, and the field each hides (wbDefinitionsFNV.pas:6830).
_USE_TRAITS = 1 << 0
_USE_STATS = 1 << 1
_USE_FACTIONS = 1 << 2
_USE_EFFECTS = 1 << 3
_USE_AI_DATA = 1 << 4
_USE_PACKAGES = 1 << 5
_USE_MODEL = 1 << 6
_USE_BASE_DATA = 1 << 7
_USE_INVENTORY = 1 << 8
_USE_SCRIPT = 1 << 9

#: A template chain longer than this is a cycle; FNV's deepest is 3.
_MAX_DEPTH = 8

#: Inherited with Model/Animation, and read by the creature race builder.
_MODEL_KEYS = ('Model.MODL', 'Model.MODB', 'Model.MODT', 'HNAM.Hair',
               'LNAM.HairLength', 'ENAM.Eyes', 'HCLR.R', 'HCLR.G', 'HCLR.B',
               'FGGS', 'FGGA', 'FGTS', 'NIFT.Size', 'PNAM.BodyPartData', 'CSCR.InheritSound')

#: Inherited with AI Data; Aggression and Confidence drive the combat tiers.
_AIDT_KEYS = ('AIDT.Aggression', 'AIDT.Confidence', 'AIDT.EnergyLevel',
              'AIDT.Responsibility', 'AIDT.Mood', 'AIDT.Services',
              'AIDT.Teaches', 'AIDT.MaxTraining', 'AIDT.Assistance',
              'AIDT.AggroRadiusBehavior', 'AIDT.AggroRadius',
              'ACBS.BarterGold')

#: Inherited with Traits: race, voice, class and the rest of an actor's identity.
_TRAIT_KEYS = ('RNAM.Race', 'VTCK.Voice', 'CNAM.Class', 'ZNAM.CombatStyle',
               'INAM.DeathItem', 'ACBS.Karma', 'ACBS.Disposition',
               'RNAM.AttackReach', 'DATA.CreatureType')

#: Inherited with Stats: level, the ACBS scaling band and the DATA attributes.
_STAT_KEYS = ('ACBS.Level', 'ACBS.CalcMin', 'ACBS.CalcMax', 'ACBS.Fatigue',
              'ACBS.SpeedMultiplier', 'DATA.Health', 'DATA.BaseHealth', 'DATA.AttackDamage',
              'DATA.Strength', 'DATA.Perception', 'DATA.Endurance',
              'DATA.Charisma', 'DATA.Intelligence', 'DATA.Agility',
              'DATA.Luck', 'BNAM.BaseScale', 'TNAM.TurningSpeed', 'WNAM.FootWeight')

#: Scalar categories: a Template Flags bit and the keys it carries verbatim.
_CATEGORIES = ((_USE_MODEL, _MODEL_KEYS),
               (_USE_AI_DATA, _AIDT_KEYS),
               (_USE_TRAITS, _TRAIT_KEYS),
               (_USE_STATS, _STAT_KEYS),
               (_USE_BASE_DATA, ('FULL',)),
               (_USE_SCRIPT, ('SCRI',)))

#: Counted-array categories: bit, count key, and its per-entry key templates.
_ARRAY_CATEGORIES = (
    (_USE_INVENTORY, 'ItemCount', ('Item[%d].FormID', 'Item[%d].Count')),
    (_USE_FACTIONS, 'FactionCount', ('Faction[%d].FormID', 'Faction[%d].Rank')),
    (_USE_PACKAGES, 'AIPackageCount', ('AIPackage[%d]',)),
    (_USE_EFFECTS, 'SpellCount', ('Spell[%d]',)),
    (_USE_MODEL, 'KFFZCount', ('KFFZ[%d]',)),
    (_USE_MODEL, 'NIFZCount', ('NIFZ[%d]',)),
    (_USE_MODEL, 'SoundTypeCount', ('SoundType[%d].Type',
                                     'SoundType[%d].Sound',
                                     'SoundType[%d].Sound.Chance')),
)

#: Every Template Flags bit read here.
_ALL_CATEGORIES = (_USE_TRAITS, _USE_STATS, _USE_FACTIONS, _USE_EFFECTS, _USE_AI_DATA, _USE_PACKAGES, _USE_MODEL,
                   _USE_BASE_DATA, _USE_INVENTORY, _USE_SCRIPT)

#: The `ACBS.Flags` bits each category carries (`CopyFromTemplateForm` @fnv 0x005fb450 and 0x00604ba0).
_ACBS_FLAG_MASKS = {'CREA': ((_USE_BASE_DATA, 0x1070220A), (_USE_MODEL, 0x4B8F8071), (_USE_STATS, 0x80)),
                    'NPC_': ((_USE_BASE_DATA, 0x1060A20A), (_USE_TRAITS, 0x01), (_USE_STATS, 0x90))}


#: Highest legal TES5 tier: wbAggressionEnum is 0-3, wbConfidenceEnum 0-4, wbAssistanceEnum 0-2.
_MAX_AGGRESSION, _MAX_CONFIDENCE, _MAX_ASSISTANCE = 3, 4, 2


def aidt_tiers(rec: dict) -> tuple:
    """FO3/FNV (Aggression, Confidence) as TES5 tiers, clamped to their enums.

    See: docs/commentary/tes5_import_falloutnv_actors.md#aggression-is-already-a-tier
    """
    return (min(get_int(rec, 'AIDT.Aggression'), _MAX_AGGRESSION),
            min(get_int(rec, 'AIDT.Confidence'), _MAX_CONFIDENCE))


def assistance(rec: dict) -> int:
    """FO3/FNV Assistance (helps nobody, allies, friends and allies), the TES5 enum.

    See: docs/commentary/tes5_import_falloutnv_actors.md#assistance
    """
    return max(0, min(get_int(rec, 'AIDT.Assistance'), _MAX_ASSISTANCE))


def aggro_radius(rec: dict) -> tuple:
    """(Aggro Radius Behavior, radius) for TES5 AIDT, one radius for all three.

    See: docs/commentary/tes5_import_falloutnv_actors.md#aggro-radius
    """
    if not get_int(rec, 'AIDT.AggroRadiusBehavior'):
        return 0, 0
    return 1, max(get_int(rec, 'AIDT.AggroRadius'), 0)


#: FO3/FNV fAVDNPCHealthEnduranceMult and fAVDNPCHealthLevelMult (both games: 5.0).
_HEALTH_PER_ENDURANCE = 5
_HEALTH_PER_LEVEL = 5

#: ACBS PC Level Mult: Level is then a multiplier of the player's.
_PC_LEVEL_MULT = 0x80


def npc_health(rec: dict) -> int:
    """A FO3/FNV NPC's hit points: Base Health + Endurance x 5 + (Level - 1) x 5.

    See: docs/commentary/tes5_import_falloutnv_actors.md#npc-health
    """
    level = 1 if get_int(rec, 'ACBS.Flags') & _PC_LEVEL_MULT else get_int(rec, 'ACBS.Level', 1)
    return (get_int(rec, 'DATA.BaseHealth', 50) + get_int(rec, 'DATA.Endurance') * _HEALTH_PER_ENDURANCE
            + max(level - 1, 0) * _HEALTH_PER_LEVEL)


#: The FormID fields a template chain follows.
TEMPLATE_KEYS = ('FormID', 'TPLT.Template', 'Entry[0].FormID')

#: Types a TPLT chain can pass through. FO3/FNV has LVLN as well as LVLC.
TEMPLATE_SIGS = ('CREA', 'NPC_', 'LVLC', 'LVLN')


def _index_actors(by_type: dict, master_export: dict) -> dict:
    """FormID -> record for every actor and leveled actor list in scope."""
    index = {}
    sources = [master_export.values()] if master_export else []
    sources.extend(by_type.get(sig, []) for sig in TEMPLATE_SIGS)
    for group in sources:
        for rec in group:
            if get_str(rec, 'Signature') in TEMPLATE_SIGS:
                index[get_formid(rec, 'FormID')] = rec
    return index


def _owner(rec: dict, index: dict, bit: int):
    """The actor whose category `bit` ``rec`` shows in game, or None when the chain breaks off.

    An actor that claims `bit` never shows its own values, so the walk goes on to the first that does not. A
    leveled list stands for its FIRST entry, the same one for every category, so a stub never mixes two creatures.

    See: docs/commentary/tes5_import_falloutnv_actors.md#a-claimed-category-is-never-the-stubs
    """
    node = rec
    for _depth in range(_MAX_DEPTH):
        nxt = get_formid(node, 'Entry[0].FormID')
        if get_str(node, 'Signature') in ('CREA', 'NPC_'):
            nxt = get_formid(node, 'TPLT.Template') if get_int(node, 'ACBS.TemplateFlags') & bit else 0
            if not nxt:
                return node
        if nxt not in index:
            return None
        node = index[nxt]
    return None


def _take_array(rec: dict, owner: dict, count_key: str, templates) -> None:
    """Replace one counted array of ``rec`` with the ``owner``'s, every entry of it."""
    for i in range(get_int(rec, count_key)):
        for tmpl in templates:
            rec.pop(tmpl % i, None)
    count = get_int(owner, count_key)
    _take_keys(rec, owner, [tmpl % i for i in range(count) for tmpl in templates])
    rec[count_key] = str(count)


def _take_keys(rec: dict, owner: dict, keys) -> None:
    """Give ``rec`` the ``owner``'s value of each key, and none where the owner has none."""
    for key in keys:
        if key in owner:
            rec[key] = owner[key]
        else:
            rec.pop(key, None)


def _flatten_one(rec: dict, index: dict) -> bool:
    """Replace every category ``rec``'s flags claim with its owner's, `ACBS.Flags` bits included.

    See: docs/commentary/tes5_import_falloutnv_actors.md#a-claimed-category-is-never-the-stubs
    """
    claimed = get_int(rec, 'ACBS.TemplateFlags')
    flag_masks = _ACBS_FLAG_MASKS[get_str(rec, 'Signature')]
    owners = {bit: owner for bit in _ALL_CATEGORIES if claimed & bit
              and (owner := _owner(rec, index, bit)) is not None and owner is not rec}
    for bit, keys in _CATEGORIES:
        if bit in owners:
            _take_keys(rec, owners[bit], keys)
    if _USE_MODEL in owners:
        _take_keys(rec, owners[_USE_MODEL], [key for key in {**rec, **owners[_USE_MODEL]} if key.startswith('HeadPart[')])
    for bit, count_key, templates in _ARRAY_CATEGORIES:
        if bit in owners:
            _take_array(rec, owners[bit], count_key, templates)
    for bit, mask in flag_masks:
        if bit in owners:
            own = get_int(rec, 'ACBS.Flags') & ~mask
            rec['ACBS.Flags'] = str(own | get_int(owners[bit], 'ACBS.Flags') & mask)
    return bool(owners)


def borrows_face(rec: dict) -> bool:
    """Whether an actor's face is its template's: one more copy of a face, never a face of its own."""
    return bool(get_int(rec, 'ACBS.TemplateFlags') & _USE_MODEL and get_formid(rec, 'TPLT.Template'))


def flatten_actor_templates(by_type: dict, master_export: dict = None) -> int:
    """Give each FO3/FNV stub the categories it takes from its template.

    Mutates the record dicts in ``by_type``, so it must run before the creature
    race builder and any actor conversion. Returns the number flattened.
    """
    index = _index_actors(by_type, master_export)
    flattened = 0
    for sig in ('CREA', 'NPC_'):
        for rec in by_type.get(sig, []):
            flattened += _flatten_one(rec, index)
    return flattened
