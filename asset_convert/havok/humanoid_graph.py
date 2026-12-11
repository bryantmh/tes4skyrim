"""Patch a vanilla SSE humanoid behavior/character packfile in place.

The humanoid project is ONE set of 64-bit graphs shared by every race, so a
new weapon type cannot ship as a standalone project the way a creature does:
its states are spliced into `0_master`, `1hm_behavior`, `weapequip` and
`1hm_locomotion`. hkxcmd cannot read those files, so they round-trip through
external/hkxconv (HKX2E): packfile -> XML -> ElementTree edits -> packfile.

What a patch may do: append events and variables to the graph tables, add
states/generators to a machine or selector, add conditioned transitions,
extend expression conditions, and splice whole node trees rendered by
behavior_nodes.GraphBuilder (its object ids start where the file's end, so
nothing is renumbered).
See: docs/commentary/asset_convert_falloutnv.md#gun-graph
"""

import copy
import os
import re
import struct
import subprocess
import xml.etree.ElementTree as ET

from asset_convert import paths
from asset_convert.havok.animation_data import (clip_block_lines,
                                                motion_entry_lines)
from asset_convert.havok.behavior_patch import (VARIABLE_TYPES, Anchors,
                                                flags_value, objects_xml,
                                                refs_in, write_patch)
from asset_convert.sources.skyrim_assets import get_asset_bytes
from core.subprocess_flags import POPEN_FLAGS

HKXCONV = str(paths.HKXCONV)

#: The humanoid project folder, relative to Data.
CHARACTER = 'meshes\\actors\\character\\'
#: The same folder as a behavior patch names it: relative to meshes\.
TARGET_DIR = CHARACTER.split('\\', 1)[1]
#: The third-person (character hkx, animation cache project) pairs.
THIRD_PERSON = (('characters\\defaultmale.hkx', 'DefaultMale.txt'),
                ('characters female\\defaultfemale.hkx', 'DefaultFemale.txt'))

#: The engine-written hand type variables a weapon-type slot keys on; the Equipped pair holds the drawn type.
HAND_TYPE_VARS = ('iRightHandType', 'iLeftHandType', 'iRightHandEquipped',
                  'iLeftHandEquipped')
#: The last vanilla weapon type (Dawnguard crossbow); new types follow it.
LAST_VANILLA_TYPE = 12

_EXPR_SIG = '0x1c3c1045'
_TRANS_ARRAY_CLASS = 'hkbStateMachineTransitionInfoArray'


# ---------------------------------------------------------------------------
# The round trip and the XML helpers
# ---------------------------------------------------------------------------

def hkxconv(*args) -> None:
    """Run external/hkxconv (prebuilt; see external/hkxconv/README.md)."""
    r = subprocess.run([HKXCONV, *args], capture_output=True, text=True,
                       **POPEN_FLAGS)
    if r.returncode != 0:
        raise RuntimeError(f'hkxconv {" ".join(args)}: {r.stderr.strip()}')


def _sub(el, name):
    """The hkparam child of `el` called `name` (None when absent)."""
    for p in el.findall('hkparam'):
        if p.get('name') == name:
            return p
    return None


def param_text(el, name, default=''):
    """The text of the hkparam `name` under `el`, stripped."""
    p = _sub(el, name)
    return (p.text or '').strip() if p is not None else default


