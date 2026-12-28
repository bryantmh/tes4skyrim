"""The gun state machines and the humanoid graph patch, offline.

Everything here runs on synthetic packfile XML: the vanilla SSE graphs are
only needed by the real build (gun_patch_falloutnv), where hkxconv
round-trips them."""

import json
import struct
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest

from asset_convert.havok.gun_anim_falloutnv import (classify_stem,
                                                    gun_layout)
from asset_convert.havok.gun_graph_falloutnv import (
    ENTRY_VAR, GUN_EVENTS, GUN_HAND_TYPE, GUN_VARIABLES, RELOAD_SPEED_VAR,
    GunClips, GunGraphBuilder, class_selector, clip_speed, fire_machine,
    has_gait, loco_machine, moving_gen, ready_machine, equip_gen)
from asset_convert.havok.gun_patch_falloutnv import attack_blends
from asset_convert.havok.gun_vocabulary_falloutnv import ATTACK_ACTIONS, spin_part_event
from asset_convert.havok.humanoid_graph import HumanoidGraph, param_text
from tes5_import.record_types.equipment_falloutnv import add_thrown_ammo, gun_profile, write_gun_sidecar
from tes5_import.base.tes5_reader import first_sub
from tes5_import.record_types.projectile_falloutnv import (FUSE_PROXIMITY, convert_PROJ, index_gun_projectiles,
                                                           mine_block)

BASE_EVENTS = ['crossbowAttackStart', 'attackRelease', 'attackStop',
               'arrowAttach', 'bowDrawn', 'BowRelease', 'arrowRelease',
               'moveStart', 'moveStop', 'turnLeft', 'turnRight', 'turnStop',
               'SneakStart', 'SneakStop', 'WeapEquip_Out',
               'WeapEquip_OutMoving', 'weaponDraw', 'BeginWeaponDraw',
               'AttackWinStart', 'AttackWinEnd']
BASE_VARS = ['iRightHandType', 'iLeftHandType', 'AimPitchCurrent', 'bBowDrawn',
             'weaponSpeedMult',
             'iIsInSneak', 'iSyncTurnState', 'iSyncIdleLocomotion',
             'Direction', 'SpeedSampled', ENTRY_VAR, RELOAD_SPEED_VAR]


def _entry(stem, duration=1.0, hits=(), motion=None, keys=None):
    """A manifest clip entry with the fields the builders read."""
    return {'stem': stem, 'file': f'falloutnv_{stem}', 'part_event': stem,
            'anim': f'Animations\\TES4Guns\\falloutnv_{stem}.hkx',
            'duration': duration, 'frames': 30, 'tracks': 60, 'sounds': [],
            'feet': [], 'hits': list(hits), 'keys': keys or {},
            'motion': motion}


def rifle_manifest():
    """A rifle-only manifest covering every machine's clip roles."""
    stems = {
        '2hraim': _entry('2hraim'), '2hraimup': _entry('2hraimup'),
        '2hraimdown': _entry('2hraimdown'),
        'sneak2hraim': _entry('sneak2hraim'),
        '2hrattackleft': _entry('2hrattackleft', 0.6, hits=[0.033]),
        '2hrattack3': _entry('2hrattack3', 0.5, hits=[0.05]),
        '2hrreloada': _entry('2hrreloada', 2.0),
        '2hrreloadx': _entry('2hrreloadx', 1.0),
        '2hrreloadxstart': _entry('2hrreloadxstart', 0.9),
        '2hrjama': _entry('2hrjama', 1.5),
        '2hrequip': _entry('2hrequip', 0.5, keys={'attach': 0.2}),
        '2hrunequip': _entry('2hrunequip', 0.5, keys={'detach': 0.2}),
        '2hrturnleft': _entry('2hrturnleft'),
        '2hrforward': _entry('2hrforward', 1.2, motion={
            'bone': 'x', 'times': [0, 1.2], 'translations': [[0, 0, 0], [0, 120, 0]],
            'rotations': None}),
        '2hrfastforward': _entry('2hrfastforward', 0.8, motion={
            'bone': 'x', 'times': [0, 0.8], 'translations': [[0, 0, 0], [0, 240, 0]],
            'rotations': None}),
        '2hrfastleft': _entry('2hrfastleft', 0.8),
    }
    return {'clips': list(stems.values()),
            'anim_dir': gun_layout('OUT')['anim_dir'],
            'classes': {s: classify_stem(s) for s in stems}}


