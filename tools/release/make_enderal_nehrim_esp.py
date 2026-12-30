"""Build NehrimEnderalProgression.esp: Nehrim, converted, played by Enderal's progression.

Installed into Enderal beside the converted Nehrim.esm, which it overrides nothing of. Records of its own:

  GLOB   an always-0 switch in place of the one that starts Nehrim's leveling, and the MCM's choices
  MISC   the mark of a stocked chest
  FLST   Enderal's training books, one list per tier; the chests of Nehrim's merchants who deal in books, and what those merchants buy and sell
  QUST   the progression quest and the MCM page

Nehrim's FormIDs are read from the converted plugin by EditorID, Enderal's books from its Skyrim.esm. Nehrim's painted
map (painted_map.py) is written beside the plugin.

Usage:
  python tools/release/make_enderal_nehrim_esp.py                    # -> output/Nehrim Enderal Progression/
  python tools/release/make_enderal_nehrim_esp.py --outdir some/dir --no-compile

See: docs/commentary/enderal.md#progression
"""
import argparse
import os
import re
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from asset_convert.lod.sibling_lod import LOD_DIR_NAME
from output_layout import DATA_ROOT
from script_convert.pipeline import build_vmad_quest_fragments
from source_paths import load_config
from tes5_import.base.text_reader import parse_export_file
from tes5_import.base.writer import (count_records_and_groups, pack_formid_subrecord, pack_obnd, pack_record,
                                     pack_string_subrecord, pack_subrecord, pack_tes4_header, pack_top_group,
                                     pack_uint32_subrecord)
from tools.esm.tes5_esm_reader import read_tes5_file
from tools.release.enderal_files import compile_scripts, enderal_data
from tools.release.make_game_select_esp import SGE_FLAGS, build_glob, player_alias, quest_dnam
from tools.release.painted_map import PaintedWorld, write_painted_map

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOD_NAME = 'Nehrim Enderal Progression'
PLUGIN_NAME = 'NehrimEnderalProgression.esp'
NEHRIM_ESM = str(DATA_ROOT / 'output' / 'Nehrim.esm' / 'Nehrim.esm')
SOURCE = os.path.join(ROOT, 'EnderalNehrim')
PROGRESSION, MCM = 'NehrimEnderalProgression', 'NehrimEnderalMCM'

(FID_LEVELING_OFF, FID_TRAIN_BOOKS, FID_QUEST, FID_MCM, FID_BOOKS, FID_MARK, FID_CHESTS,
 FID_LISTS, FID_TIERS) = range(0x02000800, 0x02000809)
#: The MCM's choice of map, after the four tiers' lists; NehrimEnderalMCM.psc looks it up by this id.
FID_LAND_MAP = 0x0200080C
#: Nehrim's overworld, the one world whose map picture Enderal shows, and where the converted pictures sit.
WORLD, PICTURES = 'NehrimWorldspace', 'nehrim'
#: Progression script property -> the EditorID of its record in the converted Nehrim.esm.
NEHRIM_FORMS = {'EP': 'EP', 'EPLevelUp': 'EPLevelUp', 'NehrimPoints': 'Lernpunkte',
                'PlayerScripts': 'TES4PlayerScripts', 'GeneralUpdate': 'AAGeneralUpdate',
                'Trainers': 'LehrerBasicQuest', 'MineTroll': 'SchattenrufAlptraumTroll01Ref',
                'Journal': '1Tagebuch'}
#: Progression script property -> its record in Enderal's Skyrim.esm.
ENDERAL_FORMS = {'EnderalPoints': 0x00031ACB, 'CraftingPoints': 0x00085A79, 'EnderalLevel': 0x00012595,
                 'EXPMult': 0x00008D2B, 'EXPMultSlope': 0x000D0EDB, 'BookKeyword': 0x00031ACD}
VENDOR_ITEM_BOOK = 0x000937A2
#: A training book's EditorID: learning or crafting, the skill, and the skill level it teaches up to.
BOOK_NAME = re.compile(r'_00E_(?:Lehrbuch|Handwerksbuch)[A-Za-z]+To(\d+)$')
#: The tier of the books teaching up to each skill level; the progression script knows when each is sold.
TIERS = {25: 0, 50: 1, 75: 2, 99: 3, 100: 3}
NON_PLAYABLE = 0x00000004


def _data(record, sig: str) -> bytes:
    """The data of `record`'s first `sig` subrecord, or b''."""
    return next((s.data for s in record.subrecords if s.type == sig), b'')


def _edid(record) -> str:
    """The record's EditorID, or ''."""
    return _data(record, 'EDID').rstrip(b'\0').decode('latin1')