class HumanoidGraph:
    """One packfile's XML, with the edits a weapon-type patch needs."""

    def __init__(self, xml_path: str):
        """Parse the XML hkxconv wrote."""
        self.xml_path = xml_path
        self.tree = ET.parse(xml_path)
        self.section = self.tree.getroot().find('hksection')
        self.objs = {o.get('name'): o for o in self.section.findall('hkobject')}
        self._next = max((int(n[1:]) for n in self.objs), default=0) + 1
        self.rel = None
        self.loaded = set(self.objs)
        self.anchors = Anchors(self.objs)
        self.spliced = []
        self.ops = []
        self.claim = None
        self._quiet = 0

    @classmethod
    def from_hkx(cls, hkx_bytes: bytes, work_dir: str, stem: str):
        """Decompile a packfile's bytes into a HumanoidGraph."""
        os.makedirs(work_dir, exist_ok=True)
        hkx = os.path.join(work_dir, stem + '.hkx')
        xml = os.path.join(work_dir, stem + '.xml')
        with open(hkx, 'wb') as f:
            f.write(hkx_bytes)
        hkxconv('toxml', hkx, xml)
        return cls(xml)

    def write(self, patch_dir: str) -> str:
        """Save the patched XML over the work copy and write this file's patch under `patch_dir`; its path.

        See: docs/reference/tes_runtime_fragments.md#behavior-patches
        """
        self.tree.write(self.xml_path, encoding='us-ascii',
                        xml_declaration=True)
        new = set(self.spliced)
        stubs = {t: self.refspec(t) for ref in self.spliced
                 for t in refs_in(self.objs[ref]) if t not in new}
        spec = dict(self._tables(), stubs=stubs, ops=self.ops, **claim_field(self.claim))
        objects = objects_xml(self.objs, self.spliced, list(stubs)) if self.spliced else ''
        return write_patch(spec, objects, patch_dir, self.rel,
                           lambda x, h: hkxconv('tohkx', x, h))

    def _tables(self) -> dict:
        """The event, variable and character property tables a patch carries."""
        gdata = self.of_class('hkbBehaviorGraphData')[0]
        values = self.obj(param_text(gdata, 'variableInitialValues'))
        rows = zip(self.variables, _sub(gdata, 'variableInfos').findall('hkobject'),
                   _sub(values, 'wordVariableValues').findall('hkobject'))
        variables = [[n, VARIABLE_TYPES[param_text(i, 'type')], int(param_text(v, 'value'))]
                     for n, i, v in rows]
        props = [s.text or '' for s in
                 _sub(self.string_data, 'characterPropertyNames').findall('hkcstring')]
        return {'events': self.events, 'variables': variables, 'properties': props}

    # -----------------------------------------------------------------------
    # The patch record
    # -----------------------------------------------------------------------

    def refspec(self, ref: str):
        """How a patch names `ref`: None, its `#id` when spliced, else an anchor."""
        if ref in (None, '', 'null'):
            return None
        if ref in self.spliced:
            return ref
        if ref not in self.loaded:
            raise ValueError(f'{ref} was neither loaded nor spliced')
        anchor = self.anchors.anchor(ref)
        if anchor is None:
            raise ValueError(f'no anchor reaches {ref} ({self.obj(ref).get("class")})')
        return anchor

    def _record(self, op: dict) -> None:
        """Append one patch operation, unless a recorded operation is running."""
        if not self._quiet:
            self.ops.append(op)

    def machine_of(self, state):
        """The state machine whose states include `state`."""
        ref = self.ref(state)
        return next(m for m in self.of_class('hkbStateMachine')
                    if ref in self.ref_list(m, 'states'))

    # -----------------------------------------------------------------------
    # Lookups
    # -----------------------------------------------------------------------

    def of_class(self, klass: str) -> list:
        """Every object of one class."""
        return [o for o in self.objs.values() if o.get('class') == klass]

    def find(self, name: str, klass: str = None):
        """The first object named `name` (optionally of `klass`)."""
        for o in self.objs.values():
            if param_text(o, 'name') == name and (klass is None
                                              or o.get('class') == klass):
                return o
        return None

    def ref(self, el) -> str:
        """An object's `#NNNN` reference."""
        return el.get('name')

    def obj(self, ref: str):
        """The object a `#NNNN` reference names (None when absent)."""
        return self.objs.get(ref)

    def next_id(self) -> int:
        """The first object id no object in the file uses."""
        return self._next

    @property
    def string_data(self):
        """The graph's hkbBehaviorGraphStringData object."""
        return self.of_class('hkbBehaviorGraphStringData')[0]

    @property
    def events(self) -> list:
        """The event names, in id order."""
        return [s.text or '' for s in
                _sub(self.string_data, 'eventNames').findall('hkcstring')]

    @property
    def variables(self) -> list:
        """The variable names, in index order."""
        return [s.text or '' for s in
                _sub(self.string_data, 'variableNames').findall('hkcstring')]

    def character_property_index(self, name: str) -> int:
        """The index of character property `name` (a bone set); KeyError if absent."""
        names = [s.text or '' for s in
                 _sub(self.string_data, 'characterPropertyNames').findall('hkcstring')]
        return names.index(name)

    def bound_variable(self, el, member: str):
        """The variable name bound to `member` of `el`, or None."""
        bind = self.obj(param_text(el, 'variableBindingSet'))
        if bind is None:
            return None
        names = self.variables
        for b in _sub(bind, 'bindings').findall('hkobject'):
            if param_text(b, 'memberPath') == member:
                i = int(param_text(b, 'variableIndex') or -1)
                return names[i] if 0 <= i < len(names) else None
        return None

    # -----------------------------------------------------------------------
    # Tables
    # -----------------------------------------------------------------------

    def add_event(self, name: str) -> int:
        """Append an event name (idempotent); its id."""
        names = self.events
        if name in names:
            return names.index(name)
        self._append_string(_sub(self.string_data, 'eventNames'), name)
        infos = _sub(self.of_class('hkbBehaviorGraphData')[0], 'eventInfos')
        self._append_struct(infos, [('flags', '0')])
        return len(names)

    def add_variable(self, name: str, init: float = 0, vtype: str = 'INT32') -> int:
        """Append a variable of `vtype` (INT32, REAL or BOOL; idempotent); its index.
        A REAL's initial value is stored as its float bit pattern."""
        real = vtype == 'REAL'
        names = self.variables
        if name in names:
            return names.index(name)
        self._append_string(_sub(self.string_data, 'variableNames'), name)
        gdata = self.of_class('hkbBehaviorGraphData')[0]
        info = ET.SubElement(_sub(gdata, 'variableInfos'), 'hkobject')
        role = ET.SubElement(info, 'hkparam', name='role')
        ro = ET.SubElement(role, 'hkobject')
        ET.SubElement(ro, 'hkparam', name='role').text = 'ROLE_DEFAULT'
        ET.SubElement(ro, 'hkparam', name='flags').text = '0'
        ET.SubElement(info, 'hkparam', name='type').text = f'VARIABLE_TYPE_{vtype}'
        self._bump(_sub(gdata, 'variableInfos'))
        values = self.obj(param_text(gdata, 'variableInitialValues'))
        word = (struct.unpack('<i', struct.pack('<f', init))[0] if real
                else int(init))
        self._append_struct(_sub(values, 'wordVariableValues'),
                            [('value', str(word))])
        return len(names)

    def _append_string(self, arr, text):
        """Append an hkcstring to a string array and recount it."""
        ET.SubElement(arr, 'hkcstring').text = text
        self._bump(arr)

    def _append_struct(self, arr, fields):
        """Append an anonymous hkobject of (param, text) to an array."""
        o = ET.SubElement(arr, 'hkobject')
        for k, v in fields:
            ET.SubElement(o, 'hkparam', name=k).text = v
        self._bump(arr)

    @staticmethod
    def _bump(arr):
        """Rewrite an array param's numelements from its children."""
        arr.set('numelements', str(len(list(arr))))

    # -----------------------------------------------------------------------
    # Objects
    # -----------------------------------------------------------------------

    def new_object(self, klass: str, signature: str = None):
        """Append an empty object of `klass`; the element."""
        attrs = {'name': f'#{self._next:04d}', 'class': klass}
        if signature:
            attrs['signature'] = signature
        el = ET.SubElement(self.section, 'hkobject', attrs)
        self.objs[attrs['name']] = el
        self._next += 1
        return el

    def expression_condition(self, expr: str) -> str:
        """A new hkbExpressionCondition; its ref."""
        el = self.new_object('hkbExpressionCondition', _EXPR_SIG)
        ET.SubElement(el, 'hkparam', name='expression').text = expr
        return self.ref(el)

    def splice(self, packfile_xml: str) -> None:
        """Append every object of a GraphBuilder-rendered packfile.

        The builder must have been created with `first_id=self.next_id()`
        so its refs are already unique here.
        """
        root = ET.fromstring(packfile_xml)
        for o in root.find('hksection').findall('hkobject'):
            n = int(o.get('name')[1:])
            if o.get('name') in self.objs:
                raise ValueError(f'object id collision {o.get("name")}')
            self.section.append(o)
            self.objs[o.get('name')] = o
            self.spliced.append(o.get('name'))
            self._next = max(self._next, n + 1)

    # -----------------------------------------------------------------------
    # Edits
    # -----------------------------------------------------------------------

    def ref_list(self, el, param: str) -> list:
        """The `#NNNN` references an array param holds."""
        return param_text(el, param).split()

    def set_ref_list(self, el, param: str, refs: list) -> None:
        """Replace an array param's references and recount it."""
        p = _sub(el, param)
        p.text = ' '.join(refs)
        p.set('numelements', str(len(refs)))

    def add_state(self, machine, state_id, name: str, generator_ref: str) -> str:
        """A new stateInfo on `machine` (`state_id` None: the next free id); the state's ref."""
        self._record({'op': 'state', 'machine': self.refspec(self.ref(machine)), 'name': name,
                      'id': state_id, 'generator': self.refspec(generator_ref)})
        if state_id is None:
            state_id = max(int(param_text(self.obj(r), 'stateId'))
                           for r in self.ref_list(machine, 'states')) + 1
        st = self.new_object('hkbStateMachineStateInfo', '0x0ed7f9d0')
        for k, v in (('variableBindingSet', 'null'), ):
            ET.SubElement(st, 'hkparam', name=k).text = v
        ET.SubElement(st, 'hkparam', name='listeners', numelements='0')
        for k, v in (('enterNotifyEvents', 'null'), ('exitNotifyEvents', 'null'),
                     ('transitions', 'null'),
                     ('generator', generator_ref), ('name', name),
                     ('stateId', str(state_id)), ('probability', '1.000000'),
                     ('enable', 'true')):
            ET.SubElement(st, 'hkparam', name=k).text = v
        self.set_ref_list(machine, 'states',
                          self.ref_list(machine, 'states') + [self.ref(st)])
        return self.ref(st)

    def state_of(self, machine, state_id: int):
        """The stateInfo of `machine` with `state_id`, or None."""
        for r in self.ref_list(machine, 'states'):
            s = self.obj(r)
            if s is not None and int(param_text(s, 'stateId') or -1) == state_id:
                return s
        return None

    def add_generator(self, selector, generator_ref: str, member: str = 'generators') -> None:
        """Append a reference to an array `member` of `selector` (an hkbManualSelectorGenerator's children
        by default, an hkbModifierList's `modifiers`)."""
        op = {'op': 'generator', 'selector': self.refspec(self.ref(selector)),
              'generator': self.refspec(generator_ref)}
        self._record(op if member == 'generators' else dict(op, member=member))
        self.set_ref_list(selector, member, self.ref_list(selector, member) + [generator_ref])

    def _template_transition(self, array, machine):
        """A deep copy of the first transition of `array`, else of `machine`
        (wildcards, then each state in order), else of the file.
        See: docs/reference/tes_runtime_fragments.md#behavior-patches
        """
        arrays = [array, self.obj(param_text(machine, 'wildcardTransitions'))]
        arrays += [self.obj(param_text(self.obj(r), 'transitions'))
                   for r in self.ref_list(machine, 'states')]
        for arr in arrays + self.of_class(_TRANS_ARRAY_CLASS):
            first = None if arr is None else _sub(arr, 'transitions').find('hkobject')
            if first is not None:
                return copy.deepcopy(first)
        raise ValueError('no transition to copy the layout from')

    def add_transition(self, holder, event: str, to_state: int,
                       condition: str = None, priority: int = 0,
                       flags: str = None, first: bool = False,
                       wildcard: bool = False) -> None:
        """Add `on event -> to_state [if condition]` to a state or machine.

        `holder` is a stateInfo (its `transitions`) or, with `wildcard`, a
        state machine (its `wildcardTransitions`). A conditioned transition
        placed `first` with a higher `priority` beats the vanilla one on the
        same event.
        """
        flags = flags or ('0' if condition else 'FLAG_DISABLE_CONDITION')
        self._record_transition(holder, wildcard, event, to_state,
                                {'condition': condition, 'priority': priority,
                                 'flags': flags_value(flags), 'first': first})
        param = 'wildcardTransitions' if wildcard else 'transitions'
        array = self.obj(param_text(holder, param))
        t = self._template_transition(array, holder if wildcard else self.machine_of(holder))
        if array is None:
            array = self.new_object(_TRANS_ARRAY_CLASS, '0xe397b11e')
            ET.SubElement(array, 'hkparam', name='transitions',
                          numelements='0')
            _sub(holder, param).text = self.ref(array)
        events = self.events
        if event not in events:
            raise KeyError(f'unknown event {event}')
        _sub(t, 'eventId').text = str(events.index(event))
        _sub(t, 'toStateId').text = str(to_state)
        _sub(t, 'fromNestedStateId').text = '0'
        _sub(t, 'toNestedStateId').text = '0'
        _sub(t, 'priority').text = str(priority)
        _sub(t, 'condition').text = (self.expression_condition(condition)
                                     if condition else 'null')
        _sub(t, 'flags').text = flags
        arr = _sub(array, 'transitions')
        arr.insert(0, t) if first else arr.append(t)
        self._bump(arr)

    def _record_transition(self, holder, wildcard: bool, event: str, to_state: int,
                           fields: dict) -> None:
        """Record an add_transition: the holder and target by name."""
        machine = holder if wildcard else self.machine_of(holder)
        target = self.state_of(machine, to_state)
        if target is None:
            raise ValueError(f'{param_text(machine, "name")} has no state {to_state}')
        op = {'op': 'transition', 'event': event, 'to': param_text(target, 'name'), **fields}
        if wildcard:
            op['wildcard'] = self.refspec(self.ref(holder))
        else:
            op['state'] = {'machine': self.refspec(self.ref(machine)),
                           'state': param_text(holder, 'name')}
        self._record(op)

    # -----------------------------------------------------------------------
    # The weapon-type slot rule
    # -----------------------------------------------------------------------

    def hand_type_slots(self) -> list:
        """(element, kind) for every selector/machine keyed on a hand type.

        kind is 'msg' (selectedGeneratorIndex) or 'sm' (startStateId).
        """
        out = []
        for el in self.of_class('hkbManualSelectorGenerator'):
            if self.bound_variable(el, 'selectedGeneratorIndex') in HAND_TYPE_VARS:
                out.append((el, 'msg'))
        for el in self.of_class('hkbStateMachine'):
            if self.bound_variable(el, 'startStateId') in HAND_TYPE_VARS:
                out.append((el, 'sm'))
        return out

    def vanilla_slot(self, name: str):
        """The generator ref the last vanilla hand type plays in slot `name`;
        None when the slot has no entry for it."""
        for el, kind in self.hand_type_slots():
            if param_text(el, 'name') != name:
                continue
            if kind == 'msg':
                gens = self.ref_list(el, 'generators')
                return gens[LAST_VANILLA_TYPE] if len(gens) > LAST_VANILLA_TYPE else None
            state = self.state_of(el, LAST_VANILLA_TYPE)
            return None if state is None else param_text(state, 'generator')
        return None

    def extend_type_slots(self, new_type: int, replacements: dict) -> list:
        """Give every hand-type slot an entry for `new_type`.

        `replacements` maps an object NAME to the generator ref to use;
        anything else that already spans the vanilla types gets the last
        vanilla type's generator again, so no slot can be left short. An
        entry the vanilla file already holds at `new_type` is overwritten:
        it is a leftover the vanilla types never reach. The names patched
        are returned.
        See: docs/commentary/asset_convert_falloutnv.md#stale-slot-13
        """
        self._record({'op': 'slots', 'type': new_type, 'last': LAST_VANILLA_TYPE,
                      'replace': {n: self.refspec(r) for n, r in replacements.items()}})
        self._quiet += 1
        try:
            return self._extend_type_slots(new_type, replacements)
        finally:
            self._quiet -= 1

    def _extend_type_slots(self, new_type: int, replacements: dict) -> list:
        """extend_type_slots' edit, unrecorded."""
        done = []
        for el, kind in self.hand_type_slots():
            name = param_text(el, 'name')
            if kind == 'msg':
                gens = self.ref_list(el, 'generators')
                if name not in replacements and not (
                        LAST_VANILLA_TYPE < len(gens) <= new_type):
                    continue
                while len(gens) <= new_type:
                    gens.append(gens[-1])
                gens[new_type] = replacements.get(name, gens[LAST_VANILLA_TYPE])
                self.set_ref_list(el, 'generators', gens)
            else:
                last = self.state_of(el, LAST_VANILLA_TYPE)
                if name not in replacements and last is None:
                    continue
                gen = (replacements[name] if name in replacements
                       else param_text(last, 'generator'))
                ours = f'TES4Type{new_type}_{name}'
                stale = self.state_of(el, new_type)
                if stale is None:
                    self.add_state(el, new_type, ours, gen)
                elif name in replacements or param_text(stale, 'name') != ours:
                    _sub(stale, 'generator').text = gen
                    _sub(stale, 'name').text = ours
                else:
                    continue
            done.append(name)
        return done

    def conditions_of_events(self, events) -> set:
        """The condition refs of every transition on one of `events`."""
        ids = {str(self.events.index(e)) for e in events if e in self.events}
        out = set()
        for arr in self.of_class(_TRANS_ARRAY_CLASS):
            for t in _sub(arr, 'transitions').findall('hkobject'):
                if param_text(t, 'eventId') in ids:
                    out.add(param_text(t, 'condition'))
        return out

    def gate_transitions(self, event: str, condition: str) -> int:
        """Give every unconditioned transition on `event` the condition.
        Returns the number gated.
        See: docs/commentary/tes_runtime_guns.md#bash-and-reload-events
        """
        self._record({'op': 'gate', 'event': event, 'condition': condition})
        n = 0
        eid = str(self.events.index(event))
        for arr in self.of_class(_TRANS_ARRAY_CLASS):
            for t in _sub(arr, 'transitions').findall('hkobject'):
                cond = _sub(t, 'condition')
                if param_text(t, 'eventId') != eid or cond.text != 'null':
                    continue
                cond.text = self.expression_condition(condition)
                flags = _sub(t, 'flags')
                kept = [f for f in (flags.text or '').split('|')
                        if f and f not in ('0', 'FLAG_DISABLE_CONDITION')]
                flags.text = '|'.join(kept) or '0'
                n += 1
        return n

    def widen_type_conditions(self, old_type: int, new_type: int,
                              skip_events=()) -> int:
        """Make every `== old` / `!= old` hand-type test also cover `new`.
        In the conditions of transitions on `skip_events` only the `!= old`
        tests are widened, so those transitions exclude `new` as they
        exclude `old`. Returns the number of conditions rewritten.
        See: docs/commentary/tes_runtime_guns.md#bash-and-reload-events
        """
        self._record({'op': 'widen', 'old': old_type, 'new': new_type, 'skip': list(skip_events)})
        n = 0
        skip = self.conditions_of_events(skip_events)
        for el in self.of_class('hkbExpressionCondition'):
            equal = '#' + el.get('name', '').lstrip('#') not in skip
            p = _sub(el, 'expression')
            expr = p.text or ''
            new = re.sub(rf'\((i(?:Right|Left)HandType) != {old_type}\)',
                         rf'((\1 != {old_type}) && (\1 != {new_type}))', expr)
            if equal:
                new = re.sub(rf'\((i(?:Right|Left)HandType) == {old_type}\)',
                             rf'((\1 == {old_type}) || (\1 == {new_type}))', new)
                new = re.sub(rf'^(i(?:Right|Left)HandType) == {old_type}$',
                             rf'(\1 == {old_type}) || (\1 == {new_type})', new)
            if new != expr:
                p.text = new
                n += 1
        return n


