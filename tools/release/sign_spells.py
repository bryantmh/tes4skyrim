"""The shared birthsigns' spells in LegacyRuntime.esp, for a load order without the game the signs come from.

A sign's spell belongs to that game's plugin; the runtime gives this copy when the plugin is not loaded.

See: docs/commentary/morrowind_runtime.md#sign-spell-copies
"""
from core.chargen_source import shared_plan
from script_convert.chargen_plan import chargen_records
from script_convert.message_menus import table_field
from tes5_import.base.text_reader import get_formid_index_offset, set_formid_index_offset
from tes5_import.base.writer import PluginWriter
from tes5_import.dialogue.morrowind_teleport import teleport_lines
from tes5_import.record_types import magic, magic_art
from tes5_import.record_types.equipment import convert_SPEL
from tes5_import.record_types.magic_morrowind import effect_form_rows, is_morrowind_effect, register_effect_perks
from tes5_import.record_types.magic_variants import build_av_variants

PLUGIN, MASTERS = 'LegacyRuntime.esp', ['Skyrim.esm']

#: An effect's own light and shaders, records of its game's plugin.
_ART = ('DATA.Light', 'DATA.EffectShader', 'DATA.EnchantEffect')


def _named(records: list) -> dict:
    """{a sign row's id for the spell: its SPEL}: `Owner.esm@FormID`, and the lowercase EditorID a TES3 spell has."""
    found = {}
    for rec in records:
        fid, masters = int(rec['FormID'], 16), rec['_masters']
        owner = masters[fid >> 24] if fid >> 24 < len(masters) else rec['_plugin']
        found[f'{owner}@{fid & 0xFFFFFF:08X}'.lower()] = found[rec.get('EditorID', '').lower()] = rec
    return found


def _own(writer, site: str, rec: dict) -> dict:
    """`rec` without its game's art, under an id of LegacyRuntime.esp's: a function of its EditorID alone."""
    return {**{key: value for key, value in rec.items() if key not in _ART}, 'FormID': f"{writer.derive_formid(site, rec['EditorID']) & 0xFFFFFF:08X}"}


def _codes(rec: dict) -> set:
    """The effect codes a SPEL uses."""
    return {value for key, value in rec.items() if key.startswith('Effect[') and key.endswith('.EFID')}


def _effect_lines(effects: list) -> list:
    """The `index=plugin|FormID|name` rows `teleport_lines` picks the runtime's own effects from."""
    return [f"{rec['MorrowindEffectIndex']}={PLUGIN}|{magic.code_to_fid[rec['EditorID']]:08X}|{rec['EditorID']}"
            for rec in effects if is_morrowind_effect(rec)]


def sign_spells(export_root, chosen=None) -> tuple:
    """({record type: packed records}, the shared table's rows) for every shared sign's spells."""
    _source, plan, home = shared_plan(export_root, chosen)
    before = get_formid_index_offset()
    set_formid_index_offset(len(MASTERS))
    try:
        return _converted(plan, *home)
    finally:
        set_formid_index_offset(before)


def _converted(plan: dict, folder: str, plugin: str) -> tuple:
    """`sign_spells` for a plan read from `folder`, with the FormID offset of a plugin whose only master is Skyrim.esm."""
    records = chargen_records(folder, plugin, ('SPEL', 'MGEF'))
    named = _named(records['SPEL'])
    writer = PluginWriter(masters=MASTERS, is_esm=False)
    ids = sorted({spell for row in plan['birthsign']['rows'] for spell in row['ids'] if spell.lower() in named})
    spells = {spell: _own(writer, 'SIGN_SPEL', named[spell.lower()]) for spell in ids}
    used = set().union(*map(_codes, spells.values())) if spells else set()
    effects = [_own(writer, 'SIGN_MGEF', rec) for rec in records['MGEF'] if rec.get('EditorID') in used]
    magic.register_mgef_formids(effects)
    magic.settle_family_keywords([], None)
    magic.set_assoc_item_index({}, {})
    magic_art.begin(None, '', [])
    forms = []
    if any(map(is_morrowind_effect, effects)):
        register_effect_perks(writer)
        forms = effect_form_rows(PLUGIN, MASTERS)
    build_av_variants(effects, list(spells.values()), writer)
    for sig, convert, rows in (('SPEL', convert_SPEL, spells.values()), ('MGEF', magic.convert_MGEF, effects)):
        for rec in rows:
            writer.add_record(sig, convert(rec, writer))
    lines = [f"signspell.{table_field(spell)}={PLUGIN}|{int(rec['FormID'], 16) | 0x01000000:08X}"
             for spell, rec in spells.items()]
    lines += ['signeffect.' + row for row in teleport_lines(_effect_lines(effects), PLUGIN, len(MASTERS))]
    lines += ['signform.' + row for row in forms]
    return {sig: b''.join(writer.records_of(sig)) for sig in ('KYWD', 'MGEF', 'SPEL', 'PERK', 'FACT')}, lines