def _formid(record, sig: str) -> int:
    """The FormID in `record`'s first `sig` subrecord, or 0."""
    return struct.unpack('<I', _data(record, sig)[:4] or bytes(4))[0]


def nehrim_forms(records: list) -> dict:
    """{script property: FormID} of NEHRIM_FORMS; exits naming any the plugin lacks."""
    wanted = {edid: prop for prop, edid in NEHRIM_FORMS.items()}
    found = {wanted[_edid(r)]: r.form_id for r in records if _edid(r) in wanted}
    missing = sorted(set(NEHRIM_FORMS) - set(found))
    if missing:
        raise SystemExit(f'the converted Nehrim.esm has no {[NEHRIM_FORMS[m] for m in missing]}')
    return found


def book_merchants(records: list) -> tuple:
    """(chest refs, sell lists) of the vendor factions whose list holds books, each sorted and once."""
    lists = {r.form_id: {struct.unpack('<I', s.data)[0] for s in r.subrecords if s.type == 'LNAM'}
             for r in records if r.type == 'FLST'}
    dealers = [(_formid(r, 'VENC'), _formid(r, 'VEND')) for r in records if r.type == 'FACT' and _formid(r, 'VENC')]
    dealers = [(chest, sells) for chest, sells in dealers if VENDOR_ITEM_BOOK in lists.get(sells, ())]
    return sorted({chest for chest, _s in dealers}), sorted({sells for _c, sells in dealers})


def training_books(records: list) -> list:
    """The FormIDs of Enderal's training books, one sorted list per tier."""
    tiers = [[] for _ in range(max(TIERS.values()) + 1)]
    for record in records:
        named = BOOK_NAME.match(_edid(record)) if record.type == 'ALCH' else None
        if named:
            tiers[TIERS[int(named.group(1))]].append(record.form_id)
    return [sorted(tier) for tier in tiers]


def build_list(fid: int, edid: str, members: list) -> bytes:
    """An FLST of `members`."""
    return pack_record('FLST', fid, 0, pack_string_subrecord('EDID', edid)
                       + b''.join(pack_formid_subrecord('LNAM', m) for m in members))


def build_quest(fid: int, script: str, name: str, props: dict, alias_scripts: list) -> bytes:
    """A Start Game Enabled quest running `script`, with a Player alias when `alias_scripts` names its scripts."""
    vmad = build_vmad_quest_fragments(script, [], attached_script=(script, props), quest_fid=fid,
                                      alias_scripts=[(0, alias_scripts)] if alias_scripts else None)
    subs = pack_string_subrecord('EDID', script) + pack_subrecord('VMAD', vmad)
    subs += pack_string_subrecord('FULL', name) + quest_dnam(SGE_FLAGS) + pack_subrecord('NEXT', b'')
    subs += pack_uint32_subrecord('ANAM', 1 if alias_scripts else 0)
    return pack_record('QUST', fid, 0, subs + (player_alias(0) if alias_scripts else b''))


def build_plugin(nehrim: list, enderal: list) -> bytes:
    """The plugin from the converted Nehrim's records and Enderal's ALCH records."""
    chests, lists = book_merchants(nehrim)
    books = training_books(enderal)
    print(f'  {len(chests)} merchants sell {sum(map(len, books))} training books')
    tiers = [FID_TIERS + i for i in range(len(books))]
    props = nehrim_forms(nehrim) | ENDERAL_FORMS | {
        'LevelingOff': FID_LEVELING_OFF, 'TrainBooks': FID_TRAIN_BOOKS, 'Books': FID_BOOKS, 'StockMark': FID_MARK,
        'Chests': FID_CHESTS, 'SellLists': FID_LISTS}
    mark = (pack_string_subrecord('EDID', 'NehrimEnderalStocked') + pack_obnd()
            + pack_subrecord('DATA', struct.pack('<If', 0, 0.0)))
    groups = [
        pack_top_group('GLOB', build_glob(FID_LEVELING_OFF, 'NehrimEnderalLevelingOff')
                       + build_glob(FID_TRAIN_BOOKS, 'NehrimEnderalTrainBooks')
                       + build_glob(FID_LAND_MAP, 'NehrimEnderalLandMap')),
        pack_top_group('MISC', pack_record('MISC', FID_MARK, NON_PLAYABLE, mark)),
        pack_top_group('QUST', build_quest(FID_QUEST, PROGRESSION, 'Nehrim Progression', props, [])
                       + build_quest(FID_MCM, MCM, 'Nehrim Settings', {'TrainBooks': FID_TRAIN_BOOKS},
                                     [('SKI_PlayerLoadGameAlias', {})])),
        pack_top_group('FLST', build_list(FID_CHESTS, 'NehrimEnderalChests', chests)
                       + build_list(FID_LISTS, 'NehrimEnderalSellLists', lists)
                       + build_list(FID_BOOKS, 'NehrimEnderalBooks', tiers)
                       + b''.join(build_list(fid, f'NehrimEnderalBooks{i + 1}', tier)
                                  for i, (fid, tier) in enumerate(zip(tiers, books))))]
    header = pack_tes4_header(['Skyrim.esm', 'Nehrim.esm'], num_records=sum(map(count_records_and_groups, groups)),
                              next_object_id=(FID_LAND_MAP + 1) & 0xFFFFFF, author='TESConversion', is_esm=False,
                              description="Nehrim played by Enderal's progression")
    return header + b''.join(groups)


