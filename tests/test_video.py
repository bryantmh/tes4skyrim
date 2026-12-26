"""Which videos a plugin ships, and that TESGameSelect asks for each intro by the shipped name.

See: docs/commentary/tesgameselect.md#intro-movies
"""
import re
from pathlib import Path

import pytest

from asset_convert import video

SELECTOR = Path(__file__).resolve().parent.parent / 'TESGameSelect' / 'scripts' / 'source' / 'TESGameSelectQuest.psc'


def _game(root, ini, text, exe='game.exe'):
    """A game folder holding `ini` (cp1252) and `exe`; its Data folder."""
    (root / 'Data' / 'Video').mkdir(parents=True)
    (root / exe).write_bytes(b'')
    (root / ini).write_bytes(text.encode('cp1252'))
    return root / 'Data'


def _export(root, header='Encoding=cp1252\n', scripts=''):
    """An export folder with one header and one script file."""
    folder = root / 'export' / 'Plugin.esm'
    folder.mkdir(parents=True)
    (folder / '_HEADER.txt').write_text(header, encoding='utf-8')
    (folder / 'SCPT.txt').write_text(scripts, encoding='utf-8')
    return folder


@pytest.mark.parametrize('ini, text, exe, expected', [
    ('Morrowind.ini', '[Movies]\r\nNew Game=arktintro.bik\r\nLoading=mw_load.bik\r\n', 'game.exe', 'arktintro.bik'),
    ('Morrowind.ini', '[General]\r\n', 'game.exe', 'mw_intro.bik'),
    ('Oblivion_default.ini', '[General]\r\nSIntroSequence=a.bik\r\n', 'game.exe', 'OblivionIntro.bik'),
    ('Oblivion.ini', '[General]\r\nSOblivionIntro=\r\nx=1\r\n', 'game.exe', ''),
    ('Fallout_default.ini', 'sIntroMovie=Fallout INTRO Vsk.bik\r\n', 'Fallout3.exe', 'Fallout INTRO Vsk.bik'),
    ('Fallout_default.ini', 'sIntroMovie=Fallout INTRO Vsk.bik\r\n', 'FalloutNV.exe', ''),
])
def test_the_games_ini_names_its_intro(tmp_path, ini, text, exe, expected):
    """The authored setting wins, the exe's default stands in for an absent key, and New Vegas plays none."""
    assert video.intro_video(_export(tmp_path), _game(tmp_path / 'game', ini, text, exe)) == expected


def test_a_plugin_with_masters_has_only_the_intro_its_script_sets(tmp_path):
    """A DLC ships no second copy of its game's intro; Morroblivion ships the one its start script names."""
    data = _game(tmp_path / 'game', 'Oblivion.ini', '')
    header = 'Master[0]=Oblivion.esm\n'
    assert video.intro_video(_export(tmp_path / 'dlc', header), data) == ''
    setter = ('SCTX=SetStringIniSetting "SOblivionIntro:General|OblivionIntro.bik"\n'
              'SetStringIniSetting "SOblivionIntro:General|mw_intro.bik"\n')
    assert video.intro_video(_export(tmp_path / 'ob', header, setter), data) == 'mw_intro.bik'


def test_an_intro_ships_under_its_plugins_name(tmp_path, monkeypatch):
    """The intro is renamed, a scripted video keeps its name, and a second run copies nothing."""
    data = _game(tmp_path / 'game', 'Oblivion.ini', '')
    rec_dir = _export(tmp_path, scripts='SCTX=playbink "Outro.bik"\n')
    for name in ('OblivionIntro.bik', 'Outro.bik'):
        (data / 'Video' / name).write_bytes(b'BIKi' + name.encode())
    monkeypatch.setattr(video, 'record_dir', lambda *_: rec_dir)
    monkeypatch.setattr(video, 'asset_root', lambda *_: rec_dir)
    monkeypatch.setattr(video, 'plugin_out_root', lambda *_: tmp_path / 'out')
    assert video.convert_videos('Plugin.esm', 'export', 'output', data)['copied'] == 2
    assert {p.name for p in (tmp_path / 'out' / 'Video').iterdir()} == {'Outro.bik', 'Plugin.esm Intro.bik'}
    assert video.convert_videos('Plugin.esm', 'export', 'output', data)['cached'] == 2


def test_the_selector_asks_for_the_shipped_name():
    """`PlayIntro` spells the file as `intro_file_name` does."""
    asked = re.search(r'PlayBink\(plugin \+ "([^"]+)"', SELECTOR.read_text(encoding='utf-8'))
    assert video.intro_file_name('X.esm') == 'X.esm' + asked.group(1)
