"""The `<plugin>.ini` that puts a converted plugin on the engine's in-memory list.

See: docs/commentary/tes5_import_pipeline.md#plugin-ini-in-memory
"""
import os

from tes5_import.pipeline_finalize import VANILLA_IN_MEMORY, _write_plugin_ini


def _plugin(root, name):
    """Create `<root>/<name>/<name>` and return its path."""
    folder = root / name
    folder.mkdir()
    path = folder / name
    path.write_bytes(b'TES4')
    return str(path)


def test_list_names_vanilla_masters_siblings_and_plugin(tmp_path):
    """The list starts with the game's five, then masters, converted siblings and the plugin, each once."""
    _plugin(tmp_path, 'FalloutNV.esm')
    (tmp_path / 'TESGameSelect').mkdir()
    path = _plugin(tmp_path, 'Fallout3.esm')
    _write_plugin_ini(path, ['Skyrim.esm'])
    with open(os.path.join(tmp_path, 'Fallout3.esm', 'Fallout3.ini'), newline='') as f:
        text = f.read()
    assert text == '[Archive]\r\nsEsmToLoadInMemoryList=%s, Fallout3.esm, FalloutNV.esm\r\n' % ', '.join(
        VANILLA_IN_MEMORY)
