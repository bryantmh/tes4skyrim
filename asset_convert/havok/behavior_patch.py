"""Write what a converter edit adds to a vanilla humanoid packfile as a CreatureRuntime behavior patch.

A patch names its target file under meshes\\, the patched file's event,
variable and character property tables, the edits as named operations, and
a packfile of the new objects; vanilla objects the new ones point at travel
as stubs bound to anchors (a unique node name plus a member path), so the
runtime replays it onto any copy of the file. tes_runtime/creature/behavior_patch.cpp
is the runtime half.
See: docs/reference/tes_runtime_fragments.md#behavior-patches
"""

import copy
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET

from asset_convert.sources import output_files

PATCH_DIR = os.path.join('SKSE', 'Plugins', 'CreatureRuntime', 'behavior')
PATCH_VERSION = 1

#: hkbVariableInfo type names -> the int8 a packfile stores.
VARIABLE_TYPES = {'VARIABLE_TYPE_BOOL': 0, 'VARIABLE_TYPE_INT8': 1, 'VARIABLE_TYPE_INT16': 2,
                  'VARIABLE_TYPE_INT32': 3, 'VARIABLE_TYPE_REAL': 4, 'VARIABLE_TYPE_POINTER': 5,
                  'VARIABLE_TYPE_VECTOR3': 6, 'VARIABLE_TYPE_VECTOR4': 7, 'VARIABLE_TYPE_QUATERNION': 8}

#: hkbStateMachineTransitionInfo flag names -> bits.
TRANSITION_FLAGS = {'FLAG_USE_TRIGGER_INTERVAL': 1, 'FLAG_USE_INITIATE_INTERVAL': 2,
                    'FLAG_UNINTERRUPTIBLE_WHILE_PLAYING': 4, 'FLAG_UNINTERRUPTIBLE_WHILE_DELAYED': 8,
                    'FLAG_DELAY_STATE_CHANGE': 16, 'FLAG_DISABLED': 32,
                    'FLAG_DISALLOW_RETURN_TO_PREVIOUS_STATE': 64, 'FLAG_DISALLOW_RANDOM_TRANSITION': 128,
                    'FLAG_DISABLE_CONDITION': 256, 'FLAG_ALLOW_SELF_TRANSITION_BY_TRANSITION_FROM_ANY_STATE': 512,
                    'FLAG_IS_GLOBAL_WILDCARD': 1024, 'FLAG_IS_LOCAL_WILDCARD': 2048,
                    'FLAG_FROM_NESTED_STATE_ID_IS_VALID': 4096, 'FLAG_TO_NESTED_STATE_ID_IS_VALID': 8192,
                    'FLAG_ABUT_AT_END_OF_FROM_GENERATOR': 16384}

_REF = re.compile(r'#\d+')
_ROOT_ID = '#9999999'


# ---------------------------------------------------------------------------
# Paths and values
# ---------------------------------------------------------------------------

def flags_value(text: str) -> int:
    """The int of a `FLAG_A|FLAG_B` (or numeric) flags text."""
    total = 0
    for part in (text or '0').split('|'):
        part = part.strip()
        total |= int(part) if part.lstrip('-').isdigit() else TRANSITION_FLAGS[part]
    return total


def patch_root(out_meshes_dir: str) -> str:
    """The plugin's behavior patch folder, beside its animation fragment."""
    plugin_out = os.path.dirname(os.path.normpath(out_meshes_dir))
    stem = os.path.splitext(os.path.basename(plugin_out))[0]
    return os.path.join(plugin_out, PATCH_DIR, stem)


def reset_patches(out_meshes_dir: str, vanilla_rels) -> None:
    """Empty the plugin's patches; drop old builds' copies of `vanilla_rels` (under meshes\\).

    See: docs/reference/tes_runtime_fragments.md#behavior-patches
    """
    shutil.rmtree(patch_root(out_meshes_dir), ignore_errors=True)
    for rel in vanilla_rels:
        output_files.discard(os.path.join(out_meshes_dir, *rel.split('\\')))


# ---------------------------------------------------------------------------
# Anchors: how the runtime finds a vanilla object in any copy of the file
# ---------------------------------------------------------------------------

def _param_text(el, name):
    """The text of the direct hkparam `name` of `el`, stripped ('' when absent)."""
    for p in el.findall('hkparam'):
        if p.get('name') == name:
            return (p.text or '').strip()
    return ''


def _struct_refs(p):
    """([member, index, field], ref) for each reference inside an array of structs."""
    for i, s in enumerate(p.findall('hkobject')):
        for sp in s.findall('hkparam'):
            for t in _REF.findall(sp.text or ''):
                yield [p.get('name'), i, sp.get('name')], t


def refs_in(el) -> list:
    """Every reference anywhere inside an object, nested structs included."""
    return [t for p in el.iter('hkparam') for t in _REF.findall(p.text or '')]


def _param_refs(p):
    """(member path, ref) for each reference one hkparam holds."""
    if p.findall('hkobject'):
        yield from _struct_refs(p)
    elif p.get('numelements') is not None:
        for i, t in enumerate((p.text or '').split()):
            if _REF.fullmatch(t):
                yield [p.get('name'), i], t
    elif _REF.fullmatch((p.text or '').strip()):
        yield [p.get('name')], p.text.strip()


