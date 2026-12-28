"""Build EnderalGameSelect.esp: the new-game selector and travel scroll for converted games in Enderal SE.

TESGameSelect's Enderal counterpart, installed into Enderal and never beside it. It holds:

  the prompt, travel menus, scroll and quests of make_game_select_esp, with Enderal as the first game
  QUST   Enderal's own MQ101, its new-game fragment retargeted to the takeover
  CELL   an empty holding cell, which Enderal has none of
  DOBJ   Enderal's default objects, which a converted game's copy of Skyrim's would replace
  LCRT, FACT, STAT   the Skyrim records converted games name and Enderal lacks, under Skyrim's own FormIDs

Usage:
  python tools/release/make_enderal_select_esp.py                    # -> output/EnderalGameSelect/
  python tools/release/make_enderal_select_esp.py --outdir some/dir
  python tools/release/make_enderal_select_esp.py --no-compile       # the plugin only

See: docs/commentary/enderal.md
"""
import argparse
import os
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from output_layout import DATA_ROOT
from source_paths import load_config
from tes5_import.base.equivalents import DOBJ_BATTLE_MUSIC_TAG
from tes5_import.base.writer import (count_records_and_groups, pack_formid_subrecord, pack_group, pack_obnd,
                                     pack_record, pack_string_subrecord, pack_subrecord, pack_tes4_header,
                                     pack_top_group)
from tools.esm.tes5_esm_reader import read_tes5_file
from tools.release import make_game_select_esp as select
from tools.release.enderal_files import compile_scripts, enderal_data

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOD_NAME = 'EnderalGameSelect'
PLUGIN_NAME = MOD_NAME + '.esp'
#: Our scripts, and those inherited from TESGameSelect, each with the repo folder its source is in.
SOURCES = {'EnderalGameSelect': ('QF_MQ101_0003372B', 'EnderalGameSelectMQ101', 'EnderalGameSelectQuest',
                                 'EnderalGameSelectTravel', 'EnderalGameSelectTravelPlayer'),
           'TESGameSelect': select.SCRIPTS}

#: The menus' games: TESGameSelect's, but the one always present is Enderal.
GAMES = [('Enderal', (), 'A dream of fire waits beneath a summer sky.', 'GAME_SKYRIM')] + select.BUTTONS[1:]

#: Records of ours only this plugin has, past the travel menus' growing block.
FID_CELL, FID_CELL_MARKER, FID_CELL_FLOOR, FID_FLOOR = range(0x01002000, 0x01002004)
FLOOR_MODEL = 'Architecture\\WhiteRun\\WRInteriors\\WRIntFloorSTMid01Large.nif'
#: Enderal's quest after the prologue (MQ01, uncharted land).
FID_AFTER_PROLOGUE = 0x0002EBA0
#: MQ101's new-game fragment in Enderal: (stage, log entry), script, function.
MQ101_FRAGMENT = ((10, 0), 'QF_MQ101', 'Fragment_332')
MQ101_SCRIPT = 'EnderalGameSelectMQ101'
FID_DOBJ = 0x00000031
PERSISTENT = 0x00000400
INTERIOR_CELL = 0x0001
CELL_CHILDREN, CELL_PERSISTENT = 6, 8


def takeover_vmad(vmad: bytes) -> bytes:
    """Enderal's MQ101 VMAD with our script attached and its new-game fragment pointed at RunTakeover."""
    version, obj_format, count = struct.unpack_from('<HHH', vmad, 0)
    pos = 6
    for _ in range(count):
        pos = select.skip_script_entry(vmad, pos)
    key, script, function = MQ101_FRAGMENT
    old = (struct.pack('<IIB', *key, 1) + select.pack_wstring(script) + select.pack_wstring(function))
    if vmad.count(old, pos) != 1:
        raise SystemExit(f"Enderal's MQ101 no longer runs {script}.{function} at stage {key[0]}; "
                         'refusing to retarget another fragment')
    new = (struct.pack('<IIB', *key, 1) + select.pack_wstring(MQ101_SCRIPT) + select.pack_wstring('RunTakeover'))
    ours = select.pack_script_entry(MQ101_SCRIPT, {
        'Selector': select.FID_QUST, 'HoldingCellMarker': FID_CELL_MARKER, 'GameHour': select.FID_GAMEHOUR,
        'StashChest': select.FID_STASH_CHEST, 'Travel': select.FID_TRAVEL_QUST})
    return struct.pack('<HHH', version, obj_format, count + 1) + vmad[6:pos] + ours + vmad[pos:].replace(old, new)


