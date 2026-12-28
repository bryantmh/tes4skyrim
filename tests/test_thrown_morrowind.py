"""Morrowind thrown weapons: crossbow, hidden round, projectile, guns sidecar, and the clips they play."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest

from asset_convert import paths
from asset_convert.havok.clip_retarget import compose, hold_track, lay_over, quat_wxyz_to_mat, source_locals
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from asset_convert.havok.creature_split_morrowind import segment_clips, write_skeleton
from asset_convert.havok.npc_anim_morrowind import morrowind_rig
from asset_convert.havok import thrown_source
from asset_convert.havok.gun_anim_falloutnv import VIEWS as FALLOUT_VIEWS
from asset_convert.havok.gun_anim_falloutnv import gun_rig, retarget_gun_clip
from asset_convert.havok.thrown_morrowind import (MARKERS, SEGMENTS, SKYRIM_FIST, VIEWS, extract_new_vegas_clips,
                                                  fist_frame, morrowind_grip, new_vegas_hold, new_vegas_target,
                                                  retarget_view)
from asset_convert.havok.thrown_source import THROW_ANIMS_KEY, THROW_MORROWIND, THROW_NEW_VEGAS
from asset_convert.sources.morrowind_assets import resolve_mesh
from output_layout import assets_for
from asset_convert.character.wearable_plan import build_weapon_prns
from tes5_import.base.equivalents import WEAPON_ANIM_CROSSBOW
from tes5_import.record_types.equipment import convert_WEAP
from tes5_import.record_types.thrown_morrowind import (THROWN_FLAGS, add_thrown_round, thrown_profile,
                                                       write_thrown_sidecar)

DART = {'FormID': '0067BAE6', 'EditorID': 'steel dart', 'FULL': 'Steel Dart',
        'Model.MODL': 'w\\W_Steel_dart.NIF', 'DATA.Type': '0', 'DATA.Speed': '1.0', 'DATA.Reach': '1.0',
        'MorrowindWeaponType': '11', 'DATA.Value': '3', 'DATA.Weight': '0.1', 'DATA.Damage': '5'}
SWORD = {**DART, 'EditorID': 'iron sword', 'MorrowindWeaponType': '1'}


class Writer:
    """Records what the converter adds, with a stable id per derive_formid site."""

    def __init__(self):
        self.added = []
        self.masters = ['Skyrim.esm']

    def derive_formid(self, site, _key):
        """0x01ABC000 for the hidden round, 0x01ABC001 for its projectile, 0x01ABC002 otherwise."""
        return {'THROWN_AMMO': 0x01ABC000, 'THROWN_PROJ': 0x01ABC001}.get(site, 0x01ABC002)

    def add_record(self, sig, data):
        """Keep the record."""
        self.added.append((sig, data))


def subrecord(record: bytes, sig: bytes) -> bytes:
    """The first `sig` subrecord's payload in a packed record."""
    at = 24
    while at < len(record):
        size = struct.unpack_from('<H', record, at + 4)[0]
        if record[at:at + 4] == sig:
            return record[at + 6:at + 6 + size]
        at += 6 + size
    raise KeyError(sig)


def test_a_dart_is_a_crossbow_that_adds_its_round_and_projectile():
    """The WEAP takes the Crossbow anim type; its hidden round names a supersonic arrow with the dart's model."""
    writer = Writer()
    weap = convert_WEAP(dict(DART), writer)
    assert subrecord(weap, b'DNAM')[0] == WEAPON_ANIM_CROSSBOW
    added = dict(writer.added)
    proj, ammo = added['PROJ'], added['AMMO']
    assert struct.unpack_from('<HH', subrecord(proj, b'DATA')) == (THROWN_FLAGS, 0x40)
    assert subrecord(proj, b'MODL').rstrip(b'\0').lower().endswith(b'w_steel_dart.nif')
    assert struct.unpack_from('<IIf', subrecord(ammo, b'DATA')) == (0x01ABC001, 0x02, 0.0)


def test_other_weapons_add_nothing():
    """A Morrowind sword keeps its melee type and adds no round."""
    writer = Writer()
    weap = convert_WEAP(dict(SWORD), writer)
    assert subrecord(weap, b'DNAM')[0] != WEAPON_ANIM_CROSSBOW
    add_thrown_round(SWORD, writer)
    assert [sig for sig, _ in writer.added] == ['STAT']


