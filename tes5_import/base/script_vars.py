"""The names of the script variables a source condition reads by index.

See: docs/commentary/tes5_import_conditions.md#script-variable-names
"""

from .master_export import indexed
from .text_reader import get_int, get_str, raw_fid

#: Every base record type a source game lets a script attach to.
SCRIPTABLE_BASE_SIGS = (
    'ACTI', 'ALCH', 'APPA', 'ARMO', 'BOOK', 'CLOT', 'CONT', 'CREA', 'DOOR',
    'FLOR', 'FURN', 'INGR', 'KEYM', 'LIGH', 'LVLC', 'MISC', 'NPC_', 'QUST',
    'SGST', 'SLGM', 'TACT', 'TERM', 'WEAP',
)


def _linked(by_type: dict, masters, sig: str, field: str):
    """(FormID, the FormIDs `field` may name) of the masters' `sig` records, then the plugin's own, as this plugin numbers them."""
    for key, rec in masters.of((sig,)):
        yield int(key, 16), masters.linked(key, rec, field)
    for rec in by_type.get(sig, ()):
        yield raw_fid(rec, 'FormID'), (raw_fid(rec, field),)


def _script_tables(by_type: dict, masters) -> dict:
    """{script FormID: {variable index: name}}."""
    records = [(int(key, 16), rec) for key, rec in masters.of(('SCPT',))]
    records += [(raw_fid(rec, 'FormID'), rec) for rec in by_type.get('SCPT', ())]
    tables = {}
    for fid, rec in records:
        named = {get_int(rec, f'Variable[{i}].Index'): get_str(rec, f'Variable[{i}].Name')
                 for i in range(get_int(rec, 'VariableCount'))}
        table = {index: name for index, name in named.items() if name}
        if table:
            tables[fid] = table
    return tables


def build_script_var_map(by_type: dict, master_export: dict = None) -> dict:
    """{FormID of a quest, a scripted base or a reference to one: {variable index: name}}.

    Keys are whole FormIDs as this plugin's conditions write them: two plugins of one load order share low ids. The
    masters come first, so that the plugin's own record of an id wins.
    See: docs/commentary/tes5_import_conditions.md#script-variable-names
    """
    masters = indexed(master_export)
    scripts = _script_tables(by_type, masters)
    out = {}
    for sigs, field, tables in ((SCRIPTABLE_BASE_SIGS, 'SCRI', scripts), (('REFR', 'ACHR', 'ACRE'), 'NAME', out)):
        for sig in sigs:
            for fid, links in _linked(by_type, masters, sig, field):
                table = next((tables[link] for link in links if link in tables), None)
                if table:
                    out[fid] = table
    return out