def build_mq101(record) -> bytes:
    """Enderal's MQ101 verbatim but for its VMAD."""
    body = b''.join(pack_subrecord(s.type, takeover_vmad(s.data) if s.type == 'VMAD' else s.data)
                    for s in record.subrecords)
    return pack_record('QUST', select.FID_MQ101, record.flags, body)


def build_holding_cell() -> bytes:
    """The CELL top group: one dark interior with a floor and the marker the player waits at."""
    cell = pack_record('CELL', FID_CELL, 0, pack_string_subrecord('EDID', 'TESGSHoldingCell')
                       + pack_subrecord('DATA', struct.pack('<H', INTERIOR_CELL))
                       + pack_subrecord('XCLL', bytes(92)) + pack_formid_subrecord('LTMP', 0))
    refs = b''.join(pack_record('REFR', fid, PERSISTENT, pack_formid_subrecord('NAME', base)
                                + pack_subrecord('DATA', struct.pack('<6f', 0, 0, height, 0, 0, 0)))
                    for fid, base, height in ((FID_CELL_MARKER, select.FID_XMARKER_HEADING, 8.0),
                                              (FID_CELL_FLOOR, FID_FLOOR, 0.0)))
    label = struct.pack('<I', FID_CELL)
    children = pack_group(CELL_CHILDREN, label, pack_group(CELL_PERSISTENT, label, refs))
    number = FID_CELL & 0xFFFFFF
    sub_block = pack_group(3, struct.pack('<i', number // 10 % 10), cell + children)
    return pack_top_group('CELL', pack_group(2, struct.pack('<i', number % 10), sub_block))


def build_statics() -> bytes:
    """The holding cell's floor, and Skyrim's HighPolyBookTest01, the model every converted scroll shows."""
    floor = (pack_string_subrecord('EDID', 'TESGSHoldingFloor') + pack_obnd(-256, -256, -16, 256, 256, 0)
             + pack_string_subrecord('MODL', FLOOR_MODEL) + pack_subrecord('DNAM', struct.pack('<fI', 90.0, 0)))
    book = (pack_string_subrecord('EDID', 'HighPolyBookTest01') + pack_obnd(-146, -13, -6, 9, 13, 17)
            + pack_string_subrecord('MODL', 'Clutter\\Books\\TestBook01HighPoly.nif')
            + pack_subrecord('DNAM', struct.pack('<fI', 90.0, 0)))
    return pack_record('STAT', FID_FLOOR, 0, floor) + pack_record('STAT', 0x00076E8F, 0, book)


def build_faction(fid: int, edid: str, name: str, ally: int, reaction: int, flags: int) -> bytes:
    """A Skyrim faction Enderal lacks, with its one relation (`reaction` 1 enemy, 2 ally) when `ally` is set."""
    subs = pack_string_subrecord('EDID', edid) + pack_string_subrecord('FULL', name)
    if ally:
        subs += pack_subrecord('XNAM', struct.pack('<IiI', ally, 0, reaction))
    subs += pack_subrecord('DATA', struct.pack('<I', flags))
    subs += pack_subrecord('CRVA', b'\x01\x01' + bytes(18)) + pack_subrecord('VENV', bytes(12))
    return pack_record('FACT', fid, 0, subs)


def default_objects(records: list) -> bytes:
    """Enderal's DOBJ over its masters `records` (later wins), without the battle music a converted game sets."""
    wanted = {}
    for record in records:
        data = next(s.data for s in record.subrecords if s.type == 'DNAM')
        for at in range(0, len(data) - 7, 8):
            fid = struct.unpack_from('<I', data, at + 4)[0]
            if not fid >> 24:
                wanted[data[at:at + 4]] = fid
    wanted.pop(DOBJ_BATTLE_MUSIC_TAG, None)
    body = b''.join(tag + struct.pack('<I', fid) for tag, fid in wanted.items())
    return pack_record('DOBJ', FID_DOBJ, 0, pack_string_subrecord('EDID', 'DefaultObjectManager')
                       + pack_subrecord('DNAM', body))


def _records(path: str, types: set) -> dict:
    """{(type, FormID): record} of the `types` in the plugin at `path`."""
    _header, records, _localized = read_tes5_file(path, parse_types=types)
    return {(r.type, r.form_id): r for r in records if r.type in types}


def build_plugin(skyrim_esm: str, enderal: str):
    """(plugin bytes, record count) from vanilla `skyrim_esm`, for the scroll, and Enderal's Data folder."""
    scroll = _records(skyrim_esm, {'BOOK'})[('BOOK', select.FID_ELDER_SCROLL)]
    base = _records(os.path.join(enderal, 'Skyrim.esm'), {'QUST', 'DOBJ'})
    update = _records(os.path.join(enderal, 'Update.esm'), {'DOBJ'})
    globs = [select.build_glob(f, e) for f, e in select.GLOBALS]
    globs.append(select.build_glob(select.FID_GLOB_CURRENT, 'TESGS_CurrentGame'))
    lists = (select.build_form_list(select.FID_FLST_MENUS, 'TESGSGameSelectMenus', select.FID_MESG,
                                    select.MESG_VARIANTS)
             + select.build_form_list(select.FID_FLST_TRAVEL, 'TESGSTravelMenus', select.FID_MESG_TRAVEL,
                                      select.TRAVEL_VARIANTS))
    menus = ([select.build_prompt(m, GAMES) for m in range(select.MESG_VARIANTS)]
             + [select.build_travel_menu(m, GAMES) for m in range(select.TRAVEL_VARIANTS)])
    quests = (select.build_qust('EnderalGameSelectQuest')
              + select.build_travel_quest('EnderalGameSelectTravel', 'EnderalGameSelectTravelPlayer', {
                  'StashChest': select.FID_STASH_CHEST, 'HoldingCellMarker': FID_CELL_MARKER,
                  'AfterPrologue': FID_AFTER_PROLOGUE})
              + build_mq101(base[('QUST', select.FID_MQ101)]))
    factions = (build_faction(0x00086EEE, 'IsGuardFaction', 'Is Guard Faction', 0, 0, 0x8001)
                + build_faction(0x0009E0C9, 'MagicAllegianceFaction', 'Magic Allegiance Faction', 0x0009E0C9, 2, 0))
    marker = pack_string_subrecord('EDID', 'MapMarkerRefType') + pack_subrecord('CNAM', b'\xc8\xc8\xc8\x00')
    groups = [pack_top_group('GLOB', b''.join(globs)), pack_top_group('FACT', factions),
              pack_top_group('BOOK', select.build_scroll(scroll)), pack_top_group('STAT', build_statics()),
              build_holding_cell(), pack_top_group('QUST', quests), pack_top_group('FLST', lists),
              pack_top_group('MESG', b''.join(menus)),
              pack_top_group('DOBJ', default_objects([base[('DOBJ', FID_DOBJ)], update[('DOBJ', FID_DOBJ)]])),
              pack_top_group('LCRT', pack_record('LCRT', 0x0010F63C, 0, marker))]
    count = sum(count_records_and_groups(g) for g in groups)
    header = pack_tes4_header(['Skyrim.esm'], num_records=count, next_object_id=(FID_FLOOR + 1) & 0xFFFFFF,
                              author='TESConversion', is_esm=False,
                              description='Threads of Prophecy for Enderal - begin converted games, and travel')
    return header + b''.join(groups), count


def stage_sources(outdir: str) -> str:
    """Copy every script source into the mod; returns the folder."""
    target = os.path.join(outdir, 'scripts', 'source')
    os.makedirs(target, exist_ok=True)
    for folder, names in SOURCES.items():
        for name in names:
            shutil.copyfile(os.path.join(ROOT, folder, 'scripts', 'source', name + '.psc'),
                            os.path.join(target, name + '.psc'))
    return target


def build(outdir: str, compile_psc: bool = True) -> bool:
    """Build the whole Data folder into `outdir`; True when it is shippable."""
    config = load_config()
    enderal = enderal_data(config)
    skyrim = select.resolve_skyrim_esm()
    if not enderal or not skyrim:
        return False
    data, count = build_plugin(skyrim, enderal)
    sources = stage_sources(outdir)
    path = os.path.join(outdir, PLUGIN_NAME)
    with open(path, 'wb') as f:
        f.write(data)
    os.makedirs(os.path.join(outdir, 'seq'), exist_ok=True)
    with open(os.path.join(outdir, 'seq', MOD_NAME + '.seq'), 'wb') as f:
        f.write(struct.pack('<I', select.FID_TRAVEL_QUST))
    print(f'Wrote {path} ({len(data)} bytes, HEDR numRecords={count})')
    if not compile_psc:
        return True
    return compile_scripts(enderal, [n for names in SOURCES.values() for n in names], sources,
                           os.path.join(outdir, 'scripts'), [os.path.join(ROOT, MOD_NAME, 'headers')])


def main() -> int:
    """CLI entry point; 0 when the mod was built."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--outdir', default=str(DATA_ROOT / 'output' / MOD_NAME))
    ap.add_argument('--no-compile', action='store_true', help='the plugin only')
    args = ap.parse_args()
    return 0 if build(args.outdir, not args.no_compile) else 1


if __name__ == '__main__':
    sys.exit(main())
