"""Plans a creature sweep: one creature for every unique rig, weapon class and spell delivery a plugin authors.

Reads the export only, so what it expects of a creature (the weapons it carries, the spells it knows) is the
source game's data and not the converter's answer.

    python -m tools.live.creature_plan <plugin folder>... --out temp/<task>/plan.json

See: docs/commentary/headless_testing.md#creature-sweep
"""
import argparse
import json
import os
import re
from collections import Counter

from core.plugin_masters import master_dirs, masters_from_export_header
from tes5_import.actors.attack_score import WEAPON_AND_SHIELD
from tes5_import.actors.creature_projects import bodies_of, folder_of, load_projects
from tes5_import.actors.vanilla_creature_swap import VANILLA_SWAP
from tes5_import.base.text_reader import get_int, get_str, group_records_by_type, parse_export_directory
from tes5_import.record_types.actors_falloutnv import flatten_actor_templates
from tes5_import.record_types.equipment import weapon_anim_type
from tes5_import.record_types.world_falloutnv import is_fallout_export_dir
from tools.esm.tes5_esm_reader import read_tes5_file
from tools.live import test_instance as ti

#: Record types a creature's loadout is resolved through.
SIGS = {'CREA', 'LVLC', 'WEAP', 'ARMO', 'LVLI', 'SPEL', 'LVSP'}
#: SPIT.Type values an actor casts: Spell, Power, Lesser Power.
CAST_TYPES = (0, 2, 3)
#: TES5 animation type -> the class a permutation is told apart by.
CLASSES = {0: 'fists', 1: '1h', 2: '1h', 3: '1h', 4: '1h', 5: '2h', 6: '2h', 7: 'bow', 8: 'staff', 9: 'gun'}
#: Biped flag of a TES4 shield.
SHIELD = 1 << 13
#: How deep leveled lists nest.
DEPTH = 8


def low(formid: str) -> int:
    """The plugin-local part of an export FormID."""
    return int(formid or '0', 16) & 0xFFFFFF


def entries(rec: dict, name: str, count: str) -> list:
    """The local FormIDs of a counted list's entries."""
    return [low(rec.get('%s[%d].FormID' % (name, i))) for i in range(get_int(rec, count))]


def leaves(fid: int, index: dict, depth: int = 0) -> list:
    """Every record a leveled list can yield, or the record itself."""
    rec = index.get(fid)
    if rec is None or depth > DEPTH:
        return []
    if rec['Signature'] not in ('LVLI', 'LVSP'):
        return [rec]
    return [leaf for entry in entries(rec, 'Entry', 'EntryCount') for leaf in leaves(entry, index, depth + 1)]


def delivery(spell: dict) -> set:
    """The delivery types of a spell's effects."""
    return {spell.get('Effect[%d].Type' % i) for i in range(get_int(spell, 'EffectCount'))} - {None}


def loadout(rec: dict, index: dict, fallout: bool) -> dict:
    """The weapons (local FormID -> class), shields and cast spells (local FormID -> deliveries) a CREA uses.

    A TES3 or TES4 creature without the Weapon & Shield flag uses none of the arms it carries.
    """
    items = [leaf for fid in entries(rec, 'Item', 'ItemCount') for leaf in leaves(fid, index)
             if fallout or get_int(rec, 'ACBS.Flags') & WEAPON_AND_SHIELD]
    known = [leaf for i in range(get_int(rec, 'SpellCount')) for leaf in leaves(low(rec.get('Spell[%d]' % i)), index)]
    return {
        'weapons': {low(w['FormID']): CLASSES.get(weapon_anim_type(w), 'other')
                    for w in items if w['Signature'] == 'WEAP'},
        'shields': sorted({'%06X' % low(a['FormID']) for a in items
                           if a['Signature'] == 'ARMO' and get_int(a, 'BMDT.BipedFlags') & SHIELD}),
        'spells': {low(s['FormID']): sorted(delivery(s)) for s in known
                   if s['Signature'] == 'SPEL' and get_int(s, 'SPIT.Type') in CAST_TYPES},
    }


def permutation(folder: str, body: str, kit: dict) -> tuple:
    """What makes a creature behave or look differently from another: rig, body, weapon classes, deliveries."""
    casts = {kind for kinds in kit['spells'].values() for kind in kinds}
    return folder, body, tuple(sorted(set(kit['weapons'].values()))), bool(kit['shields']), tuple(sorted(casts))


