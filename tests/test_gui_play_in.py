"""Where a converted game is played: who is asked, and what the answer turns on, ticks and asks to build."""

from types import SimpleNamespace

from core.gui import play_in, runner
from core.gui.destinations import ENDERAL, SKYRIM
from core.gui.install_view import InstallView, Row
from core.gui.loadorder_view import ITEMS, LoadOrderView, row_actions
from core.gui.play_in import CHOICES, PLAY_KEY
from core.gui.session import INCLUDE_PREFIX

#: Two games and their plugins.
GAMES = {"nehrim": ["Nehrim.esm", "Translation.esp"], "oblivion": ["Oblivion.esm"]}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _Session:
    """Settings kept in memory."""

    def __init__(self, **cfg):
        """Start from `cfg`."""
        self.cfg = cfg

    def save(self, key, value):
        """Remember one setting."""
        self.cfg[key] = value


def _answer(session, game: str, key: str) -> None:
    """Give the answer saved as `key` for one game."""
    play_in.save_choice(session, game, [c[0] for c in CHOICES].index(key))


def _included(session) -> dict:
    """The saved switches of the shared mods."""
    return {k[len(INCLUDE_PREFIX):]: v for k, v in session.cfg.items() if k.startswith(INCLUDE_PREFIX)}


def _row(name: str, status: str, *games) -> Row:
    """One listed mod."""
    return Row(SimpleNamespace(name=name), {"count": 1, "size": 1}, status, games)


def _install(rows: list, game, places: dict, unbuilt=()):
    """The Install screen's rows and ticks for `game`, with `unbuilt` the shared mods not built; no window."""
    view = InstallView.__new__(InstallView)
    lacking = SimpleNamespace(unbuilt=lambda keys, game: [(k, f"{k} for {game.label}") for k in keys if k in unbuilt])
    view.ctx = SimpleNamespace(ui=SimpleNamespace(), screens={"loadorder": lacking})
    view.rows, view.others, view.places, view.checked, view.seen = [], {}, places, set(), {}
    view.game, view._show = game, lambda: None
    view._paint(rows)
    return view


# ---------------------------------------------------------------------------
# The question
# ---------------------------------------------------------------------------


def test_only_a_game_with_enderals_progression_is_asked_and_only_once():
    """Nehrim is asked until it is answered; the others start in Skyrim."""
    session = _Session()
    assert play_in.must_ask(session.cfg, "nehrim", GAMES["nehrim"])
    assert not play_in.must_ask(session.cfg, "oblivion", GAMES["oblivion"])
    assert CHOICES[play_in.saved_index(session.cfg, "oblivion")][0] == "skyrim"
    _answer(session, "nehrim", "both")
    assert not play_in.must_ask(session.cfg, "nehrim", GAMES["nehrim"])
    assert CHOICES[play_in.saved_index(session.cfg, "nehrim")][0] == "both"


def test_enderal_is_shown_without_being_installed_and_can_be_located():
    """Its card stays, cannot be picked, and offers to locate it; the question then starts on Skyrim."""
    rows = {r["key"]: r for r in play_in.options(GAMES["nehrim"], False)}
    assert rows["skyrim"]["ok"] and not rows["enderal"]["ok"] and not rows["both"]["ok"]
    assert rows["enderal"]["action"] and rows["enderal"]["tag"] == "Recommended"
    assert CHOICES[play_in.choice_index({}, "nehrim", GAMES["nehrim"], False)][0] == "skyrim"
    assert CHOICES[play_in.choice_index({}, "nehrim", GAMES["nehrim"], True)][0] == "enderal"


def test_enderals_line_says_how_well_each_game_plays_there():
    """Nehrim is what it is for, Redguard has issues there, and every other game is told it is for Nehrim."""
    line = lambda *plugins: next(r["lines"] for r in play_in.options(plugins, True) if r["key"] == "enderal")
    assert line(*GAMES["nehrim"]).endswith(". Most like original Nehrim")
    assert line("Redguard.esm").endswith(". Not recommended, will have issues")
    assert line("Oblivion.esm") == line("FalloutNV.esm") == "With Enderal's leveling system. Only recommended for Nehrim"


def test_without_enderal_every_game_is_played_in_skyrim():
    """An answer naming Enderal is kept, and counts again once Enderal is found."""
    cfg = {PLAY_KEY: {"nehrim": "enderal"}}
    assert play_in.places(cfg, "nehrim", False) == (SKYRIM,) and play_in.places(cfg, "nehrim", True) == (ENDERAL,)


def test_a_damaged_answer_reads_as_never_given():
    """An unknown value asks again and plays in Skyrim meanwhile."""
    cfg = {PLAY_KEY: {"nehrim": "narnia"}}
    assert play_in.must_ask(cfg, "nehrim", GAMES["nehrim"]) and play_in.places(cfg, "nehrim", True) == (SKYRIM,)


# ---------------------------------------------------------------------------
# What the answer turns on
# ---------------------------------------------------------------------------


