"""Morrowind creature split: bipedal layering, multi-action groups, source folders.

See: docs/commentary/tes4_export_morrowind.md#bipedal-creatures
"""

import os
import numpy as np
import pytest

from asset_convert.havok import creature_split_morrowind as split
from asset_convert.havok.behavior_clips import cast_with_a_swing
from asset_convert.havok.creature_pipeline import _creature_folders
from asset_convert.nif.nifcore import NifFormat


def _write_crea(export_dir, records):
    """Write CREA.txt holding `records` (dicts of KEY=VALUE lines)."""
    lines = []
    for rec in records:
        lines.append('---RECORD_BEGIN---')
        lines.extend(f'{k}={v}' for k, v in rec.items())
        lines.append('---RECORD_END---')
    (export_dir / 'CREA.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')


SKELETON = {'Signature': 'CREA', 'EditorID': 'skeleton', 'ACBS.Flags': '5',
            'Model.MODL': 'r\\\\skeleton\\\\skeleton.nif', 'NIFZCount': '1',
            'NIFZ[0]': 'skeleton_body.nif', 'MorrowindModel': 'r\\\\Skeleton.NIF'}


def test_weapon_group_is_cut_into_equip_and_attack_clips():
    """A weapon group yields stance-prefixed equip, unequip and attack clips, the attack hitting at `<a> hit`."""
    events = {'equip start': 1.0, 'equip stop': 1.5, 'chop start': 2.0,
              'chop hit': 2.8, 'chop large follow stop': 3.2,
              'unequip start': 4.0, 'unequip stop': 4.4}
    plan = split._plan({'weapononehand': events}, known_only=True)
    assert sorted(plan) == ['onehandattackchop', 'onehandequip', 'onehandunequip']
    span, chop = plan['onehandattackchop']
    assert span == (2.0, 3.2, False)
    assert chop['hit'] == 2.8


def test_bow_shoot_carries_attach_hold_and_release():
    """The bow's shoot segment keeps Morrowind's attach, max-attack and release moments as Oblivion's bow keys."""
    events = {'shoot start': 1.0, 'shoot attach': 1.3, 'shoot max attack': 1.8,
              'shoot min hit': 1.85, 'shoot release': 1.9, 'shoot follow stop': 2.4}
    plan = split._plan({'bowandarrow': events}, known_only=True)
    span, shoot = plan['bowattackshoot']
    assert span == (1.0, 2.4, False)
    assert (shoot['attach'], shoot['hold'], shoot['release']) == (1.3, 1.8, 1.9)


def test_spellcast_segments_hit_at_release():
    """Each spellcast delivery becomes a cast clip hitting at its release."""
    events = {'target start': 5.0, 'target release': 5.9, 'target stop': 7.0,
              'self start': 1.0, 'self release': 1.5, 'self stop': 2.0}
    plan = split._plan({'spellcast': events}, known_only=False)
    assert plan['casttarget'][1]['hit'] == 5.9
    assert plan['castself'][0] == (1.0, 2.0, False)


def test_known_only_drops_groups_no_claim_table_reads():
    """The base layer keeps only mapped groups; a creature's own file keeps all."""
    plain = {'start': 0.0, 'stop': 1.0}
    plan = split._plan({'idle': plain, 'sneakforward': plain, 'idle1h': plain},
                       known_only=True)
    assert sorted(plan) == ['idle', 'onehandidle']
    assert 'sneakforward' in split._plan({'sneakforward': plain}, known_only=False)


def test_sources_carry_body_name_and_bipedal_flag(tmp_path):
    """A source is bipedal when any record using it is, and keeps its NIFZ body name."""
    _write_crea(tmp_path, [SKELETON, dict(SKELETON, **{'ACBS.Flags': '4'})])
    assert split._sources(tmp_path) == {
        'r\\Skeleton.NIF': ('r/skeleton', 'skeleton_body.nif', True)}
    assert split.source_dirs(tmp_path) == {'r'}


def test_source_folder_is_not_a_creature(tmp_path):
    """A folder holding a source model named skeleton.nif is not claimed as a creature."""
    _write_crea(tmp_path, [SKELETON])
    meshes = tmp_path / 'meshes'
    for folder, files in (('r', ('skeleton.nif', 'xskeleton.kf')),
                          (os.path.join('r', 'skeleton'), ('skeleton.nif', 'idle.kf'))):
        (meshes / folder).mkdir(parents=True, exist_ok=True)
        for name in files:
            (meshes / folder / name).write_bytes(b'')
    found = _creature_folders(str(tmp_path), str(meshes), None, lambda _m: None)
    assert [name for _dir, name, _ref in found] == ['skeleton']


