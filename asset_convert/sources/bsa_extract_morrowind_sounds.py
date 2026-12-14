"""
The bark and `Say` recordings a Morrowind plugin ships.

Morrowind keeps voice recordings loose under `Sound\\Vo\\` and finds them by
race and sex folder, not by a record path, so each speaker's line is pointed at
from the TES4 voice layout here (`source_view.add_aliases`); nothing is copied. Sound effects are loose files like any other and
come across through `loose_assets`.

See: docs/commentary/asset_convert_audio.md#morrowind-barks
"""

import os

from asset_convert.audio.morrowind_voice import bark_aliases, say_aliases
from asset_convert.sources.source_view import add_aliases

#: The staging bucket of a scripted `Say` line; the importer's voicemap names its real folders.
_SAY_VOICE_FOLDER = 'Imperial'


def collect_bark_voices(extract_dir, source_file) -> list:
    """`(info_fid, race_edid, sex, named_file)` for each exported bark.

    Reads what the export already wrote, so the FormID naming the staged file
    is the one the importer converts. A scripted `Say` line carries no race --
    it is spoken by whoever runs the script -- and falls back to the generic
    voice folder rather than being skipped.
    See: docs/commentary/asset_convert_audio.md#morrowind-barks
    """
    from output_layout import record_dir
    from tes5_import.base.equivalents import TES4_RACE_FID_TO_EDID
    from tes5_import.base.text_reader import parse_export_file
    own = str(record_dir(str(extract_dir), source_file))
    barks = []
    for rec in parse_export_file(os.path.join(own, 'INFO.txt')):
        named = rec.get('MorrowindVoice')
        if not named:
            continue
        race = rec.get('BarkRace')
        edid = (TES4_RACE_FID_TO_EDID.get(int(race, 16) & 0x00FFFFFF)
                if race else _SAY_VOICE_FOLDER)
        barks.append((int(rec.get('FormID', '0'), 16), edid,
                      rec.get('BarkSex', '0'), named))
    return barks


def collect_say_sounds(extract_dir, source_file) -> list:
    """The recording each mouthless `Say` SOUN of this plugin names.

    See: docs/commentary/morrowind_runtime.md#scripted-say
    """
    from output_layout import record_dir
    from tes5_import.base.text_reader import parse_export_file
    own = str(record_dir(str(extract_dir), source_file))
    return [rec['FNAM.Filename']
            for rec in parse_export_file(os.path.join(own, 'SOUN.txt'))
            if rec.get('MorrowindSay') and rec.get('FNAM.Filename')]


def stage_voices(extract_dir, source_file, sound_dir) -> int:
    """Point at every bark and `Say` recording this plugin's export names, from the voice layout; how many.

    See: docs/commentary/asset_convert_audio.md#morrowind-barks
    """
    from output_layout import record_dir
    rows = {**bark_aliases(collect_bark_voices(extract_dir, source_file), sound_dir, os.path.basename(source_file)),
            **say_aliases(collect_say_sounds(extract_dir, source_file), sound_dir)}
    add_aliases(record_dir(str(extract_dir), source_file), {path: (src, '') for path, src in rows.items()})
    return len(rows)