def _shared(session, enderal: str = "C:/E/Data", **status) -> LoadOrderView:
    """The Shared mods screen of a PC with both of GAMES, every action's `status` as given; no window."""
    view = LoadOrderView.__new__(LoadOrderView)
    places = {n.lower(): set(play_in.places(session.cfg, g, True)) for g, names in GAMES.items() for n in names}
    session.cfg["enderalDataPath"] = enderal
    session.included = lambda key: session.cfg.get(INCLUDE_PREFIX + key, key in ("start", "body"))
    view.ctx = SimpleNamespace(session=session, screens={"choose": SimpleNamespace(places=lambda: places)})
    view.status, view.world_rows, view.world_ticks = status, [], {}
    return view


def test_the_answers_choose_whose_start_mod_and_body_patch_are_built(monkeypatch):
    """One switch each, building a version for every game played in; without Enderal, Skyrim's alone."""
    monkeypatch.setattr("core.gui.loadorder_view.enderal_data", lambda cfg: cfg["enderalDataPath"])
    session, start = _Session(), next(row for row in ITEMS if row[0] == "start")
    _answer(session, "nehrim", "enderal")
    assert _included(session) == {"start": True}
    assert row_actions(start, _shared(session)._find_games()) == ["package_start_mod", "package_enderal_start"]
    assert _shared(session, enderal="")._find_games() == (SKYRIM,)
    _answer(session, "oblivion", "enderal")
    assert row_actions(start, _shared(session)._find_games()) == ["package_enderal_start"]


def test_a_build_makes_only_the_version_that_is_out_of_date(monkeypatch):
    """Skyrim's start mod is current and Enderal's is not: only Enderal's is built, and the row is not done."""
    monkeypatch.setattr(runner, "global_cmd", lambda _session, action: [action])
    view, ran = _shared(_Session(), package_start_mod=True), []
    view.games, view.run = (SKYRIM, ENDERAL), SimpleNamespace(busy=lambda: False)
    view._choose_worlds, view._run = lambda: None, ran.extend
    assert "start" in view.ready_keys()
    view.build(["start"])
    assert [action for action, _cmd in ran] == ["package_enderal_start"]


# ---------------------------------------------------------------------------
# Install & play
# ---------------------------------------------------------------------------


def test_only_the_games_played_there_start_ticked():
    """Oblivion stays unticked in Enderal; shared mods and an installed game that changed are ticked."""
    places = {"nehrim.esm": {ENDERAL}, "oblivion.esm": {SKYRIM}, "knights.esp": {SKYRIM}}
    rows = [_row("TESRuntime", "new"), _row("Nehrim.esm", "new", "Nehrim.esm"), _row("Oblivion.esm", "new", "Oblivion.esm"),
            _row("Knights.esp", "update", "Knights.esp")]
    view = _install(rows, ENDERAL, places)
    assert view.checked == {"TESRuntime", "Nehrim.esm", "Knights.esp"}
    assert view._game_label(ENDERAL).endswith("3 to do")
    view.others = {SKYRIM: [_row("Nehrim.esm", "new", "Nehrim.esm")]}
    assert view._game_label(SKYRIM) == "Skyrim"


def test_a_new_answer_changes_only_the_ticks_it_affects():
    """A tick the user took off another mod stays off."""
    rows = [_row("Nehrim.esm", "new", "Nehrim.esm"), _row("Oblivion.esm", "new", "Oblivion.esm")]
    view = _install(rows, SKYRIM, {"nehrim.esm": {SKYRIM}, "oblivion.esm": {SKYRIM}})
    view.checked.discard("Oblivion.esm")
    view.places_changed({"nehrim.esm": {ENDERAL}, "oblivion.esm": {SKYRIM}})
    assert view.checked == set()


def test_install_names_what_the_ticked_games_still_need():
    """A game in Enderal needs Enderal's start mod; nothing is asked for with no game ticked."""
    places = {"nehrim.esm": {ENDERAL}}
    view = _install([_row("Nehrim.esm", "new", "Nehrim.esm")], ENDERAL, places, unbuilt=("start",))
    view.paint_missing()
    assert "start for Enderal." in view.ctx.ui.install_missing
    view.checked.clear()
    view.paint_missing()
    assert view.ctx.ui.install_missing == ""


def test_a_mod_the_user_turned_off_is_not_asked_for():
    """Only an explicit switch-off silences it, and each game is asked for its own version."""
    view = _shared(_Session(**{INCLUDE_PREFIX + "runtime": False}), package_runtime_dll=False, package_start_mod=True)
    assert view.unbuilt(play_in.NEEDED, SKYRIM) == [] and [key for key, _t in view.unbuilt(play_in.NEEDED, ENDERAL)] == ["start"]


def test_install_opens_on_a_game_the_converted_one_is_played_in():
    """Already there, or Enderal not installed: nothing moves."""
    view, chosen = InstallView.__new__(InstallView), []
    view._set_game, view.game, view.offered = chosen.append, SKYRIM, (SKYRIM, ENDERAL)
    view.aim((ENDERAL,))
    view.aim((SKYRIM, ENDERAL))
    view.offered = (SKYRIM,)
    view.aim((ENDERAL,))
    assert chosen == [1]