def _animated_model(path, keys):
    """A TES3 rig whose bone keeps moving after a possible held Idle."""
    data = NifFormat.Data(version=0x04000002)
    root, bone = NifFormat.NiNode(), NifFormat.NiNode()
    root.name, bone.name = b'Bip01', b'Bone'
    bone.translation.y = 4.0
    root.add_child(bone)
    controller = NifFormat.NiKeyframeController()
    controller.target = bone
    controller.start_time, controller.stop_time = 0.0, 1.0
    controller.data = NifFormat.NiKeyframeData()
    channel = controller.data.translations
    channel.interpolation = 1
    channel.num_keys = 2
    channel.keys.update_size()
    channel.keys[0].time, channel.keys[1].time = 0.0, 1.0
    channel.keys[1].value.x = 30.0
    bone.add_controller(controller)
    text = NifFormat.NiTextKeyExtraData()
    text.num_text_keys = len(keys)
    text.text_keys.update_size()
    for row, (time, value) in zip(text.text_keys, keys):
        row.time, row.value = time, value.encode('ascii')
    root.add_extra_data(text)
    data.roots = [root]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('wb') as stream:
        data.write(stream)


def _split_idle(tmp_path, keys):
    from asset_convert.havok.behavior_clips import classify_clips
    from asset_convert.havok.kf_decode import decode_kf
    model = tmp_path / 'source.nif'
    _animated_model(model, keys)
    folder = tmp_path / 'creature'
    split.split_creature(model, str(folder), 'body.nif')
    idle = classify_clips(str(folder))['idle']
    assert idle is not None
    return decode_kf(idle)[0], folder


def test_held_idle_samples_only_its_authored_instant(tmp_path):
    idle, _ = _split_idle(tmp_path, [(0.5, 'Idle: Start'), (0.5, 'Idle: Stop'),
                                   (0.6, 'Idle2: Start'), (1.0, 'Idle2: Stop')])
    assert idle.duration > 0 and idle.cycle_type == split.CYCLE_LOOP
    track = next(t for t in idle.tracks if t.bone == 'Bone')
    np.testing.assert_allclose(track.translations, [[15.0, 0.0, 0.0]] * 2)


def test_numbered_idle_uses_its_authored_loop_and_keeps_original(tmp_path):
    idle, folder = _split_idle(tmp_path, [(0.0, 'Idle2: Start'),
        (0.2, 'Idle2: Loop Start'), (0.8, 'Idle2: Loop Stop'), (1.0, 'Idle2: Stop')])
    assert idle.duration == pytest.approx(0.6)
    assert idle.cycle_type == split.CYCLE_LOOP and (folder / 'idle2.kf').is_file()
    track = next(t for t in idle.tracks if t.bone == 'Bone')
    np.testing.assert_allclose(track.translations[[0, -1], 0], [6.0, 24.0], atol=1e-5)


def test_numbered_one_shot_gets_reference_pose_not_a_looping_gesture(tmp_path):
    from asset_convert.havok.hkx_anim import clip_to_animation_data
    idle, folder = _split_idle(tmp_path, [(0.0, 'Idle2: Start'), (1.0, 'Idle2: Stop')])
    assert idle.tracks == [] and (folder / 'idle2.kf').is_file()
    pose = {'Bone': ((2.0, 4.0, 6.0), (1.0, 0.0, 0.0, 0.0), 1.0)}
    animation = clip_to_animation_data(idle, ['Bone'], pose)
    np.testing.assert_allclose(animation.tracks[0].translations, [[2.0, 4.0, 6.0]] * 2)


def test_authored_base_idle_keeps_priority_over_numbered_loop(tmp_path):
    idle, _ = _split_idle(tmp_path, [(0.0, 'Idle: Start'), (0.5, 'Idle: Stop'),
        (0.5, 'Idle2: Start'), (0.6, 'Idle2: Loop Start'),
        (0.9, 'Idle2: Loop Stop'), (1.0, 'Idle2: Stop')])
    assert idle.duration == pytest.approx(0.5)


def test_missing_idle_fails_before_creature_project_outputs(tmp_path):
    from asset_convert.havok.hkx_behavior import generate_creature_project
    model, folder = tmp_path / 'source.nif', tmp_path / 'creature'
    _animated_model(model, [(0.0, 'WalkForward: Start'), (1.0, 'WalkForward: Stop')])
    split.split_creature(model, str(folder), 'body.nif')
    with pytest.raises(ValueError, match='no idle clip: .*available clips: forward.kf'):
        generate_creature_project(str(folder), 'creature', str(tmp_path / 'output'))
    assert not (tmp_path / 'output').exists()


