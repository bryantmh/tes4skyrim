"""Import flags a plugin ESM when it needs it, with its masters, and the user's answers win.

See: docs/commentary/tes5_import_override.md#automatic-flag
"""

import struct

import pytest

from tools.esm import make_master


def _plugin(path, refs: int = 0, masters: tuple = (), flags: int = 0) -> str:
    """A plugin of `refs` empty references in one CELL group, listing `masters`."""
    body = b"".join(b"MAST" + struct.pack("<H", len(m) + 1) + m.encode() + b"\0" for m in masters)
    head = b"TES4" + struct.pack("<II", len(body), flags) + b"\0" * 12 + body
    placed = (b"REFR" + b"\0" * 20) * refs
    nested = b"GRUP" + struct.pack("<I4sI", 24 + len(placed), b"\0" * 4, 9) + b"\0" * 8 + placed
    path.write_bytes(head + b"GRUP" + struct.pack("<I4sI", 24 + len(nested), b"CELL", 0) + b"\0" * 8 + nested)
    return str(path)


def _flagged(path) -> bool:
    """Whether the plugin carries the ESM bit."""
    return bool(make_master.read_header(str(path))[0] & make_master.FLAG_ESM)


@pytest.fixture(autouse=True)
def small_limit(monkeypatch):
    """Ten references are the most an unflagged plugin may hold."""
    monkeypatch.setattr(make_master, "MASTER_REFS", 10)


def test_only_a_plugin_over_the_limit_is_flagged(tmp_path):
    """Ten references stay an ESP, eleven do not."""
    small, big = _plugin(tmp_path / "Small.esp", 10), _plugin(tmp_path / "Big.esp", 11)
    assert make_master.flag_imported(small, {}, {}) == [] and not _flagged(small)
    assert make_master.flag_imported(big, {}, {}) == ["Big.esp"] and _flagged(big)
    assert make_master.flag_imported(str(tmp_path / "Gone.esp"), {}, {}) == []


def test_the_masters_a_flagged_plugin_rests_on_are_flagged_with_it(tmp_path):
    """An ESM may not master a plain ESP, however small; a later import of that master alone flags it again."""
    base = _plugin(tmp_path / "Base.esp")
    middle = _plugin(tmp_path / "Middle.esp", masters=("Base.esp",))
    top = _plugin(tmp_path / "Top.esp", 11, ("Skyrim.esm", "Middle.esp"))
    built = {"base.esp": base, "middle.esp": middle, "top.esp": top}
    assert set(make_master.flag_imported(top, {}, built)) == {"Base.esp", "Middle.esp", "Top.esp"}
    _plugin(tmp_path / "Base.esp")
    assert make_master.flag_imported(base, {}, built) == ["Base.esp"]


def test_the_users_answers_win(tmp_path):
    """A small plugin on the list is flagged and a big one on the other is not, whatever the case."""
    small, big = _plugin(tmp_path / "Small.esp"), _plugin(tmp_path / "Big.esp", 11)
    config = {make_master.CONFIG_KEY: ["SMALL.esp"], make_master.NEVER_KEY: ["big.ESP"]}
    assert make_master.needs_flag(small, config) and not make_master.needs_flag(big, config)


def test_changing_the_flag_drops_the_mods_saved_summary(tmp_path):
    """Install & play rereads a mod whose plugin was reflagged; an unchanged flag keeps the summary."""
    from output_layout import SUMMARY_NAME

    plugin, saved = _plugin(tmp_path / "Tamriel.esp", flags=make_master.FLAG_ESM), tmp_path / SUMMARY_NAME
    saved.write_text("{}")
    make_master.set_flag(plugin, True)
    assert saved.is_file()
    make_master.set_flag(plugin, False)
    assert not saved.is_file()


def test_the_advanced_tab_flags_chains_and_goes_back_to_automatic(tmp_path, monkeypatch):
    """A tick takes the masters along, an untick what rests on the plugin, and both are saved; automatic forgets them."""
    from core.gui import loadorder

    built = {"Base.esp": _plugin(tmp_path / "Base.esp"), "Top.esp": _plugin(tmp_path / "Top.esp", 11, ("Base.esp",))}

    class FakeSession:
        """The saved settings and output of a session."""

        def __init__(self):
            """Nothing saved."""
            self.cfg = {}

        def save(self, key, value):
            """Keep a setting."""
            self.cfg[key] = value

        def out_root(self):
            """Where the plugins are."""
            return tmp_path

    monkeypatch.setattr(loadorder, "converted", lambda _session: sorted(built))
    monkeypatch.setattr(loadorder, "converted_plugin_files", lambda _root: built)
    monkeypatch.setattr(loadorder, "resolve", lambda name, _root: built[name])
    monkeypatch.setattr(loadorder, "is_master_export", lambda _folder: False)
    session = FakeSession()
    pick = loadorder.MasterPick(session)
    pick.toggle("Top.esp", True)
    assert _flagged(built["Base.esp"]) and session.cfg["masterPlugins"] == ["Base.esp", "Top.esp"]
    pick.toggle("Base.esp", False)
    assert not _flagged(built["Top.esp"]) and session.cfg["neverMasterPlugins"] == ["Base.esp", "Top.esp"]
    assert session.cfg["masterPlugins"] == []
    pick.automatic()
    assert pick.ticked == {"Base.esp", "Top.esp"} and not session.cfg["neverMasterPlugins"]
