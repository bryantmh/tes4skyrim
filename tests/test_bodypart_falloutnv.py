"""FO3/FNV body part data: export, TES5 record and the SKSE sidecar."""

import json
import os
import struct

import pytest

from tes4_export.record_types.falloutnv import export_BODYPARTDATA, export_DEBRIS
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.actors import creature_body_parts, creature_races
from tes5_import.base.text_reader import parse_export_file
from tes5_import.record_types.bodypart_falloutnv import (
    BPND_EXPLODABLE, BPND_SEVERABLE, DEFAULT_BODY_PART_DATA, bptd_sidecar, chance_settings,
    debris_models, debris_sidecar, limb_models, limb_static, limb_statics,
    weapon_hits, write_body_part_aliases, write_sidecar)
from tes5_import.record_types.impact_falloutnv import SPLATTER_MATERIALS, gore_sprays

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BPTD_TXT = os.path.join(REPO, 'export', 'FalloutNV.esm', 'BPTD.txt')


def _bptd_has_parts() -> bool:
    """True when the FalloutNV export exists and carries BPND part data."""
    try:
        with open(BPTD_TXT, encoding='utf-8', errors='replace') as f:
            return 'BPND=' in f.read(200000)
    except OSError:
        return False


needs_fnv = pytest.mark.skipif(not _bptd_has_parts(),
                               reason='no FalloutNV BPTD export with part data')


def _bpnd(part_type, flags=BPND_SEVERABLE, debris=0x1234):
    b = bytearray(84)
    struct.pack_into('<f', b, 0, 1.0)
    b[4] = flags
    struct.pack_into('<b', b, 5, part_type)
    struct.pack_into('<I', b, 32, debris)
    return bytes(b)


def _record(fid, parts):
    rec = {'FormID': f'{fid:08X}', 'EditorID': 'X', 'Signature': 'BPTD',
           'PartCount': str(len(parts))}
    for i, (name, node, bpnd) in enumerate(parts):
        rec[f'Part[{i}].Name'] = name
        rec[f'Part[{i}].Node'] = node
        rec[f'Part[{i}].Target'] = node
        rec[f'Part[{i}].IKStart'] = node
        rec[f'Part[{i}].BPND'] = bpnd.hex().upper()
        rec[f'Part[{i}].LimbReplacementModel'] = f'dismember\\{name}.nif'
        rec[f'Part[{i}].GoreTargetBone'] = node
    return rec


class TestRecord:
    def test_sidecar_keeps_every_limb(self):
        """Every part reaches the sidecar with its node, limb static and file."""
        rec = _record(DEFAULT_BODY_PART_DATA,
                      [('Torso', 'Bip01 Spine1', _bpnd(0, flags=0)),
                       ('Left Arm', 'Bip01 L UpperArm', _bpnd(3))])
        limbs = {m: 0x01ABCDEF for m in limb_models([rec])}
        side = bptd_sidecar(rec, 'FalloutNV.esm', limbs)
        assert side['formid'] == '0000001D' and side['humanoid']
        assert side['file'] == 'Skyrim.esm' and side['local'] == 0x1D and side['is_form']
        arm = side['parts'][1]
        assert arm['type_name'] == 'LeftArm1' and arm['severable']
        assert arm['node'] == 'NPC L UpperArm [LUar]'
        assert arm['limb_model'].startswith('tes4\\')
        assert arm['limb_local'] == 0xABCDEF
        assert side['parts'][0]['severable'] is False

    def test_plugin_records_name_their_own_file(self):
        """A record with the plugin's index byte is owned by the plugin."""
        rec = _record(0x01234567, [('Torso', 'Bip01 Spine1', _bpnd(0))])
        side = bptd_sidecar(rec, 'FalloutNV.esm', {})
        assert side['file'] == 'FalloutNV.esm'

    def test_limb_static_is_a_movable_static_of_the_model(self):
        """The loose limb is an MSTT on the gore model, id from the path."""
        class Writer:
            """Stands in for the ESM writer's FormID derivation."""

            def derive_formid(self, site, key):
                """The fixed id, after checking the site."""
                assert site == 'BPTD_LIMB'
                return 0x01000ABC
        fid, rec = limb_static(Writer(), 'tes4\\gore\\gorearmgore01.nif')
        assert fid == 0x01000ABC and rec[:4] == b'MSTT'
        assert b'MODL' in rec and b'gorearmgore01.nif' in rec
        assert b'TES4Limbgorearmgore01' in rec