def test_the_sidecar_plays_new_vegas_thrown_class_under_hand_type_14(tmp_path):
    """Class 1gt, attackthrow, no magazine, no Havok flight, the hidden round as its only ammo."""
    p = thrown_profile(DART, 'Morrowind.esm', Writer())
    assert (p['class'], p['attack'], p['hand_type']) == (5, 12, 14)
    assert (p['thrown'], p['flight'], p['clip_size'], p['fuse']) == (1, 0, 0, 0.0)
    assert p['ammo'] == [{'id': 'ABC000', 'file': 'Morrowind.esm'}]
    path = write_thrown_sidecar([DART, SWORD], str(tmp_path), 'Morrowind.esm', Writer())
    doc = json.loads(open(path, encoding='utf-8').read())
    assert list(doc['guns']) == ['67BAE6'] and doc['source'] == 'Morrowind.esm'
    assert write_thrown_sidecar([SWORD], str(tmp_path), 'Other.esp', Writer()) == ''


def test_a_thrown_weapon_is_held_but_never_takes_a_shared_model(tmp_path):
    """Type 11 hangs on the hand node; a model a dagger also uses keeps the dagger's sheath, in either order."""
    def weap(model, kind):
        return f'---RECORD_BEGIN---\nModel.MODL={model}\nMorrowindWeaponType={kind}\n---RECORD_END---\n'
    (tmp_path / 'WEAP.txt').write_text(weap('w/dart.nif', 11) + weap('w/knife.nif', 11) + weap('w/knife.nif', 0)
                                       + weap('w/dagger.nif', 0) + weap('w/dagger.nif', 11), encoding='utf-8')
    assert build_weapon_prns(tmp_path) == {'w/dart.nif': 'Weapon', 'w/knife.nif': 'WeaponDagger',
                                           'w/dagger.nif': 'WeaponDagger'}


def test_the_thrown_clips_hold_the_weapon_as_morrowind_does():
    """Skyrim's Weapon bone follows Morrowind's Weapon Bone through the throw in both views; forward at release."""
    roots = [Path(assets_for('export/Morrowind.esm')) / 'meshes']
    for view in VIEWS:
        nif, kf = (resolve_mesh(roots, n, paths.EXPORT) for n in view[:2])
        if nif is None or kf is None:
            pytest.skip('no Morrowind.esm export')
        skeleton, root = write_skeleton(nif, str(Path('temp') / 'test_thrown_grip' / (view[2] or 'third')))
        rig = morrowind_rig(skeleton, view[3])
        clip = segment_clips(kf, root, 'throwweapon', SEGMENTS, MARKERS)['1gtattackthrow']
        out = retarget_view(clip, rig, bool(view[2]))
        src, dst = rig['src'], rig['dst']
        for f in range(len(clip.times)):
            local = dst.local.copy()
            for tr in out.tracks:
                i = dst.index[tr.bone]
                t = tr.translations[f] if tr.translations is not None else dst.local[i][3, :3]
                local[i] = compose(t, quat_wxyz_to_mat(tr.rotations[f]))
            mine = dst.fk(local)[dst.index['Weapon']][1, :3]
            theirs = src.fk(source_locals(clip, src, f))[src.index['Weapon Bone']][1, :3]
            assert np.dot(mine, theirs) > 0.999


