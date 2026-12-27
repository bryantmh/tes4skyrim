"""Where a converted game is played: who is asked, and what the answer turns on, ticks and asks to build."""

from types import SimpleNamespace

from core.gui import play_in
from core.gui.destinations import ENDERAL, SKYRIM
from core.gui.install_view import InstallView, Row
from core.gui.loadorder_view import LoadOrderView
from core.gui.play_in import CHOICES, PLAY_KEY
from core.gui.session import INCLUDE_PREFIX

#: Two listed games and their plugins.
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
    play_in.save_choice(session, game, [c[0] for c in CHOICES].index(key), GAMES)


def _included(session) -> dict:
    """The saved switches of the shared mods."""
    return {k[len(INCLUDE_PREFIX):]: v for k, v in session.cfg.items() if k.startswith(INCLUDE_PREFIX)}


def _row(name: str, status: str, *games) -> Row:
    """One listed mod."""
    return Row(SimpleNamespace(name=name), {"count": 1, "size": 1}, status, games)


def _install(rows: list, game, places: dict, unbuilt=()):
    """The Install screen's rows and ticks for `game`, with `unbuilt` the shared mods not built; no window."""
    view = InstallView.__new__(InstallView)
    lacking = SimpleNamespace(unbuilt=lambda keys: [(k, k) for k in keys if k in unbuilt])
    view.ctx = SimpleNamespace(ui=SimpleNamespace(), screens={"loadorder": lacking})
    view.rows, view.others, view.places, view.checked, view.seen = [], {}, places, set(), {}
    view.game, view._show = game, lambda: None
    view._paint(rows)
    return view


# ---------------------------------------------------------------------------
# The question
# ---------------------------------------------------------------------------


def test_only_a_game_with_an_enderal_progression_mod_is_asked_and_only_once():
    """Nehrim is asked until it is answered; the others start in Skyrim."""
    session = _Session()
    assert play_in.must_ask(session.cfg, "nehrim", GAMES["nehrim"])
    assert not play_in.must_ask(session.cfg, "oblivion", GAMES["oblivion"])
    assert play_in.summary(session.cfg, "oblivion") == "Plays in Skyrim"
    _answer(session, "nehrim", "both")
    assert not play_in.must_ask(session.cfg, "nehrim", GAMES["nehrim"])
    assert play_in.summary(session.cfg, "nehrim") == "Plays in Skyrim and Enderal"


def test_enderal_is_shown_without_being_installed_and_can_be_located():
    """Its card stays, cannot be picked, and offers to locate it; the question then starts on Skyrim."""
    rows = {r["key"]: r for r in play_in.options(GAMES["nehrim"], False)}
    assert rows["skyrim"]["ok"] and not rows["enderal"]["ok"] and not rows["both"]["ok"]
    assert rows["enderal"]["action"] and rows["enderal"]["tag"] == "Recommended"
    assert CHOICES[play_in.choice_index({}, "nehrim", GAMES["nehrim"], False)][0] == "skyrim"
    assert CHOICES[play_in.choice_index({}, "nehrim", GAMES["nehrim"], True)][0] == "enderal"


def test_a_damaged_answer_reads_as_never_given():
    """An unknown value asks again and plays in Skyrim meanwhile."""
    cfg = {PLAY_KEY: {"nehrim": "narnia"}}
    assert play_in.must_ask(cfg, "nehrim", GAMES["nehrim"]) and play_in.places(cfg, "nehrim") == (SKYRIM,)


# ---------------------------------------------------------------------------
# What the answer turns on
# ---------------------------------------------------------------------------


def test_the_answer_turns_on_the_mods_that_game_needs():
    """Nehrim gets its progression mod, any other game only Enderal's start mod."""
    nehrim, oblivion = _Session(), _Session()
    _answer(nehrim, "nehrim", "enderal")
    _answer(oblivion, "oblivion", "enderal")
    assert _included(nehrim) == {"start": True, "enderal": True, "enderal-nehrim": True}
    assert _included(oblivion) == {"start": True, "enderal": True, "enderal-nehrim": None}


def test_enderals_mods_go_off_with_the_last_game_played_there():
    """They stay on while another game needs them."""
    session = _Session()
    _answer(session, "nehrim", "enderal")
    _answer(session, "oblivion", "both")
    _answer(session, "nehrim", "skyrim")
    assert _included(session) == {"start": True, "enderal": True, "enderal-nehrim": None}
    _answer(session, "oblivion", "skyrim")
    assert _included(session)["enderal"] is None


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
    """Nehrim in Enderal needs its start mod and progression mod; nothing is asked for with no game ticked."""
    places = {"nehrim.esm": {ENDERAL}}
    view = _install([_row("Nehrim.esm", "new", "Nehrim.esm")], ENDERAL, places, unbuilt=("enderal", "enderal-nehrim"))
    view.paint_missing()
    assert "enderal, enderal-nehrim" in view.ctx.ui.install_missing
    view.checked.clear()
    view.paint_missing()
    assert view.ctx.ui.install_missing == ""


def test_a_mod_the_user_turned_off_is_not_asked_for():
    """Only an explicit switch-off silences it; Enderal's mods, off by default, are still named."""
    view = LoadOrderView.__new__(LoadOrderView)
    view.hidden, view.status = frozenset(), {"runtime": False, "enderal": False, "start": True}
    view.ctx = SimpleNamespace(session=_Session(**{INCLUDE_PREFIX + "runtime": False}))
    assert [key for key, _title in view.unbuilt(["runtime", "start", "enderal"])] == ["enderal"]


def test_install_opens_on_a_game_the_converted_one_is_played_in():
    """Already there, or Enderal not installed: nothing moves."""
    view, chosen = InstallView.__new__(InstallView), []
    view._set_game, view.game, view.offered = chosen.append, SKYRIM, (SKYRIM, ENDERAL)
    view.aim((ENDERAL,))
    view.aim((SKYRIM, ENDERAL))
    view.offered = (SKYRIM,)
    view.aim((ENDERAL,))
    assert chosen == [1]