def _builder(clips, events=BASE_EVENTS, variables=BASE_VARS):
    """A builder over the base tables plus the gun events and variables."""
    return GunGraphBuilder(events + list(GUN_EVENTS),
                           variables + list(GUN_VARIABLES), 100, clips)


class TestMachines:
    def test_clip_lookup_and_speed(self):
        """Clips resolve by (class, action, letter, pitch); speed from motion."""
        clips = GunClips(rifle_manifest())
        assert clips.find('2hr', 'aim', pitch='up') == '2hraimup'
        assert clips.find('2hr', 'reload', letter='x', start=True) == '2hrreloadxstart'
        assert clips.present_classes() == ['2hr']
        assert clips.attacks_of('2hr') == ['attackleft', 'attack3']
        assert clip_speed(clips.entries['2hrforward']) == pytest.approx(100.0)

    def test_fire_machine_shape(self):
        """The fire machine raises the engine's shot events and reload/auto
        conditions, and every trigger time is non-negative."""
        gb = _builder(GunClips(rifle_manifest()))
        sm = fire_machine(gb, '2hr')
        xml = gb.render(sm)
        root = ET.fromstring(xml)
        objs = {o.get('name'): o for o in root.find('hksection')}
        names = {o.get('class') for o in objs.values()}
        assert {'hkbManualSelectorGenerator', 'hkbExpressionCondition',
                'hkbClipTriggerArray'} <= names
        assert 'hkbEvaluateExpressionModifier' not in names
        fire_gens = [g for g in gb.generators if 'attack' in g['stem']]
        assert fire_gens
        events = {e for g in fire_gens for _t, e in g['events']}
        assert {'arrowRelease', 'attackStop', 'TES4GunFireEnd'} <= events
        assert not {'arrowAttach', 'bowDrawn', 'BowRelease'} & events
        shots = [t for g in fire_gens for t, e in g['events'] if e == 'arrowRelease']
        assert shots and all(t >= 0.0 for t in shots)
        conds = [(param_text(o, 'expression')) for o in objs.values()
                 if o.get('class') == 'hkbExpressionCondition']
        assert any('iGunShots >= iGunClipSize' in c for c in conds)
        assert any('iGunAuto == 1' in c for c in conds)
        assert 'TES4GunFireRelease' not in xml

    def test_reload_chain_and_end_events(self):
        """A start clip chains into its loop; every reload ends with its event."""
        gb = _builder(GunClips(rifle_manifest()))
        fire_machine(gb, '2hr')
        by_stem = {g['stem']: g for g in gb.generators}
        assert any(e == 'TES4GunReloadStart' for _t, e in by_stem['2hrreloadxstart']['events'])
        assert any(e == 'TES4GunReloadEnd' for _t, e in by_stem['2hrreloadx']['events'])
        assert by_stem['2hrreloada']['events'] == [(2.0, 'TES4GunReloadEnd')]

    def test_a_worn_gun_jams_after_its_reload_or_on_the_trigger(self):
        """The jam plays the reload letter's clip, only on the runtime's roll, and the reload entry starts where told."""
        gb = _builder(GunClips(rifle_manifest()))
        sm = fire_machine(gb, '2hr', reload_entry=True)
        xml = gb.render(sm)
        jam = {g['stem']: g for g in gb.generators}['2hrjama']
        assert jam['events'] == [(1.5, 'TES4GunJamEnd')]
        assert 'iGunJam == 1' in xml
        variables = BASE_VARS + list(GUN_VARIABLES)
        assert f'<hkparam name="variableIndex">{variables.index(ENTRY_VAR)}</hkparam>' in xml
        assert f'<hkparam name="variableIndex">{variables.index(RELOAD_SPEED_VAR)}</hkparam>' in xml

    def test_ready_locomotion_and_equip(self):
        """Ready, locomotion and equip nodes build; the draw fires weaponDraw
        at the clip's Attach key and the equip-out pair at its end."""
        gb = _builder(GunClips(rifle_manifest()))
        ready_machine(gb, '2hr', '#0001', '#0002')
        loco_machine(gb, '2hr')
        eq = equip_gen(gb, '2hr')
        assert any(g['name'] == _text_name(eq) for g in gb.generators)
        eq_events = next(g for g in gb.generators if g['stem'] == '2hrequip')['events']
        assert (0.2, 'weaponDraw') in eq_events
        assert (0.5, 'WeapEquip_Out') in eq_events
        sel = class_selector(gb, 'MSG', lambda c: ready_machine(gb, c, '#0001', '#0002'))
        xml = gb.render(sel)
        assert xml.count('hkbManualSelectorGenerator') >= 1
        assert 'BSiStateTaggingGenerator' in xml

    def test_class_without_gaits_uses_the_vanilla_legs(self):
        """Fallout 3's third-person rifles have no walk/run clips: locomotion
        plays the vanilla slot, and moving wears the aim pose over it."""
        m = rifle_manifest()
        m['clips'] = [c for c in m['clips'] if 'forward' not in c['stem']
                      and 'fastleft' not in c['stem']]
        clips = GunClips(m)
        gb = _builder(clips)
        assert not has_gait(clips, '2hr')
        assert loco_machine(gb, '2hr') is None
        sel = class_selector(gb, 'MSG', lambda c: loco_machine(gb, c), '#0777')
        assert '#0777' in gb.render(sel)
        moving = moving_gen(gb, '2hr', '#0001', '#0002')
        assert _text_name(moving) == 'TES4Gun_2hr_MovingBlend'