class TestWeapons:
    def test_on_hit_reaches_the_sidecar(self):
        """Every WEAP carries its authored On Hit, Limb Dmg Mult and melee type; missing ones are Normal and 1.0."""
        recs = [{'FormID': '01000ABC', 'DNAM.OnHit': '3', 'DNAM.LimbDmgMult': '0.5', 'DNAM.FalloutAnimType': '3'},
                {'FormID': '00000123', 'DNAM.FalloutAnimType': '2'}]
        out = weapon_hits(recs, 'FalloutNV.esm', ['Skyrim.esm'])
        assert out[0] == {'local': 0xABC, 'file': 'FalloutNV.esm', 'on_hit': 3, 'limb_damage_mult': 0.5,
                          'melee': False}
        assert out[1]['on_hit'] == 0 and out[1]['file'] == 'Skyrim.esm'
        assert out[1]['limb_damage_mult'] == 1.0 and out[1]['melee']

    def test_limb_mult_not_positive_is_one(self):
        """TESObjectWEAP::Load turns a Limb Dmg Mult of 0 or less into 1.0."""
        out = weapon_hits([{'FormID': '01000ABC', 'DNAM.LimbDmgMult': '0.0'}], 'FalloutNV.esm', ['Skyrim.esm'])
        assert out[0]['limb_damage_mult'] == 1.0


def _sub(sig: str, text: str = '', data: bytes = b'') -> Subrecord:
    """A subrecord holding a zero-terminated string, or raw `data`."""
    return Subrecord(sig, data or text.encode('latin1') + b'\0')


class TestBptdExport:
    def test_each_part_starts_at_its_bptn(self):
        """Part fields are numbered from each BPTN; the BPND is hex; RAGA is not a part."""
        bpnd = _bpnd(3)
        rec = Record('BPTD', 0, 0, 0x1D, [
            _sub('EDID', 'DefaultBodyPartData'), _sub('MODL', 'skeleton.nif'),
            _sub('BPTN', 'Head'), _sub('BPNN', 'Bip01 Neck1'), _sub('BPND', data=_bpnd(1)),
            _sub('BPTN', 'Left Arm'), _sub('BPNN', 'Bip01 L UpperArm'), _sub('BPND', data=bpnd),
            _sub('NAM1', 'Gore\\GoreArmGore01.NIF'), _sub('NAM4', 'Bip01 L UpperArm'),
            _sub('RAGA', data=b'\0\0\0\0')])
        lines = export_BODYPARTDATA(rec)
        assert 'PartCount=2' in lines and 'Part[0].Node=Bip01 Neck1' in lines
        assert 'Part[1].LimbReplacementModel=Gore\\\\GoreArmGore01.NIF' in lines
        assert f'Part[1].BPND={bpnd.hex().upper()}' in lines


@needs_fnv
class TestExport:
    def test_default_body_part_data_exported_with_limbs(self):
        recs = {r.get('EditorID'): r for r in parse_export_file(BPTD_TXT)}
        rec = recs['DefaultBodyPartData']
        assert int(rec['FormID'], 16) == DEFAULT_BODY_PART_DATA
        side = bptd_sidecar(rec, 'FalloutNV.esm', {})
        names = {p['type_name'] for p in side['parts']}
        assert {'Torso', 'Head1', 'LeftArm1', 'RightLeg1'} <= names
        assert any(p['severable'] and p['limb_model'] for p in side['parts'])


