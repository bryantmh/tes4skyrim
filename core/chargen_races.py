"""The race rows of the shared chargen table, apart from chargen_source.py so the window loads without the importer.

See: docs/commentary/core_gui.md#light-imports
"""
from asset_convert.sources.tes3_chain import source_chain
from script_convert.chargen_plan import chargen_records
from tes4_export.tes3_reader import read_file
from tes5_import.actors.attribute_tables import race_lines as tes4_races
from tes5_import.dialogue.morrowind_autocalc import parse_race
from tes5_import.dialogue.morrowind_sidecar_source import race_lines as tes3_races


def race_rows(export_root, folder: str, plugin: str) -> list:
    """`race.<Skyrim race>=id|8 male|8 female` for the game's playable races, its masters' included: a game with no
    races of its own (Fallout) starts its player's attributes from them."""
    races = chargen_records(folder, plugin, ('RACE',))['RACE']
    if races:
        return ['race.' + line for line in tes4_races(races)]
    found = {rec.record_id: parse_race(rec) for _name, path in source_chain(str(export_root), plugin)
             for rec in read_file(path)[1] if rec.type == 'RACE' and not rec.deleted}
    return ['race.' + line for _form, line in sorted(tes3_races(found).items())]
