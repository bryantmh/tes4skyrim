"""FO3/FNV package sections written as a Skyrim package's fragment script.

Which sections exist is `tes5_import.packages.scripts_falloutnv`, the contract
the importer's VMAD reads too; this writes the `TES4_PF__` script those name.
The script also carries the package's completion gate (latch global or armed
faction) and a force greet's exit hold, bound by the importer only where they apply.

See: docs/commentary/script_convert.md#package-fragments
"""

from script_convert.constants import script_prefix
from script_convert.converter import ScriptConverter
from script_convert.scro_refs import add_scro_ref, resolve_scro_aliases, scro_list
from script_convert.symbols import property_declarations
from tes5_import.packages.scripts_falloutnv import FRAGMENT_NAMES, folds_change, package_sections, section_source

#: Properties the importer binds when the package has them: latch global, armed faction, exit hold.
GATE_PROPERTIES = ('GlobalVariable Property TES4Latch Auto', 'Faction Property TES4Armed Auto',
                   'Bool Property TES4HoldExit Auto')

#: Lines a fragment adds after its section: OnBegin's exit hold, OnEnd's completion gate.
_TAILS = {
    'OnBegin': ['  If TES4HoldExit', '    TES4Polyfill.HoldExitUntilAnswered(akActor)', '  EndIf'],
    'OnEnd': ['  If TES4Latch', '    TES4Latch.SetValue(Math.Floor(Utility.GetCurrentGameTime()) + 1)', '  EndIf',
              '  If TES4Armed', '    akActor.RemoveFromFaction(TES4Armed)', '  EndIf',
              '  If TES4Latch || TES4Armed', '    TES4Polyfill.ReevaluateAfterEnd(akActor, Self)', '  EndIf'],
}


def package_fragment_name(formid: str) -> str:
    """The fragment script name of the package with source FormID `formid`."""
    return f'{script_prefix("_PF__")}{formid.upper()}'


def _section_body(conv, rec: dict, section: str, xref) -> list:
    """One section's converted lines, as a TopicInfo fragment whose subject is the package's actor."""
    if section not in dict(package_sections(rec)):
        return []
    source = section_source(rec, section, xref.formid_to_edid)
    refs = scro_list(rec, f'{section}.')
    if section == 'OnEnd' and folds_change(rec):
        refs += scro_list(rec, 'OnChange.')
    for fid in refs:
        add_scro_ref(conv, fid, xref)
    conv.set_scro_aliases(resolve_scro_aliases(source, refs, xref))
    return conv.convert_fragment(source, 'TopicInfo')


def _convert_package(rec: dict, xref) -> tuple:
    """(converter, fragment function lines): one function per section, each with its tail."""
    conv = ScriptConverter(xref)
    bodies = []
    for section, name in FRAGMENT_NAMES.items():
        bodies += [f'Function {name}(Actor akActor)', '  ObjectReference akSpeakerRef = akActor']
        bodies += _section_body(conv, rec, section, xref) + _TAILS.get(section, []) + ['EndFunction', '']
    return conv, bodies


def package_psc(rec: dict, xref) -> str:
    """The Papyrus of one package's fragment script."""
    conv, bodies = _convert_package(rec, xref)
    head = [f'ScriptName {package_fragment_name(rec["FormID"])} extends Package Hidden', '', *GATE_PROPERTIES]
    props = property_declarations(dict(conv.sc.property_refs), set())
    return '\n'.join(head + props + [''] + bodies + conv.get_cell_family_helpers())


def package_property_refs(rec: dict, xref) -> dict:
    """{property: Papyrus type} the package's converted sections declare."""
    return dict(_convert_package(rec, xref)[0].sc.property_refs)
