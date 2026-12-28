"""Redguard's weapons (ITEM.INI type 1) as WEAP records wearing their own hand models.

Each weapon's ITEM.INI `hand_object_file` is written as a 4.0.0.2 NIF turned
into the Morrowind/Oblivion weapon frame (grip at the origin, blade along +Y),
so the meshes stage hangs it on the sheath its `MorrowindWeaponType` names.
Stats are Skyrim's vanilla ladder (redguard_actors.json `weapons`).
See: docs/commentary/tes4_export_redguard.md#weapons
"""

import json
import re
from dataclasses import replace
from pathlib import Path

from .record_types.common import escape_value
from .redguard_nif import model_nif
from .redguard_script import title_case

#: The table of people and weapons (redguard_actors.json).
TABLE = Path(__file__).with_name('redguard_actors.json')
#: ITEM.INI `type` of a weapon that is drawn and sheathed.
SWORD = 1
#: The scene whose archive and palette item models are read through.
ITEM_SCENE = 'ISLAND'
#: Export kind -> (TES4 DATA.Type, Morrowind WPDT type, reach): a long blade, a two-handed one, or a two-handed axe.
KINDS = {'sword': (0, 1, 1.0), 'greatsword': (1, 2, 1.3), 'battleaxe': (3, 8, 1.3)}


def load_table() -> dict:
    """redguard_actors.json."""
    return json.loads(TABLE.read_text(encoding='utf-8'))


def load_item_ini(text: str) -> dict:
    """{index: {field: value}} of ITEM.INI's `field[index] = value` lines, comments cut."""
    items = {}
    for line in text.splitlines():
        found = re.match(r'([A-Za-z_]+)\[(\d+)\]\s*=\s*(.*)$', line.split(';')[0].strip())
        if found:
            items.setdefault(int(found[2]), {})[found[1].lower()] = found[3].strip()
    return items


def item_ini_list(text: str, key: str) -> list:
    """The integers of ITEM.INI's unindexed `key = a, b, ...` line (commented lines skipped); [] if absent."""
    for line in text.splitlines():
        name, _, value = line.split(';')[0].partition('=')
        if name.strip().lower() == key:
            return [int(v) for v in value.split(',') if v.strip()]
    return []


def model_stem(path: str) -> str:
    """ITEM.INI's `3DART\\NAME.3D` as NAME."""
    return path.replace('\\', '/').rsplit('/', 1)[-1].split('.')[0].upper()


def weapon_frame(model, kind: str = 'sword'):
    """The model turned so Skyrim's axes see its blade along +Y, and a sword's guard or an axe's head across X."""
    turned = {'battleaxe': lambda x, y, z: (x, z, -y)}.get(kind, lambda x, y, z: (z, -x, -y))
    return replace(model, vertices=[turned(*v) for v in model.vertices], frames=[])


def export_weapons(run, items: dict) -> dict:
    """WEAP records for every weapon in `items`, their NIFs written; {item index: FormID}."""
    table, rtx = load_table()['weapons'], run.library.rtx()
    made = {}
    for index, fields in sorted(items.items()):
        stats = table.get(str(index))
        model = run.library.model(ITEM_SCENE, model_stem(fields.get('hand_object_file', '')))
        if fields.get('type') != str(SWORD) or stats is None or model is None:
            continue
        rel = run.write_mesh(f'weapons\\{model_stem(fields["hand_object_file"]).lower()}.nif',
                             model_nif(weapon_frame(model, stats['kind']), ITEM_SCENE, run.textures))
        tag = fields.get('name', '')
        name = stats.get('name') or title_case(rtx.get(tag) or rtx.get(tag.lower()) or f'Weapon {index}')
        made[index] = run.form_id(f'weap:{index}')
        edid = f'RGWeapon{index:02d}{re.sub(r"[^A-Za-z0-9]", "", name)}'
        run.out['WEAP'].append((made[index], weapon_lines(edid, name, rel, stats)))
    return made


def weapon_lines(edid: str, name: str, model: str, stats: dict) -> list:
    """A weapon's WEAP keys: its kind's type and sheath, vanilla-ladder stats; playable, so the dead drop it as loot."""
    tes4_type, morrowind_type, reach = KINDS[stats['kind']]
    return [f'EditorID={edid}', f'FULL={escape_value(name)}',
            f'Model.MODL={escape_value(model)}', f'DATA.Type={tes4_type}', 'DATA.Speed=1.0',
            f'DATA.Reach={reach}', 'DATA.Flags=0', 'DNAM.Flags1=0',
            f'MorrowindWeaponType={morrowind_type}', f'DATA.Value={stats["value"]}',
            f'DATA.Weight={stats["weight"]}', f'DATA.Damage={stats["damage"]}']