class CharacterFile:
    """The hkbCharacterStringData half of characters\\default*.hkx."""

    def __init__(self, xml_path: str):
        """Parse the XML hkxconv wrote and find the string data."""
        self.xml_path = xml_path
        self.tree = ET.parse(xml_path)
        section = self.tree.getroot().find('hksection')
        self.strings = next(o for o in section.findall('hkobject')
                            if o.get('class') == 'hkbCharacterStringData')
        self.rel = None
        self.ops = []
        self.claim = None

    @classmethod
    def from_hkx(cls, hkx_bytes: bytes, work_dir: str, stem: str):
        """Decompile a character packfile's bytes into a CharacterFile."""
        os.makedirs(work_dir, exist_ok=True)
        hkx = os.path.join(work_dir, stem + '.hkx')
        xml = os.path.join(work_dir, stem + '.xml')
        with open(hkx, 'wb') as f:
            f.write(hkx_bytes)
        hkxconv('toxml', hkx, xml)
        return cls(xml)

    @property
    def animation_names(self) -> list:
        """The registered animation files, in index order."""
        return [s.text or '' for s in
                _sub(self.strings, 'animationNames').findall('hkcstring')]

    def append_animations(self, names: list) -> dict:
        """Register animation files (idempotent); {name: index}."""
        self.ops.append({'op': 'animations', 'names': list(names)})
        arr = _sub(self.strings, 'animationNames')
        have = {n.lower(): i for i, n in enumerate(self.animation_names)}
        for n in names:
            if n.lower() not in have:
                have[n.lower()] = len(have)
                ET.SubElement(arr, 'hkcstring').text = n
        arr.set('numelements', str(len(have)))
        return {n: have[n.lower()] for n in names}

    def write(self, patch_dir: str) -> str:
        """Save the patched XML over the work copy and write this file's patch under `patch_dir`; its path."""
        self.tree.write(self.xml_path, encoding='us-ascii',
                        xml_declaration=True)
        spec = {'events': [], 'variables': [], 'properties': [], 'stubs': {}, 'ops': self.ops,
                **claim_field(self.claim)}
        return write_patch(spec, '', patch_dir, self.rel, None)