def _text_name(obj):
    """The `name` param of a rendered builder object."""
    for name, body, _kind in obj.params:
        if name == 'name':
            return body
    return ''


SYNTH_GRAPH = '''<?xml version="1.0" encoding="ascii"?>
<hkpackfile classversion="8" contentsversion="hk_2010.2.0-r1" toplevelobject="#0050">
<hksection name="__data__">
<hkobject name="#0050" class="hkRootLevelContainer">
<hkparam name="namedVariants" numelements="1"><hkobject>
<hkparam name="name">hkbBehaviorGraph</hkparam><hkparam name="className">hkbBehaviorGraph</hkparam>
<hkparam name="variant">#0051</hkparam></hkobject></hkparam></hkobject>
<hkobject name="#0051" class="hkbBehaviorGraph">
<hkparam name="variableBindingSet">null</hkparam><hkparam name="userData">0</hkparam>
<hkparam name="name">g.hkb</hkparam><hkparam name="variableMode">VARIABLE_MODE_DISCARD_WHEN_INACTIVE</hkparam>
<hkparam name="rootGenerator">#0055</hkparam><hkparam name="data">#0052</hkparam></hkobject>
<hkobject name="#0052" class="hkbBehaviorGraphData">
<hkparam name="attributeDefaults" numelements="0"></hkparam>
<hkparam name="variableInfos" numelements="1"><hkobject><hkparam name="role"><hkobject>
<hkparam name="role">ROLE_DEFAULT</hkparam><hkparam name="flags">0</hkparam></hkobject></hkparam>
<hkparam name="type">VARIABLE_TYPE_INT32</hkparam></hkobject></hkparam>
<hkparam name="characterPropertyInfos" numelements="0"></hkparam>
<hkparam name="eventInfos" numelements="2"><hkobject><hkparam name="flags">0</hkparam></hkobject>
<hkobject><hkparam name="flags">0</hkparam></hkobject></hkparam>
<hkparam name="variableInitialValues">#0053</hkparam><hkparam name="stringData">#0054</hkparam></hkobject>
<hkobject name="#0053" class="hkbVariableValueSet">
<hkparam name="wordVariableValues" numelements="1"><hkobject><hkparam name="value">0</hkparam></hkobject></hkparam>
<hkparam name="quadVariableValues" numelements="0"></hkparam>
<hkparam name="variantVariableValues" numelements="0"></hkparam></hkobject>
<hkobject name="#0054" class="hkbBehaviorGraphStringData">
<hkparam name="eventNames" numelements="2"><hkcstring>attackStop</hkcstring><hkcstring>crossbowAttackStart</hkcstring></hkparam>
<hkparam name="attributeNames" numelements="0"></hkparam>
<hkparam name="variableNames" numelements="1"><hkcstring>iRightHandType</hkcstring></hkparam>
<hkparam name="characterPropertyNames" numelements="0"></hkparam></hkobject>
<hkobject name="#0055" class="hkbStateMachine">
<hkparam name="variableBindingSet">#0056</hkparam><hkparam name="userData">0</hkparam>
<hkparam name="name">TypeMachine</hkparam>
<hkparam name="startStateId">0</hkparam><hkparam name="states" numelements="3">#0057 #0058 #0064</hkparam>
<hkparam name="wildcardTransitions">null</hkparam></hkobject>
<hkobject name="#0064" class="hkbStateMachineStateInfo">
<hkparam name="variableBindingSet">null</hkparam><hkparam name="listeners" numelements="0"></hkparam>
<hkparam name="enterNotifyEvents">null</hkparam><hkparam name="exitNotifyEvents">null</hkparam>
<hkparam name="transitions">null</hkparam><hkparam name="generator">#0062</hkparam>
<hkparam name="name">State00</hkparam><hkparam name="stateId">13</hkparam>
<hkparam name="probability">1.000000</hkparam><hkparam name="enable">true</hkparam></hkobject>
<hkobject name="#0056" class="hkbVariableBindingSet">
<hkparam name="bindings" numelements="1"><hkobject><hkparam name="memberPath">startStateId</hkparam>
<hkparam name="variableIndex">0</hkparam><hkparam name="bitIndex">-1</hkparam>
<hkparam name="bindingType">BINDING_TYPE_VARIABLE</hkparam></hkobject></hkparam>
<hkparam name="indexOfBindingToEnable">-1</hkparam></hkobject>
<hkobject name="#0057" class="hkbStateMachineStateInfo">
<hkparam name="variableBindingSet">null</hkparam><hkparam name="listeners" numelements="0"></hkparam>
<hkparam name="enterNotifyEvents">null</hkparam><hkparam name="exitNotifyEvents">null</hkparam>
<hkparam name="transitions">#0059</hkparam><hkparam name="generator">#0061</hkparam>
<hkparam name="name">Zero</hkparam><hkparam name="stateId">0</hkparam>
<hkparam name="probability">1.000000</hkparam><hkparam name="enable">true</hkparam></hkobject>
<hkobject name="#0058" class="hkbStateMachineStateInfo">
<hkparam name="variableBindingSet">null</hkparam><hkparam name="listeners" numelements="0"></hkparam>
<hkparam name="enterNotifyEvents">null</hkparam><hkparam name="exitNotifyEvents">null</hkparam>
<hkparam name="transitions">null</hkparam><hkparam name="generator">#0062</hkparam>
<hkparam name="name">Crossbow</hkparam><hkparam name="stateId">12</hkparam>
<hkparam name="probability">1.000000</hkparam><hkparam name="enable">true</hkparam></hkobject>
<hkobject name="#0059" class="hkbStateMachineTransitionInfoArray">
<hkparam name="transitions" numelements="1"><hkobject>
<hkparam name="triggerInterval"><hkobject><hkparam name="enterEventId">-1</hkparam>
<hkparam name="exitEventId">-1</hkparam><hkparam name="enterTime">0.000000</hkparam>
<hkparam name="exitTime">0.000000</hkparam></hkobject></hkparam>
<hkparam name="initiateInterval"><hkobject><hkparam name="enterEventId">-1</hkparam>
<hkparam name="exitEventId">-1</hkparam><hkparam name="enterTime">0.000000</hkparam>
<hkparam name="exitTime">0.000000</hkparam></hkobject></hkparam>
<hkparam name="transition">null</hkparam><hkparam name="condition">#0060</hkparam>
<hkparam name="eventId">1</hkparam><hkparam name="toStateId">12</hkparam>
<hkparam name="fromNestedStateId">0</hkparam><hkparam name="toNestedStateId">0</hkparam>
<hkparam name="priority">0</hkparam><hkparam name="flags">0</hkparam></hkobject></hkparam></hkobject>
<hkobject name="#0060" class="hkbExpressionCondition">
<hkparam name="expression">(iRightHandType == 12)</hkparam></hkobject>
<hkobject name="#0063" class="hkbVariableBindingSet">
<hkparam name="bindings" numelements="1"><hkobject><hkparam name="memberPath">selectedGeneratorIndex</hkparam>
<hkparam name="variableIndex">0</hkparam><hkparam name="bitIndex">-1</hkparam>
<hkparam name="bindingType">BINDING_TYPE_VARIABLE</hkparam></hkobject></hkparam>
<hkparam name="indexOfBindingToEnable">-1</hkparam></hkobject>
<hkobject name="#0061" class="hkbManualSelectorGenerator">
<hkparam name="variableBindingSet">#0063</hkparam><hkparam name="userData">0</hkparam>
<hkparam name="name">TypeMSG</hkparam>
<hkparam name="generators" numelements="13">#0062 #0062 #0062 #0062 #0062 #0062 #0062 #0062 #0062 #0062 #0062 #0062 #0062</hkparam>
<hkparam name="selectedGeneratorIndex">0</hkparam><hkparam name="currentGeneratorIndex">0</hkparam></hkobject>
<hkobject name="#0062" class="hkbClipGenerator">
<hkparam name="variableBindingSet">null</hkparam><hkparam name="userData">0</hkparam>
<hkparam name="name">Idle</hkparam><hkparam name="animationName">Animations\\Idle.hkx</hkparam>
<hkparam name="triggers">null</hkparam><hkparam name="mode">MODE_LOOPING</hkparam></hkobject>
</hksection></hkpackfile>'''