class TestEffects:
    def test_chances_and_effect_refs_reach_the_sidecar(self):
        """Damage mult, explode chance, the absolute flag, the condition AV and both effect sets are carried."""
        b = bytearray(_bpnd(3, flags=BPND_SEVERABLE | BPND_EXPLODABLE | 0x40, debris=0))
        b[7], b[9] = 27, 50
        struct.pack_into('<f', b, 0, 2.0)
        struct.pack_into('<I', b, 16, 0x00000ABC)
        struct.pack_into('<H', b, 10, 4)
        rec = _record(0x01000100, [('Left Arm', 'Bip01 L UpperArm', bytes(b))])
        part = bptd_sidecar(rec, 'FalloutNV.esm', {})['parts'][0]
        assert (part['actor_value'], part['explode_chance'], part['explode_absolute']) == (27, 50, True)
        assert part['damage_mult'] == 2.0
        assert part['explode_effects']['explosion'].endswith(':000ABC')
        assert part['explode_effects']['debris_count'] == 4
        assert part['sever_effects']['explosion'] == '' and part['sever_effects']['debris'] == ''

    def test_cap_bodies_are_the_playable_races_body_models(self, tmp_path):
        """The first playable race's body part 0, never its face part 0, names the cap bodies."""
        races = [{'DATA.Flags': '0', 'MaleBody[0].Model': 'other.nif'},
                 {'DATA.Flags': '1', 'MalePart[0].Model': r'Characters\Head\HeadHuman.NIF',
                  'MaleBody[0].Model': r'characters\_Male\UpperBody.nif',
                  'FemalePart[0].Model': r'Characters\Head\HeadFemale.NIF',
                  'FemaleBody[0].Model': r'Characters\_Male\FemaleUpperBody.NIF'}]
        with open(write_sidecar([], str(tmp_path), 'FalloutNV.esm', races=races), encoding='utf-8') as f:
            caps = json.load(f)['cap_bodies']
        assert caps['male'].lower().endswith(r'characters\_male\upperbody.nif')
        assert caps['female'].lower().endswith(r'characters\_male\femaleupperbody.nif')

    def test_chance_settings_come_from_the_plugins_gmsts(self):
        """Only the two dismember/explode GMSTs are kept, under their sidecar keys."""
        gmsts = [{'EditorID': 'iCombatDismemberPartChance', 'DATA.Value': '50'},
                 {'EditorID': 'iCombatExplodePartChance', 'DATA.Value': '75'},
                 {'EditorID': 'fJumpHeightMin', 'DATA.Value': '64'}]
        assert chance_settings(gmsts) == {'dismember_chance': 50, 'explode_chance': 75}


class TestDebris:
    def test_export_lists_each_model(self):
        """Each DATA becomes Model[i] with its percentage, escaped path and collision flag."""
        rec = Record('DEBR', 0, 0, 0xB8FF4, [
            _sub('EDID', 'GoreBits01'), _sub('DATA', data=b'\x0fGore\\Bit01.NIF\0\x01'),
            _sub('DATA', data=b'\x55Gore\\Bit02.NIF\0\x00')])
        lines = export_DEBRIS(rec)
        assert 'ModelCount=2' in lines and 'Model[0].Percentage=15' in lines
        assert 'Model[0].Path=Gore\\\\Bit01.NIF' in lines
        assert 'Model[0].Flags=1' in lines and 'Model[1].Flags=0' in lines

    def test_each_model_becomes_a_limb_static(self):
        """The sidecar keys a DEBR by file and local id; each model names its minted static."""
        rec = {'FormID': '010B8FF4', 'ModelCount': '1', 'Model[0].Percentage': '15',
               'Model[0].Path': 'Gore\\Bit01.NIF', 'Model[0].Flags': '1'}
        models = debris_models([rec])
        side = debris_sidecar([rec], {models[0]: 0x01000ABC}, 'FalloutNV.esm', ())
        assert side == {'FalloutNV.esm:0B8FF4': [{'percent': 15, 'collision': True, 'local': 0xABC}]}


class _Writer:
    """Stands in for the ESM writer: derived ids, added records, RACE blobs."""

    def __init__(self):
        """An empty writer with Skyrim.esm as its only master."""
        self.added = []
        self._top_groups = {}
        self.masters = ['Skyrim.esm']

    def derive_formid(self, site, key):
        """A distinct id per (site, key)."""
        return 0x01000000 | (hash((site, repr(key))) & 0xFFFF)

    def add_record(self, sig, data):
        """Records what was added."""
        self.added.append((sig, data))


def test_a_mesh_spelled_two_ways_is_one_static():
    """Both spellings name the one record written for the mesh."""
    writer = _Writer()
    forms = limb_statics(writer, ['Gore\\Bit01.NIF', 'gore\\bit01.nif', 'Gore\\Bit02.NIF'])
    assert forms['Gore\\Bit01.NIF'] == forms['gore\\bit01.nif'] != forms['Gore\\Bit02.NIF']
    assert len(writer.added) == 2


