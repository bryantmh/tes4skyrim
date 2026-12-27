"""Installing into Skyrim and Enderal side by side: which mods, which folders and which registrations each gets.

Every folder here is a temporary one: nothing touches a real MO2 instance, Vortex or game.
"""

from types import SimpleNamespace

from core.gui import destinations, install
from core.gui import install_mods as mods
from core.gui.destinations import ENDERAL, SKYRIM
from core.gui.install_view import InstallView, read_rows
from core.gui.loadorder_view import ENDERAL_EXTRAS, LoadOrderView
from core.mo2 import find_mo2


def _output(tmp_path):
    """An output folder with a game, both start mods and Nehrim's Enderal mod."""
    out = tmp_path / "output"
    for folder, plugin in (("Nehrim.esm", "Nehrim.esm"), ("TESGameSelect", "TESGameSelect.esp"),
                           ("EnderalGameSelect", "EnderalGameSelect.esp"),
                           ("Nehrim Enderal Progression", "NehrimEnderalProgression.esp")):
        (out / folder).mkdir(parents=True)
        (out / folder / plugin).write_bytes(b"TES4")
    return out


def _instance(root, game: str, extra: str = ""):
    """An MO2 instance folder managing `game`."""
    (root / "profiles" / "Default").mkdir(parents=True)
    (root / "ModOrganizer.ini").write_text(f"[General]\ngameName={game}\n{extra}", encoding="utf-8")
    return root


def test_each_game_lists_its_own_start_mod_and_shares_the_rest(tmp_path):
    """A converted game is offered to both; a start mod only to the game it is made for."""
    out = _output(tmp_path)
    assert [r.mod.name for r in read_rows(out, "zips", "")] == ["Nehrim.esm", "TESGameSelect"]
    assert [r.mod.name for r in read_rows(out, "zips", "", ENDERAL)] == [
        "EnderalGameSelect", "Nehrim Enderal Progression", "Nehrim.esm"]


def test_a_mod_can_be_installed_in_one_game_and_not_the_other(tmp_path):
    """The two staging folders are tracked apart, from one output."""
    out = _output(tmp_path)
    nehrim = next(m for m in mods.list_mods(out) if m.name == "Nehrim.esm")
    entries = mods.files(nehrim)
    install.install_all(tmp_path / "enderal", [(nehrim, entries)], out, lambda _line: None)
    summary = mods.summarize(entries)
    assert install.mod_status(tmp_path / "enderal", nehrim, summary) == "installed"
    assert install.mod_status(tmp_path / "skyrim", nehrim, summary) == "new"


def test_vortex_registers_a_mod_under_the_chosen_game(monkeypatch):
    """Every state path names Enderal's Vortex id, and none names Skyrim's."""
    calls = []
    monkeypatch.setattr(install, "vortex_cli", lambda _exe, args, _log: calls.append(args))
    monkeypatch.setattr(install.vortex_state, "read_setting", lambda key: key.split("###")[3])
    install.vortex_register("V.exe", ["A"], lambda _line: None, ENDERAL.vortex)
    install.vortex_unregister("V.exe", ["A"], lambda _line: None, ENDERAL.vortex)
    assert all(a.startswith("persistent.mods.enderalspecialedition.A") for args in calls for a in args[1::2])


def test_mo2_finds_each_games_own_instance(tmp_path, monkeypatch):
    """Skyrim's lookup never returns Enderal's instance, nor the other way round."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("core.mo2._user_value", lambda *_a: "")
    skyrim = _instance(tmp_path / "ModOrganizer" / "Skyrim", "Skyrim Special Edition")
    assert find_mo2("", ENDERAL.instances) is None
    enderal = _instance(tmp_path / "ModOrganizer" / "Enderal", "Enderal Special Edition")
    assert find_mo2().dir == skyrim
    assert find_mo2("", ENDERAL.instances).dir == enderal


def test_skse_starts_under_the_title_the_instance_gives_it(tmp_path):
    """The title is the one of the program running skse64_loader.exe, else MO2's name for Skyrim's."""
    programs = ("[customExecutables]\n1\\title=Launcher\n1\\binary=C:/E/Launcher.exe\n"
                "2\\title=Enderal (SKSE)\n2\\binary=C:/E/skse64_loader.exe\n")
    assert find_mo2(str(_instance(tmp_path / "e", "Enderal Special Edition", programs))).skse_title() == "Enderal (SKSE)"
    assert find_mo2(str(_instance(tmp_path / "s", "Skyrim Special Edition"))).skse_title() == "SKSE"


def _view(enderal: str, saved: str):
    """An InstallView with no window, on a PC with Enderal at `enderal` and `saved` as the game chosen last."""
    view = InstallView.__new__(InstallView)
    view.ctx = SimpleNamespace(ui=SimpleNamespace(), session=SimpleNamespace(cfg={destinations.GAME_CONFIG_KEY: saved}))
    view._setup, view.refresh = (lambda: SimpleNamespace(enderal=enderal)), (lambda: None)
    view.setup_changed()
    return view


def test_the_switch_shows_only_with_enderal_installed():
    """Without Enderal a saved choice of it falls back to Skyrim and no switch is shown."""
    with_it, without = _view("C:/E/Data", "enderal"), _view("", "enderal")
    assert with_it.game is ENDERAL and len(with_it.ctx.ui.install_games) == 2 and with_it.ctx.ui.install_game == 1
    assert without.game is SKYRIM and len(without.ctx.ui.install_games) == 0


def test_enderals_mods_are_offered_only_where_they_can_be_built(tmp_path, monkeypatch):
    """Neither without Enderal; only the start mod before Nehrim is converted; both after."""
    session = SimpleNamespace(cfg={}, out_root=lambda: tmp_path)
    monkeypatch.setattr("core.gui.loadorder_view.enderal_data", lambda _cfg: "")
    assert LoadOrderView._find_hidden(session) == ENDERAL_EXTRAS
    monkeypatch.setattr("core.gui.loadorder_view.enderal_data", lambda _cfg: "C:/E/Data")
    nehrim = tmp_path / "Nehrim.esm"
    monkeypatch.setattr("core.gui.loadorder_view.runner.converted_nehrim", lambda _session: nehrim)
    assert LoadOrderView._find_hidden(session) == {"enderal-nehrim"}
    nehrim.write_bytes(b"TES4")
    assert LoadOrderView._find_hidden(session) == frozenset()
