"""The menus under a game's name on Choose save a pick at once, and every known game has its drawing."""

from types import SimpleNamespace

import pytest

from core.gui import choice_menus, game_art, games, morrowind, redguard, remaster

OBLIVION = {"id": "oblivion", "tes3": False, "path": "C:/Oblivion/Data", "name": "Oblivion"}
NEHRIM = {"id": "nehrim", "tes3": False, "path": "D:/Nehrim/Data", "name": "Nehrim"}
REDGUARD = {"id": games.REDGUARD_ID, "tes3": False, "path": "D:/RG", "name": "Redguard"}
MORROWIND = {"id": "morrowind", "tes3": True, "path": "C:/Morrowind/Data Files", "name": "Morrowind"}


@pytest.fixture
def menus(monkeypatch):
    """A builder of (a game's window properties, its settings, the calls the Choose screen got)."""
    monkeypatch.setattr(remaster, "forget_step", lambda *_a: 0)
    monkeypatch.setattr(remaster, "find_install", lambda _cfg: "C:/Remastered")
    monkeypatch.setattr(remaster, "retoc_ready", lambda: True)
    monkeypatch.setattr(morrowind, "morroblivion_converted", lambda: True)
    monkeypatch.setattr(morrowind, "patch_built", lambda: True)
    monkeypatch.setattr(morrowind, "new_vegas_archive", lambda _dir: None)

    def _make(game, cfg, run=None, enderal=True):
        """The menus of `game` under settings `cfg`, runs going to `run`."""
        calls, ui = [], SimpleNamespace()
        names = [f"{game['name']}.esm"]
        ctx = SimpleNamespace(ui=ui, session=SimpleNamespace(cfg=cfg, save=cfg.__setitem__))
        view = SimpleNamespace(ctx=ctx, game=game, names=lambda _id: names, enderal=lambda: enderal,
                               use_play=lambda i: calls.append(("play", i)),
                               reload=lambda keep=None: calls.append(("reload", keep)))
        made = choice_menus.ChoiceMenus(view, run)
        view.paint_game = lambda: made.paint(game)
        made.paint(game)
        return ui, cfg, calls

    return _make


def test_picking_where_a_game_is_played_closes_the_menu(menus):
    """A new answer is handed on and the menu closes; the same answer only closes it."""
    ui, _cfg, calls = menus(OBLIVION, {})
    ui.open_choice("play")
    ui.pick_choice(0)
    assert ui.choice_open == "" and calls == []
    ui.open_choice("play")
    ui.pick_choice(2)
    assert ui.choice_open == "" and calls == [("play", 2)]


def test_without_enderal_only_nehrims_question_names_it(menus):
    """No game has the Play in menu; Nehrim is still asked, with a button to locate Enderal, and starts on Skyrim."""
    ui, _cfg, _calls = menus(OBLIVION, {}, enderal=False)
    assert [c["label"] for c in ui.choices] == ["Item models"]
    ui, _cfg, _calls = menus(NEHRIM, {}, enderal=False)
    asked = next(p for p in ui.ask_parts if p["key"] == "play")
    assert ui.asking and asked["current"] == 0 and list(asked["options"])[1]["action"] == "Locate Enderal"


def test_the_remasters_groups_save_as_ticked_and_the_last_one_stays(menus):
    """Remastered items keeps its menu open for the groups; the games are read again once it closes."""
    ui, cfg, calls = menus(OBLIVION, {})
    ui.open_choice("mode")
    ui.pick_choice(1)
    assert ui.choice_open == "mode" and remaster.wants_remaster(cfg, "Oblivion.esm") and calls == []
    for index in range(len(remaster.GROUPS)):
        ui.choice_group(index, False)
    assert remaster.chosen_groups(cfg, "Oblivion.esm") == {remaster.GROUPS[-1][0]}
    assert list(ui.choices)[1]["value"] == f"Remastered items, 1 of {len(remaster.GROUPS)} groups"
    ui.close_choice()
    assert calls == [("reload", "oblivion")]


