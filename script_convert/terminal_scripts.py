"""FO3/FNV terminal item scripts as a Papyrus script extending TES4_Terminal.

FalloutRuntime draws the terminal and decides what each pick does on its
screen; the script only runs an item's converted result script on the
terminal when the screen asks for it by number (TES4Pick). An item's number is
its position in terminal_plan.plan_items, the same number the importer writes
into the terminal's sidecar.

See: docs/commentary/tes_runtime_terminals.md#how-papyrus-and-the-dll-talk
"""

from script_convert.constants import script_prefix
from script_convert.converter import ScriptConverter
from script_convert.scro_refs import add_scro_ref, resolve_scro_aliases, scro_list
from script_convert.symbols import property_declarations
from script_convert.terminal_plan import plan_items

#: Names the parent script already declares.
_TAKEN = {'tes4password', 'tes4difficulty', 'tes4locked'}


def terminal_script_name(formid: str) -> str:
    """The TM_ script name of the terminal with source FormID `formid`."""
    return f'{script_prefix("_TM__")}{formid.upper()}'


def _convert_items(menus: list, xref) -> tuple:
    """(converter, {item number: body lines}) for the items that run a script."""
    conv, bodies = ScriptConverter(xref), {}
    for k, (rec, i) in enumerate(plan_items(menus)):
        source = rec.get(f'Item[{i}].Script') or ''
        if not source.strip():
            continue
        refs = scro_list(rec, f'Item[{i}].')
        for fid in refs:
            add_scro_ref(conv, fid, xref)
        conv.set_scro_aliases(resolve_scro_aliases(source, refs, xref))
        bodies[k] = conv.convert_fragment(source, 'ObjectReference')
    return conv, bodies


def _pick(numbers: list) -> list:
    """The TES4Pick override running item `item`'s script."""
    out = ['Function TES4Pick(Int item)']
    out += [f'  {"If" if n == 0 else "ElseIf"} item == {k}\n    TES4Item{k}()' for n, k in enumerate(numbers)]
    return out + (['  EndIf'] if numbers else []) + ['EndFunction', '']


def terminal_psc(menus: list, xref) -> str:
    """The Papyrus of one terminal's script; `menus` is terminal_plan.reachable_menus."""
    conv, bodies = _convert_items(menus, xref)
    out = [f'ScriptName {terminal_script_name(menus[0]["FormID"])} extends TES4_Terminal', '']
    out += property_declarations(dict(conv.sc.property_refs), set(_TAKEN)) + [''] + _pick(sorted(bodies))
    for k, body in sorted(bodies.items()):
        out += [f'Function TES4Item{k}()'] + body + ['EndFunction', '']
    return '\n'.join(out + conv.get_cell_family_helpers())


def terminal_property_refs(menus: list, xref) -> dict:
    """{property: Papyrus type} the terminal's script declares from its item scripts."""
    return dict(_convert_items(menus, xref)[0].sc.property_refs)