def painted_world(nehrim: list, export: Path) -> PaintedWorld:
    """Nehrim's overworld and its map picture; exits when `export`, its exported WRLD.txt, has none."""
    form = next(r.form_id for r in nehrim if r.type == 'WRLD' and _edid(r) == WORLD)
    source = next((r for r in parse_export_file(str(export)) if r.get('EditorID') == WORLD), {})
    if not source.get('ICON'):
        raise SystemExit(f'no map picture of {WORLD} in {export}; export Nehrim again')
    mnam = tuple(int(source['MNAM.' + key]) for key in ('UsableDimX', 'UsableDimY', 'NWCellX', 'NWCellY',
                                                        'SECellX', 'SECellY'))
    icon = '/'.join([PICTURES, *source['ICON'].lower().split(chr(92))]).replace('//', '/')
    return PaintedWorld(WORLD, icon, mnam, f'Nehrim.esm:{form & 0xFFFFFF:08X}',
                        f'{PLUGIN_NAME}:{FID_LAND_MAP & 0xFFFFFF:08X}')


def build(outdir: str, nehrim_esm: str = NEHRIM_ESM, compile_psc: bool = True) -> bool:
    """Build the whole Data folder into `outdir`; True when it is shippable."""
    data = enderal_data(load_config())
    if not data:
        return False
    if not os.path.isfile(nehrim_esm):
        print(f'  ERROR: no converted Nehrim.esm at {nehrim_esm}; convert Nehrim first')
        return False
    _h, nehrim, _l = read_tes5_file(nehrim_esm, parse_types={'GLOB', 'QUST', 'FACT', 'FLST', 'ACHR', 'MISC', 'WRLD'})
    _h, enderal, _l = read_tes5_file(os.path.join(data, 'Skyrim.esm'), parse_types={'ALCH'})
    plugin = build_plugin(nehrim, enderal)
    os.makedirs(os.path.join(outdir, 'seq'), exist_ok=True)
    with open(os.path.join(outdir, PLUGIN_NAME), 'wb') as f:
        f.write(plugin)
    with open(os.path.join(outdir, 'seq', PROGRESSION + '.seq'), 'wb') as f:
        f.write(struct.pack('<II', FID_QUEST, FID_MCM))
    plugin_dir = Path(nehrim_esm).parent
    write_painted_map(Path(outdir), plugin_dir, plugin_dir.with_name(LOD_DIR_NAME), PROGRESSION,
                      painted_world(nehrim, DATA_ROOT / 'export' / 'Nehrim.esm' / 'WRLD.txt'))
    print(f'Wrote {PLUGIN_NAME} ({len(plugin)} bytes) into {outdir}')
    target = os.path.join(outdir, 'scripts', 'source')
    os.makedirs(target, exist_ok=True)
    for name in (PROGRESSION, MCM):
        shutil.copyfile(os.path.join(SOURCE, 'scripts', 'source', name + '.psc'), os.path.join(target, name + '.psc'))
    return not compile_psc or compile_scripts(data, (PROGRESSION, MCM), target, os.path.join(outdir, 'scripts'),
                                              [os.path.join(SOURCE, 'headers')])


def main() -> int:
    """CLI entry point; 0 when the mod was built."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--outdir', default=str(DATA_ROOT / 'output' / MOD_NAME))
    ap.add_argument('--nehrim-esm', default=NEHRIM_ESM)
    ap.add_argument('--no-compile', action='store_true', help='the plugin only')
    args = ap.parse_args()
    return 0 if build(args.outdir, args.nehrim_esm, not args.no_compile) else 1


if __name__ == '__main__':
    sys.exit(main())
