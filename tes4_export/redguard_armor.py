"""Skyrim's Dwarven armor lying in the ruins, and what forges Oblivion's iron and chainmail or improves them and the
Watch's armor.

Another game's item is that game's own record, never a copy: Oblivion's armor is Oblivion.esm's, so without it there is none.
See: docs/commentary/tes4_export_redguard.md#armor
"""

import json
from pathlib import Path

from .redguard_additions import form_named, line_value
from .redguard_world import PERSISTENT

TABLE = json.loads(Path(__file__).with_name('redguard_armor.json').read_text(encoding='utf-8'))
#: Skyrim's keywords for heavy and light armor, and TES4's general flag for heavy.
HEAVY, LIGHT, HEAVY_FLAG = '06BBD2', '06BBD3', 0x80
#: Skyrim's bench keywords: the forge (an anvil too) and the armor workbench.
FORGE, WORKBENCH = 'Skyrim:088105', 'Skyrim:0ADB78'


def export_armor(run) -> None:
    """The recipes, the keywords of our own armor, and the Dwarven armor in the ruins."""
    for edid, piece in TABLE['oblivion'].items() if run.oblivion else ():
        _recipe(run, run, edid, run.oblivion[edid], piece, tempers=False)
        _recipe(run, run, edid, run.oblivion[edid], piece, tempers=True)
    for plugin in (run, run.overhaul):
        for fid, lines in plugin.out['ARMO']:
            edid = line_value(lines, 'EditorID')
            piece = TABLE['own'][edid.removesuffix('_left').removesuffix('_right')]
            lines.append(f'Skyrim.Keywords={_keywords(piece, lines)}')
            _recipe(run, plugin, edid, fid, piece, tempers=True)
    cells = {line_value(lines, 'EditorID'): fid for fid, lines in run.out['CELL']}
    for item in TABLE['found']:
        run.out['REFR'].append((run.form_id(f'refr:found:{item["key"]}'), [
            f'RecordFlags={PERSISTENT}', f'NAME=Skyrim:{item["form"]}', f'ParentCELL={cells[item["cell"]]}',
            *(f'Pos{axis}={value}' for axis, value in zip('XYZ', item['at'])), 'RotX=0.0', 'RotY=0.0', 'RotZ=0.0']))
    print(f"[Redguard.esm] Armor: {len(run.out['COBJ'])} recipes, {len(TABLE['found'])} Dwarven pieces in the ruins")


def _keywords(piece: dict, lines: list) -> str:
    """Skyrim's keywords for a piece's weight, material and place, which its smithing and armor perks ask for."""
    heavy = int(line_value(lines, 'BMDT.GeneralFlags')) & HEAVY_FLAG
    return ','.join(f'Skyrim:{form}' for form in (HEAVY if heavy else LIGHT, TABLE['materials'][piece['material']],
                                                  TABLE['pieces'][piece['piece']]))


def _recipe(run, plugin, edid: str, created: str, piece: dict, tempers: bool) -> None:
    """The recipe in `plugin` that forges the item `edid` (FormID `created`), or improves it."""
    material = piece['material']
    parts = {TABLE['tempered_with'][material]: 1} if tempers else piece['made_of']
    perk = None if tempers else TABLE['perks'].get(material)
    name = ('Temper' if tempers else 'Recipe') + edid
    plugin.out['COBJ'].append((plugin.form_id(f'cobj:{name}'), [
        f'EditorID={name}', f'Created={created}', f'Bench={WORKBENCH if tempers else FORGE}', f'ItemCount={len(parts)}',
        *(line for i, (part, count) in enumerate(parts.items())
          for line in (f'Item[{i}].FormID={form_named(run, part)}', f'Item[{i}].Count={count}')),
        *(['Tempers=1'] if tempers else []), *([f'Perk=Skyrim:{perk}'] if perk else [])]))