def suitability(rec: dict) -> tuple:
    """Sort key: an unscripted creature that is named and starts alive represents its permutation best."""
    return bool(rec.get('SCRI')), not get_str(rec, 'FULL'), 'dead' in get_str(rec, 'EditorID').lower()


def read_plugin(export_dir: str) -> tuple:
    """(the plugin's records by type, local FormID index with the masters' records underneath)."""
    index = {}
    for master in master_dirs(export_dir):
        index.update({low(r['FormID']): r for r in parse_export_directory(master, SIGS)})
    by_type = group_records_by_type(parse_export_directory(export_dir, SIGS))
    flatten_actor_templates(by_type)
    index.update({low(r['FormID']): r for recs in by_type.values() for r in recs})
    return by_type, index


def shipped(name: str) -> tuple:
    """(EditorID -> local FormID of every spell, local FormIDs of the cowards) of output folder `name`'s plugin."""
    esm = os.path.join('output', name, ti.plugins_of([name])[0])
    spells, cowards = {}, set()
    for rec in read_tes5_file(esm, {'SPEL', 'NPC_'})[1]:
        fields = {sub.type: sub.data for sub in rec.subrecords if sub.type in ('EDID', 'AIDT')}
        if rec.type == 'SPEL' and 'EDID' in fields:
            spells[fields['EDID'].rstrip(bytes(1)).decode('cp1252')] = rec.form_id & 0xFFFFFF
        elif fields.get('AIDT', bytes(2))[1:2] == bytes(1):
            cowards.add(rec.form_id & 0xFFFFFF)
    return spells, cowards


def with_copies(spells: dict, index: dict, written: dict) -> dict:
    """`spells` plus the converter's own copies of them (`<EditorID>Hand`, `<EditorID>Contact`...), same deliveries."""
    out = dict(spells)
    for fid, kinds in spells.items():
        copy = re.compile(re.escape(get_str(index[fid], 'EditorID')) + '[A-Z][A-Za-z]*$')
        out.update({made: kinds for edid, made in written.items() if copy.match(edid)})
    return out


def plan(name: str) -> list:
    """The sweep rows of plugin folder `name`, one per permutation its own creatures have."""
    export_dir = os.path.join('export', name)
    by_type, index = read_plugin(export_dir)
    projects = load_projects(export_dir)[0]
    own, fallout = len(masters_from_export_header(export_dir)), is_fallout_export_dir(export_dir)
    rows, fought, (written, cowards) = {}, set(), shipped(name)
    for rec in sorted(by_type.get('CREA', []), key=lambda r: (int(low(r['FormID']) in cowards), suitability(r))):
        folder = folder_of(rec)
        project = projects.get(folder)
        if project is None or rec.get(VANILLA_SWAP) or int(rec['FormID'], 16) >> 24 != own:
            continue
        bodies = bodies_of(rec, project)
        if bodies is None:
            continue
        kit = loadout(rec, index, fallout)
        key, moves = permutation(folder, bodies[0], kit), permutation(folder, '', kit)
        if key in rows:
            continue
        kit['spells'] = with_copies(kit['spells'], index, written)
        rows[key] = {
            'fight': moves not in fought, 'plugin': name, 'folder': folder, 'body': bodies[0], 'fid': low(rec['FormID']),
            'edid': get_str(rec, 'EditorID'), 'name': get_str(rec, 'FULL'), 'flags': get_int(rec, 'ACBS.Flags'),
            'reach': get_int(rec, 'RNAM.AttackReach', 64), 'coward': low(rec['FormID']) in cowards,
            'attacks': [attack[1] for attack in project['attacks']], 'clips': project['clips'],
            'behavior': project['behavior_hkx'], 'weapons': {'%06X' % k: v for k, v in kit['weapons'].items()},
            'shields': kit['shields'], 'spells': {'%06X' % k: v for k, v in kit['spells'].items()}}
        fought.add(moves)
    return list(rows.values())


def main() -> None:
    """Plans every named plugin into one JSON file and prints the counts."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('plugins', nargs='+')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    rows = [row for name in args.plugins for row in plan(name)]
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=1)
    for name, count in Counter(row['plugin'] for row in rows).items():
        mine = [row for row in rows if row['plugin'] == name]
        print('%-28s %4d rows, %3d rigs, %3d fights' % (
            name, count, len({row['folder'] for row in mine}), sum(row['fight'] for row in mine)))


if __name__ == '__main__':
    main()
