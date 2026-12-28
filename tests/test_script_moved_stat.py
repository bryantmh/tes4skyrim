"""A STAT whose every placement a script moves ships as MSTT, so TranslateTo carries its collision.

Arkngthand's gate halves (`arkn_door00`/`01`) are STATs the crank's script
turns; as STATs their closed collision blocked the gap they turn through.

See: docs/commentary/asset_convert_collision.md#script-moved-stat-mstt
"""
from types import SimpleNamespace

from asset_convert.nif.door_anim_morrowind import keyframe_moved_body
from asset_convert.nif.nifcore import NifFormat
from tes5_import.record_types import items, moved_twins
from tes5_import.record_types import script_moved

_SCRIPT = ('---RECORD_BEGIN---\nSignature=SCPT\nFormID=00584DFE\nEditorID=Arkn_doors\n'
           'SCTX=begin Arkn_doors\\r\\n\\tRotate X 20\\r\\n\\tArkn_door00->Rotate Z -10\\r\\n'
           '\\t;Shared_wall->Rotate Z 10\\r\\n\\tShared_wall->Rotate Z 10\\r\\nend Arkn_doors\\r\\n\n'
           '---RECORD_END---\n')


def _stat(fid, edid):
    """A STAT export record."""
    return {'Signature': 'STAT', 'FormID': fid, 'RecordFlags': '0', 'EditorID': edid,
            'Model.MODL': 'd\\door_dwrv_main00.nif'}


def _by_type():
    """Two moved bases: one placed once, one shared by two placements."""
    return {'STAT': [_stat('00C51701', 'arkn_door00'), _stat('00AAAAAA', 'shared_wall')],
            'REFR': [{'FormID': '0095F37C', 'NAME': '00C51701'},
                     {'FormID': '00000001', 'NAME': '00AAAAAA'},
                     {'FormID': '00000002', 'NAME': '00AAAAAA'}]}


def test_only_a_base_every_placement_of_which_moves_is_registered(tmp_path):
    """The once-placed gate half qualifies; the base with an unmoved second placement does not."""
    (tmp_path / 'SCPT.txt').write_text(_SCRIPT, encoding='utf-8')
    assert script_moved.register_script_moved_statics(_by_type(), str(tmp_path)) == 1
    assert script_moved.is_script_moved('00c51701')
    assert not script_moved.is_script_moved('00AAAAAA')


def test_registered_stat_is_written_as_mstt(tmp_path, monkeypatch):
    """convert_STAT retypes the moved base and keeps its FormID; others stay STAT."""
    (tmp_path / 'SCPT.txt').write_text(_SCRIPT, encoding='utf-8')
    script_moved.register_script_moved_statics(_by_type(), str(tmp_path))
    monkeypatch.setattr(items, 'get_mesh_physics_flags', lambda _k: 0)
    assert items.convert_STAT(_stat('00C51701', 'arkn_door00'))[:4] == b'MSTT'
    assert items.convert_STAT(_stat('00AAAAAA', 'shared_wall'))[:4] == b'STAT'


def test_a_placement_the_export_marks_moved_counts(tmp_path):
    """Redguard's carriers move by translated Papyrus no SCPT names: the export marks them `ScriptMoved=1`."""
    by_type = {'STAT': [_stat('00BD66F0', 'RG_ISLAND_BOAT2UP')],
               'REFR': [{'FormID': '006D009C', 'NAME': '00BD66F0', 'ScriptMoved': '1'}]}
    assert script_moved.register_script_moved_statics(by_type, str(tmp_path)) == 1
    assert script_moved.is_script_moved('00BD66F0')


def test_a_base_moved_in_places_gets_a_twin_for_those(tmp_path, monkeypatch):
    """Nehrim's bridge pieces: the placements a script names stand on a movable twin, the others on the STAT."""
    (tmp_path / 'SCPT.txt').write_text(_SCRIPT.replace('Shared_wall', 'WallRef'), encoding='utf-8')
    by_type = _by_type()
    by_type['REFR'][1]['EditorID'] = 'WallRef'
    monkeypatch.setattr(script_moved, 'has_body', lambda _model, _roots: True)
    written = []
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x01ABCDEF, add_record=lambda sig, rec: written.append((sig, rec)))
    assert moved_twins.register_moved_twins(by_type, str(tmp_path), writer, []) == 1
    assert moved_twins.moved_twin(by_type['REFR'][1]) == 0x01ABCDEF
    assert not moved_twins.moved_twin(by_type['REFR'][2]) and not moved_twins.moved_twin(by_type['REFR'][0])
    assert written[0][0] == 'MSTT' and b'door_dwrv_main00_moved.nif' in written[0][1]


def test_a_marked_placement_of_a_shared_base_gets_a_twin(tmp_path):
    """Redguard's rack gate shares its base with a sealed door: the export's mark alone gives it the twin."""
    stats = {'0A': {'Model.MODL': 'ctdoorc1.nif'}}
    refs = [{'FormID': '01', 'NAME': '0A', 'ScriptMoved': '1'}, {'FormID': '02', 'NAME': '0A'}]
    assert script_moved.moved_among_others(set(), stats, refs, []) == {'0A': ['01']}
    assert not script_moved.moved_among_others({'gate'}, stats, [{**refs[0], 'ScriptMoved': '', 'EditorID': 'Gate'},
                                                                refs[1]], [])


def test_an_activator_a_script_moves_names_the_twin_mesh(tmp_path, monkeypatch):
    """A lift named by a script and a wheel turning itself take the twin; a still activator keeps its mesh."""
    script = '---RECORD_BEGIN---\nSignature=SCPT\nFormID=%s\nSCTX=begin GameMode\\r\\n%s\\r\\nend\n---RECORD_END---\n'
    (tmp_path / 'SCPT.txt').write_text(script % ('00000009', 'LiftRef.SetPos Z 5') + script % ('00000008', 'Rotate Z 5'),
                                       encoding='utf-8')
    monkeypatch.setattr(moved_twins, 'has_body', lambda _model, _roots: True)
    lift, wheel, still = ({'FormID': fid, 'SCRI': scri, 'Model.MODL': 'd\\lift.nif'}
                          for fid, scri in (('00000001', ''), ('00000002', '00000008'), ('00000003', '00000009')))
    by_type = {'ACTI': [lift, wheel, still], 'REFR': [{'FormID': '00000011', 'NAME': '00000001', 'EditorID': 'LiftRef'}]}
    assert moved_twins.register_moved_twins(by_type, str(tmp_path), None, []) == 2
    assert [moved_twins.activator_model(rec) for rec in (lift, wheel, still)] == [
        'd\\lift_moved.nif', 'd\\lift_moved.nif', 'd\\lift.nif']


def test_a_moved_static_body_becomes_keyframed():
    """A static root body (motion 5) turns keyframed (4, ANIMSTATIC, flags 137, BSX animated); a keyframed one stays."""
    filt = SimpleNamespace(layer=1)
    body = SimpleNamespace(motion_system=5, quality_type=0, havok_col_filter=filt)
    bsx = NifFormat.BSXFlags()
    bsx.integer_data = 130
    root = SimpleNamespace(collision_object=SimpleNamespace(flags=129, body=body), extra_data_list=[bsx])
    data = SimpleNamespace(roots=[root])
    assert keyframe_moved_body(data)
    assert (body.motion_system, filt.layer, root.collision_object.flags, bsx.integer_data) == (4, 2, 137, 131)
    assert not keyframe_moved_body(data)