class TestHumanoidGraphPatch:
    @pytest.fixture
    def graph(self, tmp_path):
        """The synthetic two-state graph, parsed."""
        p = tmp_path / 'g.xml'
        p.write_text(SYNTH_GRAPH, encoding='ascii')
        return HumanoidGraph(str(p))

    def test_vanilla_slot(self, graph):
        """The last vanilla type's generator in a selector or machine slot."""
        assert graph.vanilla_slot('TypeMSG') == '#0062'
        assert graph.vanilla_slot('TypeMachine') == '#0062'
        assert graph.vanilla_slot('NoSuchSlot') is None

    def test_tables_extend_in_place(self, graph):
        """Variables and events append once each and bump every count."""
        assert graph.add_variable('iGunClass') == 1
        assert graph.add_variable('iGunClass') == 1
        assert graph.add_event('TES4GunFireEnd') == 2
        assert graph.variables == ['iRightHandType', 'iGunClass']
        gdata = graph.of_class('hkbBehaviorGraphData')[0]
        assert gdata.find("hkparam[@name='variableInfos']").get('numelements') == '2'
        assert gdata.find("hkparam[@name='eventInfos']").get('numelements') == '3'

    def test_type_slots_gain_the_gun_entry(self, graph):
        """A selector gets a 14th generator; the vanilla leftover state 13
        (1HM_Readied_BehaviorGraph ships one) is overwritten, not skipped;
        a second pass leaves both alone."""
        names = graph.extend_type_slots(GUN_HAND_TYPE, {'TypeMachine': '#0061'})
        assert set(names) == {'TypeMSG', 'TypeMachine'}
        msg = graph.find('TypeMSG')
        assert len(graph.ref_list(msg, 'generators')) == 14
        sm = graph.find('TypeMachine')
        assert len(graph.ref_list(sm, 'states')) == 3
        st = graph.state_of(sm, GUN_HAND_TYPE)
        assert param_text(st, 'name') == 'TES4Type13_TypeMachine'
        assert param_text(st, 'generator') == '#0061'
        assert graph.extend_type_slots(GUN_HAND_TYPE, {}) == []
        assert param_text(st, 'generator') == '#0061'

    def test_leftover_state_clones_the_crossbow(self, graph):
        """Without a replacement the leftover takes the type-12 generator."""
        graph.extend_type_slots(GUN_HAND_TYPE, {})
        st = graph.state_of(graph.find('TypeMachine'), GUN_HAND_TYPE)
        assert param_text(st, 'generator') == '#0062'

    def test_conditions_widen_and_transitions_insert(self, graph):
        """`== 12` tests also accept 13; a conditioned transition lands first."""
        assert graph.widen_type_conditions(12, 13) == 1
        cond = graph.obj('#0060')
        assert param_text(cond, 'expression') == '((iRightHandType == 12) || (iRightHandType == 13))'
        st = graph.state_of(graph.find('TypeMachine'), 0)
        graph.add_transition(st, 'crossbowAttackStart', 13,
                             condition='iRightHandType == 13', priority=1, first=True)
        arr = graph.obj(param_text(st, 'transitions'))
        rows = arr.find("hkparam[@name='transitions']").findall('hkobject')
        assert len(rows) == 2 and param_text(rows[0], 'toStateId') == '13'
        assert param_text(rows[0], 'priority') == '1'
        assert param_text(graph.obj(param_text(rows[0], 'condition')), 'expression') == 'iRightHandType == 13'

    def test_splice_appends_builder_objects(self, graph):
        """Builder objects numbered from next_id() splice in without clashes."""
        for v in GUN_VARIABLES:
            graph.add_variable(v)
        for e in GUN_EVENTS:
            graph.add_event(e)
        gb = GunGraphBuilder(graph.events, graph.variables, graph.next_id(),
                             GunClips(rifle_manifest()))
        eq = equip_gen(gb, '2hr')
        before = len(graph.objs)
        graph.splice(gb.render(eq))
        assert len(graph.objs) > before
        assert graph.obj(eq.ref) is not None


