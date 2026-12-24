"""The sidecar LegacyRuntime's spellmaking window reads, and the effect records only a custom spell can need.

`<plugin>.spellmaking.json` lists each magic effect the source game lets a player put in a spell, with the MGEF
for every range and, for an effect on an attribute or skill, for every one of those. Effects the game keeps out
of spellmaking are listed too, so the window never offers them.

See: docs/commentary/tes_runtime_spellmaking.md#sidecar
"""

import os

from ..base.owned_records import MGEF_FAMILY_KEYWORDS
from ..base.text_reader import get_float, get_formid, get_str
from . import magic
from .bodypart_falloutnv import form_ref
from .equipment import slot_mgef
from .equipment_falloutnv import write_runtime_sidecar
from .magic_values import fixed_amount
from .magic_variants import ATTRIBUTE_NAMES, SKILL_NAMES
from .self_half import family_keyword

#: TES4 effect flag -> the range it allows.
_RANGES = ((magic.T4_SELF, 'Self'), (magic.T4_TOUCH, 'Touch'), (magic.T4_TARGET, 'Target'))

#: The casting type of every spell a player makes: Fire and Forget.
_CAST = 1


def _allowed(rec: dict) -> bool:
    """Whether the source game offers this effect when making a spell; a script effect has no script of its own."""
    return bool(magic.effect_flags(rec) & magic.T4_SPELLMAKING) and get_str(rec, 'EditorID') != 'SEFF'


def _stats_of(rec: dict) -> dict:
    """{TES4 actor value: name} an effect can target, {-1: ''} when it targets none."""
    if not magic.is_derived(get_str(rec, 'EditorID'), rec):
        return {-1: ''}
    return SKILL_NAMES if magic.effect_flags(rec) & magic.T4_USE_SKILL else ATTRIBUTE_NAMES


def spellmaking_stats(records: list) -> set:
    """Every (code, TES4 actor value) a custom spell can use, for `magic_variants.build_av_variants`."""
    return {(get_str(rec, 'EditorID'), stat) for rec in records if _allowed(rec) for stat in _stats_of(rec)
            if stat >= 0}


def _range_forms(code: str, stat: int, ranges: list, area: bool, writer, ref) -> dict:
    """{range: [MGEF, MGEF with its area burst]} for one effect on one attribute or skill."""
    forms = {}
    index = magic.morrowind_index(magic.source_record(magic.code_to_fid.get(code)) or {})
    game = {'Effect[0].MorrowindIndex': str(index)} if index >= 0 else {}
    for name in ranges:
        slots = [{**game, 'EffectCount': '1', 'Effect[0].EFID': code, 'Effect[0].Type': name, 'Effect[0].ActorValue': str(stat),
                  'Effect[0].Area': str(size)} for size in ((0, 10) if area and name == 'Target' else (0,))]
        found = [ref(slot_mgef(slot, 0, code, writer, 0, (_CAST, None))) for slot in slots]
        if found[0]:
            forms[name] = found
    return forms


def _row(rec: dict, writer, ref) -> dict:
    """One effect's entry: its name, cost, which numbers it takes, and its MGEFs by stat and range."""
    code, flags = get_str(rec, 'EditorID'), magic.effect_flags(rec)
    ranges = [name for bit, name in _RANGES if flags & bit]
    area = not flags & magic.T4_NO_AREA
    stats = [{'name': name, 'ranges': _range_forms(code, stat, ranges, area, writer, ref)}
             for stat, name in _stats_of(rec).items()]
    return {'name': get_str(rec, 'FULL'), 'base_cost': get_float(rec, 'DATA.BaseCost'),
            'magnitude': not flags & magic.T4_NO_MAGNITUDE, 'duration': not flags & magic.T4_NO_DURATION,
            'amount': fixed_amount(magic.source_effect(rec)), 'area': area, 'stats': [stat for stat in stats if stat['ranges']]}


def write_spellmaking_sidecar(records: list, writer, output_path: str, tes3: bool, fallout: bool) -> int:
    """Write `<plugin>.spellmaking.json` when the plugin defines magic effects. Files written."""
    plugin = os.path.basename(output_path)

    def ref(fid: int) -> str:
        """`fid` as the runtime resolves it."""
        return form_ref(fid, plugin, writer.masters)

    effects, closed = {}, []
    for rec in records:
        keyword = ref(MGEF_FAMILY_KEYWORDS.get(get_formid(rec, 'FormID'), 0))
        row = _row(rec, writer, ref) if keyword and not fallout and _allowed(rec) else None
        if row and row['stats']:
            effects[keyword] = {'key': get_str(rec, 'EditorID'), **row}
        elif keyword:
            closed.append(keyword)
    if not effects and not closed:
        return 0
    closed.append(ref(family_keyword(writer)))
    write_runtime_sidecar(os.path.dirname(output_path), plugin, 'spellmaking', {
        'rules': 'morrowind' if tes3 else 'oblivion', 'effects': effects, 'closed': closed})
    print(f'  Spellmaking: {len(effects)} effects offered, {len(closed)} kept out')
    return 1
