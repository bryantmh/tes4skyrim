"""Notes to the voice actor inside Fallout's lines.

See: docs/commentary/tes5_import_dialogue.md#fallout-directions
"""

import pytest

from tes5_import.base.directions_falloutnv import without_directions
from tes5_import.base.text_reader import parse_export_directory


@pytest.mark.parametrize('text, shown', [
    ("{slight threat}I'm tired.", "I'm tired."), ('Ethel!{Pause} Soon.', 'Ethel! Soon.'), ('{a{b}c}Hi', 'Hi'),
    ('{thrilled}}It is?', 'It is?'), ('Whelp? {KAI-zar)Caesar awaits!', 'Whelp? '), ('Hello.', 'Hello.')])
def test_braces_go_as_the_game_takes_them(text, shown):
    """RemoveCurlyContent counts depth, and drops a closing brace that closes nothing."""
    assert without_directions(text) == shown


def _export(folder, version: str) -> list:
    """A one-line plugin's records, written by the game of that format version."""
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(f'HEDR.Version={version}\n', encoding='utf-8')
    rows = {'INFO': ['Response[0].ResponseText={Grunt.}', 'RNAM={Speech}Let me in.', 'Response[0].ActorNotes={loud}'],
            'DIAL': ['FULL={Speech >= 65}']}
    for number, (sig, fields) in enumerate(rows.items(), 1):
        lines = ['---RECORD_BEGIN---', f'Signature={sig}', f'FormID=0000000{number}', *fields, '---RECORD_END---', '']
        (folder / f'{sig}.txt').write_text('\n'.join(lines), encoding='utf-8')
    return sorted(parse_export_directory(str(folder)), key=lambda rec: rec['FormID'])


def test_a_fallout_export_is_read_without_them(tmp_path):
    """The words, the prompt; not the notes field, nor the only name a topic has. Oblivion's braces are text."""
    line, topic = _export(tmp_path / 'nv', '1.34')
    assert (line['Response[0].ResponseText'], line['RNAM'], line['Response[0].ActorNotes']) == (' ', 'Let me in.', '{loud}')
    assert topic['FULL'] == '{Speech >= 65}'
    assert _export(tmp_path / 'ob', '1.0')[0]['Response[0].ResponseText'] == '{Grunt.}'