class Anchors:
    """Anchors for the objects of a file as loaded (before any edit)."""

    def __init__(self, objs: dict):
        """Index the unique (class, name) pairs and every object's referrers."""
        self.keys = {ref: (o.get('class'), _param_text(o, 'name')) for ref, o in objs.items()}
        counts = {}
        for key in self.keys.values():
            counts[key] = counts.get(key, 0) + 1
        self.unique = {ref for ref, key in self.keys.items() if key[1] and counts[key] == 1}
        self.referrers = {}
        for ref, o in objs.items():
            for p in o.findall('hkparam'):
                for path, target in _param_refs(p):
                    self.referrers.setdefault(target, []).append((ref, path))
        self._memo = {}

    def anchor(self, ref: str, depth: int = 0):
        """{'class', 'name'[, 'path']} that reaches `ref`; None when none does within four hops."""
        if ref in self._memo:
            return self._memo[ref]
        if ref in self.unique:
            found = {'class': self.keys[ref][0], 'name': self.keys[ref][1]}
        else:
            found = None
            for owner, path in self.referrers.get(ref, ()) if depth < 4 else ():
                up = self.anchor(owner, depth + 1)
                if up is None:
                    continue
                cand = dict(up, path=up.get('path', []) + path)
                if found is None or len(cand['path']) < len(found['path']):
                    found = cand
        self._memo[ref] = found
        return found


# ---------------------------------------------------------------------------
# The objects packfile and the patch file
# ---------------------------------------------------------------------------

def _drop_refs(p) -> None:
    """Empty one hkparam of every reference it holds."""
    if p.findall('hkobject') and p.get('numelements') is not None:
        for child in p.findall('hkobject'):
            p.remove(child)
        p.set('numelements', '0')
    elif _REF.search(p.text or '') and p.get('numelements') is not None:
        p.text = ''
        p.set('numelements', '0')
    elif _REF.search(p.text or ''):
        p.text = 'null'


def _stub(el):
    """A copy of `el` with every reference dropped: a serializable placeholder."""
    s = copy.deepcopy(el)
    for p in s.findall('hkparam'):
        _drop_refs(p)
    return s


def objects_xml(objs: dict, new_ids: list, stub_ids: list) -> str:
    """A packfile XML of the new objects and stubs, every one listed in the root container."""
    root = ET.Element('hkpackfile', classversion='8', contentsversion='hk_2010.2.0-r1',
                      toplevelobject=_ROOT_ID)
    section = ET.SubElement(root, 'hksection', name='__data__')
    variants = []
    for ref in new_ids + stub_ids:
        el = copy.deepcopy(objs[ref]) if ref in new_ids else _stub(objs[ref])
        section.append(el)
        variants.append((ref, el.get('class')))
    container = ET.SubElement(section, 'hkobject', name=_ROOT_ID, attrib={
        'class': 'hkRootLevelContainer', 'signature': '0x2772c11e'})
    arr = ET.SubElement(container, 'hkparam', name='namedVariants', numelements=str(len(variants)))
    for ref, cls in variants:
        v = ET.SubElement(arr, 'hkobject')
        ET.SubElement(v, 'hkparam', name='name').text = ref
        ET.SubElement(v, 'hkparam', name='className').text = cls
        ET.SubElement(v, 'hkparam', name='variant').text = ref
    return ET.tostring(root, encoding='unicode')


def read_patches(behavior_dir: str) -> list:
    """Every patch JSON under a `.../CreatureRuntime/behavior` folder, plugin folders sorted."""
    out = []
    for plugin in sorted(os.listdir(behavior_dir), key=str.lower) if os.path.isdir(behavior_dir) else ():
        for root, _dirs, files in os.walk(os.path.join(behavior_dir, plugin)):
            for fn in sorted(f for f in files if f.lower().endswith('.json')):
                with open(os.path.join(root, fn), encoding='utf-8') as f:
                    out.append(json.load(f))
    return out


def patched_animation_names(target: str, names: list, patches: list) -> list:
    """Character file `target`'s animation names (`names` as loaded) after every patch's `animations`."""
    names = list(names)
    have = {n.lower() for n in names}
    for p in patches:
        if p['target'].lower() != target.lower():
            continue
        for n in (n for op in p['ops'] if op['op'] == 'animations' for n in op['names']):
            if n.lower() not in have:
                have.add(n.lower())
                names.append(n)
    return names


def write_patch(spec: dict, objects: str, out_dir: str, target: str, compile_xml) -> str:
    """Write `<target>.json` (and its objects packfile when `objects`) under `out_dir`; the JSON path.

    `compile_xml(xml_path, hkx_path)` turns the objects XML into a 64-bit packfile.
    """
    path = os.path.join(out_dir, *target.split('\\')) + '.json'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    spec = dict(spec, version=PATCH_VERSION, target=target)
    if objects:
        hkx_name = os.path.basename(path)[:-len('.json')] + '.objects.hkx'
        hkx_path = os.path.join(os.path.dirname(path), hkx_name)
        xml_path = hkx_path + '.xml'
        with open(xml_path, 'w', encoding='us-ascii') as f:
            f.write(objects)
        compile_xml(xml_path, hkx_path)
        os.remove(xml_path)
        spec['objects'] = hkx_name
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(spec, f, indent=1)
    return path
