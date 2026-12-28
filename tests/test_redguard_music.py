"""Redguard's music: the play disc's tracks, and what each place plays."""

import struct

import pytest

from tes4_export.redguard_media import RAW_SECTOR
from tes4_export.redguard_music import NIGHT_PAUSE, PAUSE, cd_tracks, rotation, track_pcm
from tes5_import.record_types.music import build_listed_MUSC, build_music_records

ONE_IMAGE = ('FILE "REDGUARD.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
             '  TRACK 02 AUDIO\n    INDEX 00 00:00:02\n    INDEX 01 00:00:04\n  TRACK 03 AUDIO\n    INDEX 01 00:00:07\n')
FILE_EACH = ('FILE "d (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
             'FILE "d (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:00:02\n'
             'FILE "d (Track 3).bin" BINARY\n  TRACK 03 AUDIO\n    INDEX 01 00:00:00\n')


@pytest.mark.parametrize('sheet, spans', [(ONE_IMAGE, {2: (4, 7), 3: (7, None)}), (FILE_EACH, {2: (2, None), 3: (0, None)})])
def test_audio_tracks_are_read_from_either_kind_of_sheet(tmp_path, sheet, spans):
    """One image for the whole disc or one a track; the data track and a track's lead-in are left out."""
    (tmp_path / 'disc.cue').write_text(sheet)
    found = cd_tracks(str(tmp_path / 'disc.cue'))
    assert {n: (t.start, t.end) for n, t in found.items()} == {
        n: (start, end) for n, (start, end) in spans.items()}


def test_a_track_ends_where_the_next_begins(tmp_path):
    """The samples of track 2 in a whole-disc image."""
    (tmp_path / 'disc.cue').write_text(ONE_IMAGE)
    (tmp_path / 'REDGUARD.bin').write_bytes(b''.join(bytes([n]) * RAW_SECTOR for n in range(9)))
    pcm = track_pcm(cd_tracks(str(tmp_path / 'disc.cue'))[2])
    assert pcm == b''.join(bytes([n]) * RAW_SECTOR for n in (4, 5, 6))


def test_redguards_track_leads_every_turn():
    """A shared place starts each turn with Redguard's track; a place of its own mood plays nothing else."""
    turns = rotation(3, False)
    assert turns[0::5] == ['music/Named/Track 3.wav'] * 4
    assert turns[1::5] == [PAUSE] * 4 and turns[4::5] == [NIGHT_PAUSE] * 4
    assert rotation(4, True) == ['music/Named/Track 4.wav']
    assert rotation(6, False) == ['music/Named/Track 6.wav']


class _Writer:
    """Mints one id per key."""

    @staticmethod
    def derive_formid(site, key):
        """A stand-in FormID."""
        return 0x02000000 | sum(f'{site}|{key}'.encode())


def test_a_listed_type_points_at_the_tracks_the_manifest_makes():
    """The list keeps its order; its files are the manifest's MUSTs, and their folder gets no type of its own."""
    track = {'source_rel': 'music/named/track 3.wav', 'category': 'Named', 'stem': 'Track 3', 'game_path': 'x.xwm'}
    built = build_music_records({'tracks': [track]}, _Writer(), 'Redguard.esm')
    assert built['musc'] == [] and built['by_enum'] == {}
    musc = build_listed_MUSC({'FormID': '01000001', 'EditorID': 'RGMusicTrack3', 'Track[0]': 'music/Named/Track 3.wav',
                              'Track[1]': 'Skyrim:000C7027'}, _Writer())
    assert struct.pack('<II', built['must'][0][0], 0x000C7027) in musc