# ---------------------------------------------------------------------------
# Vanilla files and clip registration
# ---------------------------------------------------------------------------

def load_vanilla(rel: str, work_dir: str, stem: str, cls=HumanoidGraph):
    """The vanilla packfile at `rel` under the humanoid project, decompiled; None when absent."""
    raw = get_asset_bytes(CHARACTER + rel)
    if raw is None:
        return None
    graph = cls.from_hkx(raw, work_dir, stem)
    graph.rel = (TARGET_DIR + rel).lower()
    return graph


def vanilla_animation_names(target: str, work_dir: str) -> list:
    """The animation names of vanilla character file `target` (a path under meshes\\); [] when absent."""
    rel = target.lower()[len(TARGET_DIR):]
    cf = load_vanilla(rel, work_dir, 'names_' + os.path.splitext(os.path.basename(rel))[0], CharacterFile)
    return cf.animation_names if cf is not None else []


def anim_token(name: str) -> str:
    """The animdata line CreatureRuntime replaces with `name`'s index in the patched character file."""
    return '${anim:' + name + '}'


def claim_field(claim) -> dict:
    """The `claim` a patch or append carries ({} when none): the set it serves and its precedence.

    See: docs/reference/tes_runtime_fragments.md#claims
    """
    return {'claim': claim} if claim else {}