class TestCreatureBodyParts:
    def test_a_folder_with_two_authored_bptds_gets_two_records(self, monkeypatch):
        """One generated BPTD per (folder, authored BPTD); a one-BPTD folder keeps its folder key."""
        proj = {'ragdoll_bones': ['Bip01 Pelvis', 'Bip01 Spine1', 'Bip01 Head'], 'skeleton_nif': 'skeleton.nif'}
        monkeypatch.setattr(creature_body_parts, 'race_body_parts', lambda: {
            0x01000001: ('ghoul', 0x0100AAAA), 0x01000002: ('ghoul', 0x0100BBBB), 0x01000003: ('gecko', 0x0100CCCC)})
        monkeypatch.setattr(creature_body_parts, 'creature_project', lambda folder: proj)
        writer = _Writer()
        monkeypatch.setattr(creature_body_parts, 'generated_formid',
                            lambda w, sig, edid, site, key: w.derive_formid(site, key))
        assert creature_body_parts.build_creature_body_parts(writer) == 3
        sources = creature_body_parts.creature_body_part_sources()
        assert sorted(sources.values()) == [0x0100AAAA, 0x0100BBBB, 0x0100CCCC]
        assert writer.derive_formid('CREA_BPTD', 'gecko') in sources
        assert writer.derive_formid('CREA_BPTD', ('ghoul', 0x0100AAAA)) in sources

    def test_reach_only_variants_keep_their_ids(self):
        """A variant differing only in reach keeps its (key, reach) id and EDID; a body part variant is new."""
        writer = _Writer()
        founder = (64, 0xAAAA, False, 0)
        reach = creature_races._variant_race(writer, 'TES4XRace', 'k', (96, 0xAAAA, False, 0), founder)
        assert reach == writer.derive_formid('CREA_RACE_REACH', ('k', 96))
        assert creature_races._variant_suffix((96, 0xBBBB, False, 0), founder) == 'Reach96Parts0000BBBB'
        assert creature_races._variant_suffix((64, 0xAAAA, True, 0), founder) == 'Bare'
        assert creature_races._variant_suffix(founder, founder) == ''

    def test_aliases_name_both_records(self, tmp_path, monkeypatch):
        """Each generated BPTD is written as an alias of its authored one, with owning files."""
        monkeypatch.setattr('tes5_import.record_types.bodypart_falloutnv.is_fallout_source', lambda: True)
        out = tmp_path / 'FalloutNV.esm'
        n = write_body_part_aliases(str(out), {0x02000123: 0x01000456}, ['Skyrim.esm', 'Update.esm'])
        assert n == 1
        side = tmp_path / 'SKSE' / 'Plugins' / 'LegacyRuntime' / 'FalloutNV.bodyparts.json'
        data = __import__('json').loads(side.read_text())
        assert data['aliases'] == [{'local': 0x123, 'file': 'FalloutNV.esm', 'of_local': 0x456,
                                    'of_file': 'Update.esm'}]


def _blood(**fields):
    """An IPCT that sprays and leaves a decal."""
    return {'FormID': '00000801', 'EditorID': 'Blood', 'Model.MODL': r'Gore\Spray.NIF', 'DATA': '00' * 24,
            'DODT': '00' * 36, 'DNAM': '00000802', **fields}


def _sprays(impact):
    """(the sprays of the set body parts name, the writer) for one impact two sets share."""
    writer = _Writer()
    sets = [{'FormID': form, 'EditorID': 'Set', 'DATA.Organic': '00000801'} for form in ('00000900', '00000901')]
    return gore_sprays({'IPCT': [impact], 'IPDS': sets}, {0x900}, writer, lambda fid: fid), writer


class TestGoreSprays:
    def test_only_sets_a_body_part_names_get_a_splatter(self):
        """The decal lands on every surface Skyrim has a material for; the other set mints nothing."""
        sprays, writer = _sprays(_blood())
        assert list(sprays) == [0x900] and sprays[0x900]['model'].lower().endswith(r'gore\spray.nif')
        assert [sig for sig, _ in writer.added] == ['IPCT', 'IPDS']
        assert writer.added[1][1].count(b'PNAM') == len(SPLATTER_MATERIALS)

    def test_a_splatter_lies_flat_on_what_it_hits(self):
        """The impact's own orientation (2: off the projectile) would stretch it along the throw."""
        _, writer = _sprays(_blood(DATA='9A99193E02000000' + '00007041' + '00' * 12))
        ipct = writer.added[0][1]
        assert ipct[ipct.index(b'DATA') + 6:][:12] == bytes.fromhex('9A99193E0000000000007041')

    def test_an_impact_without_a_decal_only_sprays(self):
        """Robot sparks leave nothing on the floor."""
        sprays, writer = _sprays(_blood(DNAM='00000000'))
        assert sprays[0x900]['splatter'] == 0 and not writer.added