class TestGunProfile:
    def test_profile_from_the_authored_binding(self):
        """Class/reload/attack indices, clip size, spread, skill and the gun's own projectile come off the WEAP DNAM."""
        rec ={'DNAM.FalloutAnimType': '5', 'DNAM.ReloadAnim': '2',
               'DNAM.AttackAnim': '38', 'DATA.ClipSize': '8',
               'DNAM.Flags1': '2', 'DNAM.MinSpread': '0.5', 'DNAM.Spread': '1.5', 'DNAM.Skill': '33',
               'DNAM.MinRange': '512', 'DNAM.MaxRange': '2000', 'DNAM.FireDelayMax': '0.25'}
        p = gun_profile(rec)
        assert p == {'class': 1, 'holster': 'WeaponBow', 'reload': 2, 'attack': 2, 'clip_size': 8,
                     'auto': 1, 'thrown': 0, 'hopper': 0, 'flight': 0, 'fuse': 0.0, 'dry_sound': '', 'sight_fov': 65.0,
                     'min_spread': 0.5, 'spread': 1.5, 'skill': 'guns',
                     'projectile': None, 'ammo': [], 'no_reload_jam': 0,
                     'aims_third': 1, 'aims_first': 1, 'ammo_use': 1, 'sight_usage': 0.0, 'casing': '',
                     'range': [512.0, 2000.0], 'fire_delay': [0.0, 0.25], 'pairs': 1}
        embedded = [gun_profile({**rec, 'DNAM.Flags1': flags})['pairs'] for flags in ('32', '128', '2')]
        assert embedded == [0, 0, 1]
        plasma = gun_profile({**rec, 'DNAM.Projectile': '01035EDA'}, 'FalloutNV.esm')
        assert plasma['projectile'] == {'id': '035EDA', 'file': 'FalloutNV.esm'}
        assert gun_profile({'DNAM.FalloutAnimType': '1'}) is None
        assert gun_profile({'DNAM.FalloutAnimType': '3'})['attack'] == -1

    def test_thrown_weapon_fires_its_own_hidden_round(self):
        """A grenade is class 1gt with its FO3 throw attack, no magazine, and one hidden AMMO naming its projectile."""
        class Writer:
            """Records what the converter adds."""
            def __init__(self):
                self.added = []
                self.masters = ['Skyrim.esm']

            def derive_formid(self, site, key):
                """A stable id per (site, key)."""
                return 0x01ABC000 if site == 'THROWN_AMMO' else 0

            def add_record(self, sig, data):
                """Keep the record."""
                self.added.append((sig, data))

        rec = {'FormID': '01000801', 'EditorID': 'WeapFrag', 'DNAM.FalloutAnimType': '10',
               'DNAM.AttackAnim': '109', 'DATA.ClipSize': '12', 'DNAM.Projectile': '01000900'}
        writer = Writer()
        p = gun_profile(rec, 'Fallout3.esm', writer)
        assert (p['class'], p['attack'], p['clip_size'], p['thrown']) == (5, 12, 0, 1)
        assert p['ammo'] == [{'id': 'ABC000', 'file': 'Fallout3.esm'}]
        add_thrown_ammo(rec, writer)
        (sig, data), = writer.added
        assert sig == 'AMMO' and data[:4] == b'AMMO' and b'TES4_WeapFrag_Thrown' in data
        assert struct.pack('<II', 0x01000900, 0x02) in data
        add_thrown_ammo({'DNAM.FalloutAnimType': '5'}, writer)
        assert len(writer.added) == 1

    def test_a_dlc_gun_names_the_master_that_owns_its_round(self, tmp_path):
        """A DLC gun firing the base game's ammo names the base game's file, or the runtime finds no round."""
        writer = SimpleNamespace(masters=['Skyrim.esm', 'FalloutNV.esm'])
        gun = {'FormID': '02000801', 'DNAM.FalloutAnimType': '3', 'DNAM.Projectile': '01000900', 'NAM0': '01020772'}
        override = {**gun, 'FormID': '01000802', 'DNAM.Projectile': '02000901'}
        path = write_gun_sidecar([gun, override], str(tmp_path), 'OldWorldBlues.esm', writer)
        guns = json.loads(Path(path).read_text(encoding='utf-8'))['guns']
        assert guns['000801']['file'] == guns['000802']['projectile']['file'] == 'OldWorldBlues.esm'
        assert guns['000801']['projectile'] == {'id': '000900', 'file': 'FalloutNV.esm'}
        assert guns['000801']['ammo'] == [{'id': '020772', 'file': 'FalloutNV.esm'}]
        assert guns['000802']['file'] == 'FalloutNV.esm'

    def test_a_fused_grenade_waits_and_carries_its_fuse(self):
        """A timer-only PROJ gets a positive proximity (Skyrim then holds its explosion) and the weapon its fuse."""
        frag = {'FormID': '01000900', 'EditorID': 'GrenadeFragProjectile', 'DATA.Flags': '6', 'DATA.Type': '2',
                'DATA.AltTriggerProximity': '0.0', 'DATA.AltTriggerTimer': '2.5'}
        mine = {'FormID': '01000901', 'EditorID': 'MineFragProjectile', 'DATA.Flags': '102', 'DATA.Type': '2',
                'DATA.AltTriggerProximity': '100.0', 'DATA.AltTriggerTimer': '3.0'}
        index_gun_projectiles({'PROJ': [frag, mine]})
        data = first_sub(convert_PROJ(frag)[24:], b'DATA')
        assert struct.unpack_from('<ff', data, 28) == (FUSE_PROXIMITY, 2.5)
        data = first_sub(convert_PROJ(mine)[24:], b'DATA')
        assert struct.unpack_from('<ff', data, 28) == (100.0, 3.0)
        grenade = {'DNAM.FalloutAnimType': '10', 'DNAM.Projectile': '01000900'}
        assert gun_profile(grenade)['fuse'] == 2.5
        assert gun_profile({'DNAM.FalloutAnimType': '11', 'DNAM.Projectile': '01000901'})['fuse'] == 0.0

    def test_only_a_lobber_flies_as_a_havok_body(self):
        """A grenade's round is a lobber, so it flies as a body; a throwing knife's missile flies on its own."""
        frag = {'FormID': '01000900', 'DATA.Flags': '6', 'DATA.Type': '2'}
        knife = {'FormID': '01000902', 'DATA.Flags': '2884', 'DATA.Type': '1'}
        index_gun_projectiles({'PROJ': [frag, knife]})
        assert gun_profile({'DNAM.FalloutAnimType': '10', 'DNAM.Projectile': '01000900'})['flight'] == 1
        assert gun_profile({'DNAM.FalloutAnimType': '13', 'DNAM.Projectile': '01000902'})['flight'] == 0
        assert gun_profile({'DNAM.FalloutAnimType': '5', 'DNAM.Projectile': '01000900'})['flight'] == 1

    def test_mines_carry_new_vegas_trigger_settings(self):
        """Only proximity PROJs are mines; the plugin's GMST beats its master's, and a missing one stays absent."""
        frag = {'FormID': '00000900', 'DATA.Flags': '6', 'DATA.Type': '2',
                'DATA.AltTriggerProximity': '0.0', 'DATA.AltTriggerTimer': '2.5'}
        mine = {'FormID': '01000901', 'DATA.Flags': '102', 'DATA.Type': '2',
                'DATA.AltTriggerProximity': '100.0', 'DATA.AltTriggerTimer': '3.0'}
        own = {'GMST': [{'EditorID': 'fMinesDelayMin', 'DATA.Value': '0.5'}], 'PROJ': [mine]}
        master = {'1': {'Signature': 'GMST', 'EditorID': 'fMinesDelayMin', 'DATA.Value': '0.2'},
                  '2': {'Signature': 'GMST', 'EditorID': 'fMineExteriorRadiusMult', 'DATA.Value': '1.6'},
                  '3': {'Signature': 'PROJ', **frag}}
        index_gun_projectiles(own, master)
        block = mine_block(lambda fid: 'Master.esm' if fid >> 24 == 0 else 'Plugin.esp')
        assert block == {'fMinesDelayMin': 0.5, 'fMineExteriorRadiusMult': 1.6,
                         'projectiles': [{'id': '000901', 'file': 'Plugin.esp', 'detonated': 0}]}

    def test_a_charge_waits_for_its_detonator(self):
        """C-4 (Explosion, Detonates, no Alt. Trigger) gets Skyrim's held explosion and the sidecar's mark."""
        charge = {'FormID': '01000902', 'DATA.Flags': '1026', 'DATA.Type': '2',
                  'DATA.AltTriggerProximity': '0.0', 'DATA.AltTriggerTimer': '1.0'}
        index_gun_projectiles({'PROJ': [charge]})
        data = first_sub(convert_PROJ(charge)[24:], b'DATA')
        assert struct.unpack_from('<HHf', data, 0)[0] == 6
        assert struct.unpack_from('<f', data, 28)[0] == FUSE_PROXIMITY
        assert mine_block(lambda fid: 'P.esm')['projectiles'] == [{'id': '000902', 'file': 'P.esm', 'detonated': 1}]


