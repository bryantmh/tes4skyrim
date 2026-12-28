"""Installing into Skyrim and Enderal side by side: which mods, which folders and which registrations each gets.

Every folder here is a temporary one: nothing touches a real MO2 instance, Vortex or game.
"""

from types import SimpleNamespace

from core.gui import destinations, enderal_nehrim, install
from core.gui import install_mods as mods
from core.gui.destinations import ENDERAL, SKYRIM
from core.gui.install_view import InstallView, read_rows, status_of
from core.mo2 import find_mo2


def _output(tmp_path):
    """An output folder with a game, both start mods and body patches, and Nehrim's files for Enderal."""
    out = tmp_path / "output"
    for folder, plugin in (("Nehrim.esm", "Nehrim.esm"), ("TESGameSelect", "TESGameSelect.esp"),
                           ("EnderalGameSelect", "EnderalGameSelect.esp"),
                           (SKYRIM.body_patch, "Body Slots Patch.esp"), (ENDERAL.body_patch, "Body Slots Patch.esp"),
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
    """A converted game is offered to both; a start mod and a body patch only to the game they are made for."""
    out = _output(tmp_path)
    assert [r.mod.name for r in read_rows(out, "zips", "")] == [
        "Body Slots Patch", "Nehrim.esm", "TESGameSelect"]
    assert [r.mod.name for r in read_rows(out, "zips", "", ENDERAL)] == [
        "Body Slots Patch (Enderal)", "EnderalGameSelect", "Nehrim.esm"]


def test_nehrim_goes_into_enderal_with_its_leveling_and_into_skyrim_without(tmp_path, monkeypatch):
    """The files are part of its mod there, in a zip of their own, and make it due again when they are out of date."""
    monkeypatch.setattr("output_layout.LEDGER_EXPORT", tmp_path / "ledger")
    out, built = _output(tmp_path), []
    nehrim = {game: next(r for r in read_rows(out, "zips", "", game) if r.mod.name == "Nehrim.esm").mod
              for game in (SKYRIM, ENDERAL)}
    names = {game: [e[0] for e in mods.files(mod)] for game, mod in nehrim.items()}
    assert names == {SKYRIM: ["Nehrim.esm"], ENDERAL: ["Nehrim.esm", "NehrimEnderalProgression.esp"]}
    assert (nehrim[SKYRIM].zip.name, nehrim[ENDERAL].zip.name) == ("Nehrim.esm.zip", "Nehrim.esm (Enderal).zip")
    monkeypatch.setattr(enderal_nehrim.subprocess, "run", lambda cmd, **_k: built.append(cmd) or SimpleNamespace(
        stdout="", stderr="", returncode=0))
    assert enderal_nehrim.stale(nehrim[ENDERAL]) and not enderal_nehrim.stale(nehrim[SKYRIM])
    for _again in range(2):
        enderal_nehrim.refresh(nehrim[ENDERAL], lambda _line: None)
    assert len(built) == 1
    for game, mod in nehrim.items():
        install.install_all(tmp_path / game.key, [(mod, mods.files(mod))], out, lambda _line: None)
        assert status_of(mod, mods.summary(mod), "vortex", str(tmp_path / game.key)) == "installed"
    (out / "Nehrim.esm" / "Nehrim.esm").write_bytes(b"TES4 again")
    assert enderal_nehrim.stale(nehrim[ENDERAL])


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
    view._pc, view.refresh = (lambda: SimpleNamespace(enderal=enderal)), (lambda: None)
    view.pc_checked()
    return view


def test_the_switch_shows_only_with_enderal_installed():
    """Without Enderal a saved choice of it falls back to Skyrim and no switch is shown."""
    with_it, without = _view("C:/E/Data", "enderal"), _view("", "enderal")
    assert with_it.game is ENDERAL and len(with_it.ctx.ui.install_games) == 2 and with_it.ctx.ui.install_game == 1
    assert without.game is SKYRIM and len(without.ctx.ui.install_games) == 0