def test_morrowinds_menus_show_the_saved_answers(menus):
    """Its three menus name the saved answers, and the patch's button shows under Morroblivion alone."""
    ui, cfg, _calls = menus(MORROWIND, {morrowind.MORROWIND_SOURCE_KEY: "morroblivion"})
    assert [(c["label"], c["value"]) for c in ui.choices] == [
        ("Play in", "Skyrim"), ("Conversion", "Morroblivion"), ("Thrown weapons", "Morrowind")]
    ui.open_choice("mode")
    assert ui.choice_patch
    ui.pick_choice(0)
    assert cfg[morrowind.MORROWIND_SOURCE_KEY] == morrowind.SOURCE_VANILLA and ui.choice_open == ""


@pytest.mark.parametrize("plugins, name, art", [
    (["FalloutNV.esm", "Fallout3.esm"], "Fallout New Vegas", "newvegas"), (["Fallout3.esm"], "Fallout 3", "fallout3"),
    (["nehrim.ESM"], "Nehrim", "nehrim"), (["Morrowind.esm", "Arktwend_English.esm"], "Arktwend", "arktwend"),
    (["Morrowind.esm", "MA_RoK_1.00.ESM"], "Myar Aranath", "myar"), (["Tribunal.esm", "Morrowind.esm"], "Morrowind", "morrowind"),
    (["Other.esm"], "My folder", "")])
def test_a_game_is_known_by_its_main_file(plugins, name, art):
    """Its folder's name never matters, a total conversion wins over the game it holds, and each drawing is there."""
    assert games.identify(plugins, "My folder") == (name, art)
    assert not art or (game_art.ART_DIR / f"{art}.svg").is_file()


def test_the_cards_go_by_last_use_then_by_what_is_out_of_date():
    """The last used leads even when up to date; an older build's single last game counts."""
    found = [{"id": name} for name in "abcd"]
    rows = {"a": [{"status": "ok"}], "b": [{"status": "new"}], "c": [{"status": "out"}], "d": [{"status": "out"}]}
    order = lambda cfg: "".join(g["id"] for g in games.by_use(found, rows, games.recent(cfg)))
    assert order({games.RECENT_KEY: ["b", "d"]}) == "bdca"
    assert order({games.LAST_GAME_KEY: "a"}) == "acdb"
    assert order({}) == "cdab"


def test_two_installs_of_a_game_are_told_apart_by_their_folders():
    """The Data folder itself says nothing."""
    assert games.install_label({"mod": None, "path": "D:/GOG Games/Morrowind/Data Files"}).split(chr(92)) == ["GOG Games", "Morrowind"]


def test_a_new_user_is_asked_once_with_one_button(menus, monkeypatch):
    """Hybrid is outlined though its export is missing; the button names it, and Vanilla's only selects."""
    monkeypatch.setattr(morrowind, "morroblivion_converted", lambda: False)
    monkeypatch.setattr(morrowind, "morroblivion_dir", lambda: "C:/Oblivion/Data")
    monkeypatch.setattr(morrowind, "forget_step", lambda *_a: 0)
    monkeypatch.setattr(morrowind.source_registry, "plugins", lambda _dir: [])
    ui, cfg, _calls = menus(MORROWIND, {})
    parts = list(ui.ask_parts)
    assert ui.asking and [p["label"] for p in parts] == ["", "Thrown weapons"]
    assert parts[0]["current"] == 2 and all(row["ok"] for row in parts[0]["options"])
    assert ui.ask_button == "Export Morrowind_ob.esm and select"
    ui.ask_pick("mode", 0)
    assert ui.ask_button == "Select"
    ui.ask_answer()
    assert cfg[morrowind.MORROWIND_SOURCE_KEY] == "vanilla" and not ui.asking


def test_without_morroblivion_its_modes_are_locked_and_can_be_located(menus, monkeypatch):
    """Vanilla is outlined, and both locked cards offer to find the file."""
    monkeypatch.setattr(morrowind, "morroblivion_converted", lambda: False)
    monkeypatch.setattr(morrowind, "morroblivion_dir", lambda: "")
    ui, _cfg, _calls = menus(MORROWIND, {})
    part = list(ui.ask_parts)[0]
    assert part["current"] == 0 and [row["ok"] for row in part["options"]] == [True, False, False]
    assert {row["action"] for row in list(part["options"])[1:]} == {"Locate Morrowind_ob.esm"}