def test_spin_part_event_keeps_first_person_suffix_last():
    """A spin phase name goes before `_1st`, so the runtime still picks the first-person model."""
    assert spin_part_event('2hhattackspin', '_loop') == '2hhattackspin_loop'
    assert spin_part_event('2hhattackspin_1st', '_stop') == '2hhattackspin_stop_1st'


def test_spin_held_phase_loops_the_spin_clip_over_the_shot_timer():
    """Held, a spin attack loops its own `Fire`-to-`Loop` stretch (as Fallout's rewind does); the class' loop
    clip only times the shots, under a blend child that weighs on no bone.
    See: docs/commentary/asset_convert_falloutnv.md#spin-held-phase
    """
    stems = {'2hhaim': _entry('2hhaim'),
             '2hhattackspin': _entry('2hhattackspin', 2.5, keys={'fire': 0.967, 'loop': 1.633}),
             '2hhattackloop': _entry('2hhattackloop', 0.2)}
    gb = _builder(GunClips({'clips': list(stems.values()), 'anim_dir': gun_layout('OUT')['anim_dir'],
                            'classes': {s: classify_stem(s) for s in stems}}),
                  variables=[*BASE_VARS, 'fGunLoopSpeed'])
    gb.silent_weights = '#0009'
    root = ET.fromstring(gb.render(fire_machine(gb, '2hh')))
    clips = [o for o in root.find('hksection') if o.get('class') == 'hkbClipGenerator']
    held = next(o for o in clips if param_text(o, 'name').endswith('_Loop'))
    assert param_text(held, 'mode') == 'MODE_LOOPING'
    assert float(param_text(held, 'cropStartAmountLocalTime')) == pytest.approx(0.967)
    assert float(param_text(held, 'cropEndAmountLocalTime')) == pytest.approx(2.5 - 1.633)
    events = {g['name']: [e for _t, e in g['events']] for g in gb.generators}
    assert events[param_text(held, 'name')] == ['TES4GunSpinPass']
    machine = param_text(held, 'name')[:-len('_Loop')]
    assert 'arrowRelease' in events[f'{machine}_Shoot']
    assert 'arrowRelease' not in events[f'{machine}_ShotIdle']
    children = [o for o in root.find('hksection') if o.get('class') == 'hkbBlenderGeneratorChild']
    assert any(param_text(c, 'boneWeights') == '#0009' for c in children)


