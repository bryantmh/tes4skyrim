"""The VMAD binding a FO3/FNV package to its `TES4_PF__` fragment script.

See: docs/commentary/script_convert.md#package-fragments
"""

from script_convert.package_fragments import (package_fragment_name, package_property_refs, scene_fragment_name,
                                              scene_property_refs)
from script_convert.pipeline import build_vmad_package_fragment, build_vmad_scene_fragment

from ..base.owned_records import WELL_KNOWN_PROPERTIES
from ..base.text_reader import get_str
from ..base.writer import pack_subrecord
from ..dialogue.converter import bind_script_properties
from .conversations_falloutnv import CONVERSATION_SCENE, CONVERSATION_SPEAKER, SCENE_VMAD
from .scripts_falloutnv import FRAGMENT_NAMES, package_sections


def package_vmad(rec: dict, xref, gate_props: dict = None, hold: bool = False) -> bytes:
    """A PACK's VMAD naming a fragment per section it runs, or b'' for a package with none.

    `gate_props` ({'TES4Latch' | 'TES4Armed': FormID}) is its completion gate, run at its
    end; `hold` holds a force greet's exit from its beginning.
    """
    sections = {name for name, _flag in package_sections(rec)}
    if not sections or xref is None:
        return b''
    gate_props = gate_props or {}
    sections |= {'OnEnd'} if gate_props else set()
    sections |= {'OnBegin'} if hold else set()
    props = bind_script_properties(package_property_refs(rec, xref), xref, WELL_KNOWN_PROPERTIES)
    names = {section: (name if section in sections else '') for section, name in FRAGMENT_NAMES.items()}
    return pack_subrecord('VMAD', build_vmad_package_fragment(
        package_fragment_name(get_str(rec, 'FormID')), object_props={**props, **gate_props},
        value_props={'TES4HoldExit': ('bool', True)} if hold else None,
        on_begin=names['OnBegin'], on_end=names['OnEnd'], on_change=names['OnChange']))


def stash_scene_vmad(rec: dict, pack_fid: int, xref) -> None:
    """File the VMAD running a scene-played conversation package's sections from its scene (SCENE_VMAD).

    See: docs/commentary/tes5_import_dialogue.md#conversation-package-scripts
    """
    scene = CONVERSATION_SCENE.get(pack_fid)
    if not scene or not package_sections(rec) or xref is None:
        return
    props = bind_script_properties(scene_property_refs(rec, xref), xref, WELL_KNOWN_PROPERTIES)
    speaker = CONVERSATION_SPEAKER[pack_fid]
    SCENE_VMAD[scene] = pack_subrecord('VMAD', build_vmad_scene_fragment(
        scene_fragment_name(get_str(rec, 'FormID')), object_props={**props, 'TES4Speaker': speaker}))