def register_clips(entries: dict, generators: list, patch_dir: str,
                   work_dir: str, characters=THIRD_PERSON, claim=None) -> list:
    """Patch each character file to register the generators' animation files; the animdata appends.

    `entries` maps a manifest stem to its clip entry (`anim`, `duration`,
    optional `sounds`, `feet`, `motion`); each generator names its `stem`.
    An append's animation indices are tokens its `character` resolves; `claim` marks both.
    See: docs/reference/tes_runtime_fragments.md#behavior-patches
    """
    anims = list(dict.fromkeys(entries[g['stem']]['anim'] for g in generators))
    by_anim = {e['anim']: e for e in entries.values()}
    out = []
    for rel, project in characters:
        cf = load_vanilla(rel, work_dir,
                          os.path.splitext(os.path.basename(rel))[0], CharacterFile)
        if cf is None:
            raise FileNotFoundError(f'vanilla {rel} is not available')
        index = cf.append_animations(anims)
        cf.claim = claim
        cf.write(patch_dir)
        clips, motions = [], []
        for g in generators:
            e = entries[g['stem']]
            clips += clip_block_lines(
                {'name': g['name'], 'rate': g['rate'], 'sounds': e.get('sounds', []),
                 'feet': e.get('feet', []), 'events': g['events'],
                 'duration': e['duration']}, anim_token(e['anim']))
        for anim in sorted(index, key=index.get):
            motions += motion_entry_lines(anim_token(anim), by_anim[anim]['duration'],
                                          by_anim[anim].get('motion'))
        out.append({'project': project, 'character': cf.rel, 'clips': clips,
                    'motions': motions, **claim_field(claim)})
    return out