def test_scoped_creature_split_leaves_other_sources_untouched(tmp_path):
    """A scoped split writes only the named creature, under the output root; an explicit repair redoes it whatever the dates."""
    meshes = tmp_path / 'meshes'
    records = []
    for name in ('wanted', 'other'):
        _animated_model(meshes / f'{name}.nif', [(0.0, 'Idle: Start'), (0.0, 'Idle: Stop')])
        records.append({'MorrowindModel': f'{name}.nif',
                        'Model.MODL': f'{name}/skeleton.nif', 'NIFZ[0]': 'body.nif'})
    _write_crea(tmp_path, records)
    out = tmp_path / '_generated' / 'meshes'
    assert split.split_creatures(tmp_path, meshes, out, workers=1, names=['wanted']) == 1
    assert (out / 'wanted' / 'idle.kf').is_file()
    assert not (out / 'other').exists() and not (meshes / 'wanted').exists()
    (out / 'wanted' / 'idle.kf').unlink()
    assert split.split_creatures(tmp_path, meshes, out, workers=1, names=['wanted']) == 1
    assert (out / 'wanted' / 'idle.kf').is_file()
    assert not (out / 'other').exists()


def test_a_rig_without_a_cast_clip_casts_with_its_first_plain_attack():
    """The cast is the first swing that is no power attack; an authored cast clip is left alone."""
    clips = {'cast': {}, 'attacks': ['r/attackpower.kf', 'r/attackleft.kf', 'r/attackright.kf']}
    cast_with_a_swing(clips)
    assert clips['cast'] == {'Target': 'r/attackleft.kf'} and clips['cast_at_start']
    authored = {'cast': {'Self': 'r/castself.kf'}, 'attacks': ['r/attackleft.kf']}
    cast_with_a_swing(authored)
    assert authored['cast'] == {'Self': 'r/castself.kf'} and 'cast_at_start' not in authored


def _wrapped_triangle(bone, x):
    """A one-triangle shape at `x` under `bone`, inside a node named as Morrowind's exporter names every one."""
    wrap, shape = NifFormat.NiNode(), NifFormat.NiTriShape()
    wrap.name, shape.name = b'__NDL_MultiMtl_Node', b'part'
    wrap.translation.x = x
    data = shape.data = NifFormat.NiTriShapeData()
    data.num_vertices, data.has_vertices = 3, True
    data.vertices.update_size()
    data.set_triangles([(0, 1, 2)])
    wrap.add_child(shape)
    bone.add_child(wrap)
    return shape


def test_a_rigid_part_binds_past_nodes_that_share_a_name():
    """Two parts in same-named wrappers go to their own bones, the wrapper's offset baked in."""
    root, data = NifFormat.NiNode(), NifFormat.Data()
    shapes = []
    for name, x in ((b'left', 5.0), (b'right', 7.0)):
        bone = NifFormat.NiNode()
        bone.name = name
        root.add_child(bone)
        shapes.append(_wrapped_triangle(bone, x))
    data.roots = [root]
    assert split._skin_rigid_parts(data) == 2
    assert [s.skin_instance.bones[0].name for s in shapes] == [b'left', b'right']
    assert [s.data.vertices[0].x for s in shapes] == [5.0, 7.0]


def _gated_emitter(root, keys, flags=0):
    """A particle system under a node whose NiVisController holds `keys` ((time, shown) pairs)."""
    node, ctrl, block = NifFormat.NiNode(), NifFormat.NiVisController(), NifFormat.NiAutoNormalParticles()
    node.flags = flags
    data = ctrl.data = NifFormat.NiVisData()
    data.num_keys = len(keys)
    data.keys.update_size()
    for row, (time, shown) in zip(data.keys, keys):
        row.time, row.value = time, int(shown)
    node.add_controller(ctrl)
    node.add_child(block)
    root.add_child(node)
    return block


def test_an_emitter_off_through_idle_rests_hidden():
    """An attack's puff rests; one shown during Idle burns on; without an Idle group the hidden bit decides."""
    root, data = NifFormat.NiNode(), NifFormat.Data()
    data.roots = [root]
    puff = _gated_emitter(root, [(0.0, False), (5.0, True), (6.0, False)])
    jet = _gated_emitter(root, [(0.0, False), (1.5, True), (3.0, False)], flags=1)
    assert split._rest_emitters(data, {'start': 1.0, 'stop': 2.0}) == 1
    assert (puff.flags & 1, jet.flags & 1) == (1, 0)
    assert split._rest_emitters(data, {}) == 1 and jet.flags & 1