@pytest.mark.parametrize("mode, steps", [(1, ["export", "patch"]), (2, ["export"])])
def test_the_button_exports_before_it_saves_the_mode(menus, monkeypatch, mode, steps):
    """The mode is saved once the run succeeds; Morroblivion's patch is built in the same run."""
    monkeypatch.setattr(morrowind, "morroblivion_converted", lambda: False)
    monkeypatch.setattr(morrowind, "patch_built", lambda: False)
    monkeypatch.setattr(morrowind, "morroblivion_dir", lambda: "C:/Oblivion/Data")
    monkeypatch.setattr(morrowind, "export_item", lambda *_a: "export")
    monkeypatch.setattr(morrowind, "patch_items", lambda *_a: ["patch"])
    monkeypatch.setattr(morrowind, "patch_data_dir", lambda: "C:/Morrowind/Data Files")
    monkeypatch.setattr(morrowind, "missing_patch_sources", lambda _dir: [])
    monkeypatch.setattr(morrowind, "save_throw", lambda *_a: 0)
    runs = []
    run = SimpleNamespace(busy=lambda: False, start_commands=lambda items, _title, done: runs.append((items, done)))
    ui, cfg, _calls = menus(MORROWIND, {}, run)
    ui.ask_pick("mode", mode)
    ui.ask_answer()
    assert runs[0][0] == steps and morrowind.MORROWIND_SOURCE_KEY not in cfg
    monkeypatch.setattr(morrowind, "patch_built", lambda: True)
    runs[0][1]["export"]()
    assert cfg[morrowind.MORROWIND_SOURCE_KEY] == morrowind.MODES[mode][0]


def test_nehrim_is_asked_both_questions_on_one_page(menus):
    """Where it is played and its item models are saved by one press; Oblivion's own answer stays."""
    ui, cfg, calls = menus(NEHRIM, {remaster.ITEMS_KEY: {"Oblivion.esm": "remaster"}})
    assert ui.ask_title == "Where will you play it?" and [p["key"] for p in ui.ask_parts] == ["play", "mode"]
    ui.ask_answer()
    assert calls == [("play", 1), ("reload", "nehrim")]
    assert cfg[remaster.ITEMS_KEY] == {"Oblivion.esm": "remaster", "Nehrim.esm": "original"}


def test_an_older_builds_one_item_answer_counts_for_both_games(menus):
    """Neither game is asked again."""
    for game in (OBLIVION, NEHRIM):
        ui, _cfg, _calls = menus(game, {remaster.ITEMS_KEY: "remaster", "playIn": {"nehrim": "both"}})
        assert not ui.asking and list(ui.choices)[1]["value"] == "Remastered items"


def test_redguards_download_runs_before_the_answer_is_saved(menus, monkeypatch):
    """The button says Download, and only the finished download saves the choice."""
    monkeypatch.setattr(redguard, "owed_bytes", lambda: 3_271_000_000)
    monkeypatch.setattr(redguard, "may_download", lambda: True)
    monkeypatch.setattr(redguard, "forget_step", lambda *_a: 0)
    monkeypatch.setattr(redguard, "oblivion_ready", lambda *_a: False)
    monkeypatch.setattr(redguard, "redguard_masters", lambda *_a: [])
    started = []
    run = SimpleNamespace(busy=lambda: False, start_shown_task=lambda _title, _fn, done, size: started.append(done))
    ui, cfg, _calls = menus(REDGUARD, {}, run)
    assert ui.ask_button == "Download and select" and "3.3 GB download" in [row["need"] for row in list(ui.ask_parts)[0]["options"]]
    ui.ask_answer()
    assert started and redguard.MODELS_KEY not in cfg
    started[0](None)
    assert cfg[redguard.MODELS_KEY] == redguard.MODELS_OVERHAUL


def test_a_small_patch_is_offered_in_megabytes(monkeypatch):
    """A patch of 76 KB is no "0.0 GB download"."""
    monkeypatch.setattr(redguard, "owed_bytes", lambda: 76_285)
    monkeypatch.setattr(redguard, "may_download", lambda: True)
    assert "0.1 MB download" in [row["need"] for row in redguard.mode_options({})]


def test_redguard_remastered_is_recommended():
    """Redguard's remodels are offered as Redguard Remastered and marked Recommended; Vanilla is not."""
    tags = {row["name"]: row["tag"] for row in redguard.mode_options({})}
    assert tags == {"Vanilla": "", "Redguard Remastered": "Recommended"}
