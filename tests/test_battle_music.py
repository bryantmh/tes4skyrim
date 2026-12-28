"""The side file that tells LegacyRuntime which battle music a plugin's lands play.

See: docs/commentary/tes_runtime_battle_music.md#lists
"""
import json
from types import SimpleNamespace

from core.runtime_paths import SIDECAR_DIR
from tes5_import.record_types.music import battle_music, musc_editor_id, write_battle_sidecar


def _writer(masters, forms):
    """A writer whose masters hold the music types `forms` ({EditorID: FormID})."""
    index = SimpleNamespace(find_by_edid=lambda _sig, edid: forms.get(edid))
    return SimpleNamespace(masters=masters, adoption=SimpleNamespace(master_index=index))


def test_a_plugins_own_battle_music_comes_first():
    """A game with battle tracks plays them in its lands, whatever its masters have."""
    forms = {musc_editor_id('Oblivion.esm', 'battle'): 0x01000001}
    assert battle_music(0x02000005, _writer(['Skyrim.esm', 'Oblivion.esm'], forms)) == 0x02000005


def test_an_add_on_takes_its_nearest_masters():
    """An add-on with no battle tracks plays the last master's that has some."""
    forms = {musc_editor_id('Oblivion.esm', 'battle'): 0x01000001,
             musc_editor_id('Morrowind_ob.esm', 'battle'): 0x02000001}
    masters = ['Skyrim.esm', 'Oblivion.esm', 'Morrowind_ob.esm', 'Quiet.esp']
    assert battle_music(None, _writer(masters, forms)) == 0x02000001


def test_no_battle_music_anywhere_is_skyrims():
    """Without any, no side file is wanted: the runtime plays Skyrim's there."""
    assert battle_music(None, _writer(['Skyrim.esm'], {})) is None
    assert battle_music(None, SimpleNamespace(masters=['Skyrim.esm'], adoption=None)) is None


def test_the_side_file_names_the_music_by_its_owner(tmp_path):
    """The FormID is written under the plugin that owns it: a master, or the plugin itself."""
    writer = _writer(['Skyrim.esm', 'Oblivion.esm'], {})
    for battle, wanted in ((0x01BCFE55, 'Oblivion.esm:BCFE55'), (0x02000801, 'Knights.esp:000801')):
        write_battle_sidecar(battle, writer, str(tmp_path / 'Knights.esp'))
        written = json.loads((tmp_path / SIDECAR_DIR / 'Knights.battlemusic.json').read_text('utf-8'))
        assert written == {'plugin': 'Knights.esp', 'battle': wanted}
