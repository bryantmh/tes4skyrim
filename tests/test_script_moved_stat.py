"""A STAT whose every placement a script moves ships as MSTT, so TranslateTo carries its collision.

Arkngthand's gate halves (`arkn_door00`/`01`) are STATs the crank's script
turns; as STATs their closed collision blocked the gap they turn through.

See: docs/commentary/asset_convert_collision.md#script-moved-stat-mstt
"""
from types import SimpleNamespace

from asset_convert.nif.door_anim_morrowind import keyframe_moved_body
from asset_convert.nif.nifcore import NifFormat
from tes5_import.record_types import items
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