def test_spin_up_fires_nothing_and_a_release_stops_without_the_clip_end():
    """The spin-up carries no shot and ends at `Fire`; nothing plays the spin clip past its `Loop` key.
    See: docs/commentary/asset_convert_falloutnv.md#spin-release
    """
    stems = {'2hhaim': _entry('2hhaim'),
             '2hhattackspin': _entry('2hhattackspin', 2.5, keys={'fire': 0.967, 'loop': 1.633}),
             '2hhattackloop': _entry('2hhattackloop', 0.2)}
    gb = _builder(GunClips({'clips': list(stems.values()), 'anim_dir': gun_layout('OUT')['anim_dir'],
                            'classes': {s: classify_stem(s) for s in stems}}),
                  variables=[*BASE_VARS, 'fGunLoopSpeed'])
    root = ET.fromstring(gb.render(fire_machine(gb, '2hh')))
    spins = [o for o in root.find('hksection') if o.get('class') == 'hkbClipGenerator'
             and param_text(o, 'animationName').endswith('2hhattackspin.hkx')]
    events = {g['name']: [e for _t, e in g['events']] for g in gb.generators}
    up = next(o for o in spins if param_text(o, 'name').endswith('_Up'))
    assert float(param_text(up, 'cropEndAmountLocalTime')) == pytest.approx(2.5 - 0.967)
    assert 'arrowRelease' not in events[param_text(up, 'name')]
    assert 'TES4GunSpinFire' in events[param_text(up, 'name')]
    assert all(float(param_text(o, 'cropEndAmountLocalTime')) >= 2.5 - 1.633 - 1e-6 for o in spins)
    stop = [n for n, ev in events.items() if n.split('_Stop')[0] != n and 'TES4GunFireEnd' in ev]
    assert stop


def test_attack_blend_lengths_are_split_by_attack():
    """The commonest blend is any gun's; an attack keyed with another length gets its own condition, tried first."""
    manifest = rifle_manifest()
    for entry in manifest['clips']:
        if entry['stem'] == '2hrattack3':
            entry['blend'] = {'in': 0.4}
    blends = attack_blends(_builder(GunClips(manifest)), 'gun')
    attack3 = f'iGunAttack == {ATTACK_ACTIONS.index("attack3")}'
    assert blends[0][1:] == ('gun', 1)
    assert [(attack3 in cond, priority) for _, cond, priority in blends[1:]] == [(True, 2)]
