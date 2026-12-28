"""FO3/FNV package scripts: which OnBegin / OnEnd / OnChange sections a PACK runs.

A FO3/FNV package runs an embedded script, and says a topic, when it begins,
ends or changes; Skyrim packages carry the same three fragments. This is the
contract both stages read: script_convert writes the `_PF__` script these name,
the importer writes the VMAD that binds it.

See: docs/commentary/script_convert.md#package-fragments
"""

import re

#: The three sections, in the order the VMAD lists their fragments, with their flag bits.
PACKAGE_SECTIONS = (('OnBegin', 0x01), ('OnEnd', 0x02), ('OnChange', 0x04))

#: Section -> its function in the fragment script (VMAD fragments name these).
FRAGMENT_NAMES = {'OnBegin': 'Fragment_Begin', 'OnEnd': 'Fragment_End', 'OnChange': 'Fragment_Change'}

#: FO3/FNV PKDT flag Once Per Day: the package is left as soon as it completes.
_ONCE_PER_DAY = 0x400

#: A `setstage <quest> <stage>` statement, the whole line.
_SETSTAGE = re.compile(r'^\s*setstage\s+\w+\s+\d+\s*$', re.IGNORECASE)

#: PKDT.Type of a FO3/FNV Dialogue package, as the export writes it; the player reference.
_DIALOGUE_TYPE, _PLAYER_REF = '15', '00000014'


def _script(rec: dict, section: str) -> str:
    """A section's script text ('' for none)."""
    return rec.get(f'{section}.Script') or ''


def _has_code(text: str) -> bool:
    """Whether a script text holds any statement outside comments."""
    return any(line.split(';', 1)[0].strip() for line in text.splitlines())


def folds_change(rec: dict) -> bool:
    """Whether a run-once package's OnChange setstage runs at its end, since Skyrim stays in it.

    See: docs/commentary/script_convert.md#package-fragments
    """
    once = int(rec.get('PKDT.Flags') or 0) & _ONCE_PER_DAY
    return bool(once) and any(_SETSTAGE.match(line) for line in _script(rec, 'OnChange').splitlines())


def package_sections(rec: dict) -> list:
    """[(section, flag)] of a PACK's sections that run a script or say a topic."""
    return [(name, flag) for name, flag in PACKAGE_SECTIONS
            if _has_code(_script(rec, name)) or rec.get(f'{name}.Topic')
            or (name == 'OnEnd' and folds_change(rec))]


def package_flags(rec: dict) -> int:
    """The VMAD fragment flags of a PACK: one bit per section it runs."""
    return sum(flag for _name, flag in package_sections(rec))


def section_source(rec: dict, section: str, formid_to_edid: dict) -> str:
    """A section's script, then `Say <topic>` for the topic it says; a folded OnEnd runs OnChange after it."""
    topic = formid_to_edid.get((rec.get(f'{section}.Topic') or '').upper(), '')
    own = _script(rec, section) + (f'\nSay {topic}\n' if topic else '')
    if section != 'OnEnd' or not folds_change(rec):
        return own
    return f"{own}\n{section_source(rec, 'OnChange', formid_to_edid)}\nevp\n"


def dialogue_source(rec: dict, formid_to_edid: dict) -> str:
    """`SayTo <target> <topic>` for a Dialogue package (PKDT.Type 15), else ''."""
    topic = formid_to_edid.get((rec.get('PKDD.Topic') or '').upper(), '')
    if rec.get('PKDT.Type') != _DIALOGUE_TYPE or not topic:
        return ''
    target = (rec.get('PTDT.Target') or '').upper()
    name = 'player' if target == _PLAYER_REF else formid_to_edid.get(target, target)
    return f'SayTo {name} {topic}'


def _named_records(packs) -> set:
    """The FormIDs whose EditorIDs `section_source` and `dialogue_source` ask for: topics, and Dialogue targets."""
    topics = [f'{name}.Topic' for name, _flag in PACKAGE_SECTIONS] + ['PKDD.Topic']
    named = {rec[field].upper() for rec in packs for field in topics if rec.get(field)}
    return named | {(rec.get('PTDT.Target') or '').upper() for rec in packs if rec.get('PKDD.Topic')}


def package_texts(by_type: dict, sections: bool = True, dialogue: bool = True) -> list:
    """Each PACK's section sources and/or Dialogue topic, for the call-site scans.

    See: docs/commentary/tes5_import_dialogue.md#fallout-package-topics
    """
    named = _named_records(by_type.get('PACK', ()))
    names = {fid: r.get('EditorID') or '' for sig in ('DIAL', 'ACHR', 'ACRE', 'REFR') if named
             for r in by_type.get(sig, ()) if (fid := (r.get('FormID') or '').upper()) in named}
    return ['\n'.join([section_source(r, name, names) for name, _flag in package_sections(r) if sections]
                      + [dialogue_source(r, names)] * dialogue) for r in by_type.get('PACK', ())]