@pytest.mark.parametrize('rel, wanted', [
    ('meshes\\characters\\_male\\1gtattackthrow8.kf', '_male\\1gtattackthrow.kf'),
    ('meshes\\characters\\_male\\sneak1gtattackthrow8.kf', '_male\\sneak1gtattackthrow.kf'),
    ('meshes\\characters\\_1stperson\\1gtequip.kf', '_1stperson\\1gtequip.kf'),
    ('meshes\\characters\\_male\\locomotion\\1gtturnleft.kf', '_male\\locomotion\\1gtturnleft.kf'),
    ('meshes\\characters\\_1stperson\\locomotion\\mtforward.kf', '_1stperson\\locomotion\\mtforward.kf'),
    ('meshes\\characters\\_male\\skeleton.nif', '_male\\skeleton.nif'),
    ('meshes\\characters\\_1stperson\\1gthandgrip1.kf', '_1stperson\\1gthandgrip1.kf'),
    ('meshes\\characters\\_male\\1gthandgrip2.kf', None),
    ('meshes\\characters\\_male\\1gtattackthrow.kf', None),
    ('meshes\\characters\\_male\\1gtattackthrow7.kf', None),
    ('meshes\\characters\\_male\\2hrattack.kf', None),
    ('meshes\\characters\\_male\\idleanims\\1gtaim.kf', None),
])
def test_new_vegas_gives_its_knife_throw_and_no_other(rel, wanted):
    """The knife throw is stored as the plain throw; grenade, spear and hatchet throws and other classes stay out."""
    assert new_vegas_target(rel) == (None if wanted is None else str(Path(wanted)))


def test_a_grip_holds_only_the_bones_it_outranks():
    """The grip's pose replaces a lower-priority track and fills a missing one; an equal or higher track stays."""
    def tracks(w, frames, bones):
        return [BoneTrack(bone=b, priority=p, rotations=np.tile([w, 0.0, 0.0, 0.0], (frames, 1))) for b, p in bones]
    clip = DecodedClip('aim', 0.1, 0, 1.0, times=np.zeros(3),
                       tracks=tracks(1.0, 3, (('Finger', 30), ('Arm', 45), ('Hand', 60))))
    grip = DecodedClip('grip', 0.1, 0, 1.0, times=np.zeros(1),
                       tracks=tracks(-1.0, 1, (('Finger', 56), ('Arm', 45), ('Hand', 56), ('Thumb', 56))))
    assert lay_over(clip, grip) == 2
    held = {t.bone: t.rotations[:, 0].tolist() for t in clip.tracks}
    assert held == {'Arm': [1.0] * 3, 'Hand': [1.0] * 3, 'Finger': [-1.0] * 3, 'Thumb': [-1.0] * 3}


def test_the_choice_and_an_install_decide_the_source(monkeypatch):
    """New Vegas's archive when chosen or unanswered and installed; Morrowind's own otherwise."""
    monkeypatch.setattr(thrown_source, 'new_vegas_archive', lambda _root: 'Fallout - Meshes.bsa')
    assert thrown_source.throw_source({}, 'export') == 'Fallout - Meshes.bsa'
    assert thrown_source.throw_source({THROW_ANIMS_KEY: THROW_MORROWIND}, 'export') is None
    monkeypatch.setattr(thrown_source, 'new_vegas_archive', lambda _root: None)
    assert thrown_source.throw_source({THROW_ANIMS_KEY: THROW_NEW_VEGAS}, 'export') is None


def test_new_vegas_aim_holds_the_dart_where_morrowind_does():
    """In both views' aim the held model sits in Skyrim's fist exactly as Morrowind's sits in its own.

    See: docs/commentary/tes_runtime_guns.md#new-vegas-throw
    """
    bsa = thrown_source.new_vegas_archive(str(paths.EXPORT))
    roots = [Path(assets_for('export/Morrowind.esm')) / 'meshes']
    if bsa is None or resolve_mesh(roots, VIEWS[1][0], paths.EXPORT) is None:
        pytest.skip('needs a New Vegas install and a Morrowind.esm export')
    work = Path('temp') / 'test_thrown_grip'
    chars = extract_new_vegas_clips(bsa, str(work / 'newvegas'))
    grip = morrowind_grip(roots, str(work))
    for nv_view in FALLOUT_VIEWS:
        folder = Path(chars) / nv_view[0]
        skeleton = str(folder / 'skeleton.nif')
        _src, clip, *_ = retarget_gun_clip(str(folder / '1gtaim.kf'), skeleton, grip=str(folder / '1gthandgrip1.kf'))
        dst = gun_rig(skeleton)['dst']
        hold_track(clip, 'Weapon', new_vegas_hold(grip, chars, nv_view), dst.local[dst.index['Weapon']][3, :3])
        world = dst.fk(source_locals(clip, dst, 0))
        held = world[dst.index['Weapon']] @ np.linalg.inv(fist_frame(world, dst.index, SKYRIM_FIST))
        assert np.allclose(held, grip, atol=1e-3)
