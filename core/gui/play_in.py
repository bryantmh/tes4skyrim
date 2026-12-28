"""Where each converted game is played, with no toolkit: Skyrim, Enderal or both, and the shared mods that needs.

One answer per game, asked on Choose. A game nobody answered for plays in Skyrim.
See: docs/commentary/core_gui.md#play-in
"""

from core.gui import enderal_nehrim
from core.gui.destinations import DESTINATIONS, ENDERAL, SKYRIM
from core.gui.session import INCLUDE_PREFIX

#: conversion_config.json key: {game id: a destination's key, or `BOTH`}.
PLAY_KEY = "playIn"
#: The answer naming every destination.
BOTH = "both"
#: The answers in the order offered: (key, name, what it means, the destinations).
CHOICES = (
    (SKYRIM.key, "Skyrim", "With the TESRACT unified leveling system", (SKYRIM,)),
    (ENDERAL.key, "Enderal", "With Enderal's leveling system. ", (ENDERAL,)),
    (BOTH, "Both", "Installed in each game", DESTINATIONS),
)
#: Said after Enderal's line: for the game that suits it, by a game's plugin, and for every other.
SUITS, UNSUITED, OTHERS = ("Most like original Nehrim", {"redguard.esm": "Not recommended, will have issues"},
                           "Only recommended for Nehrim")
#: The first-time question.
ASK_TITLE = "Where will you play it?"
#: Said at the bottom of the menu.
MENU_NOTE = "You can change this at any time."
#: The shared mods no converted game can be played without.
NEEDED = ("runtime", "start")


def suits_enderal(plugins) -> bool:
    """Whether one of these plugins plays by Enderal's own progression there."""
    return enderal_nehrim.PLUGIN.lower() in {p.lower() for p in plugins}


def saved_choice(cfg: dict, game_id: str):
    """The answer given for a game, or None when it was never given."""
    value = (cfg.get(PLAY_KEY) or {}).get(game_id)
    return value if value in {c[0] for c in CHOICES} else None


def must_ask(cfg: dict, game_id: str, plugins) -> bool:
    """Whether Choose asks before showing the plugins: a game that suits Enderal, not answered yet."""
    return saved_choice(cfg, game_id) is None and suits_enderal(plugins)


def _index(key: str) -> int:
    """The position of answer `key` in CHOICES."""
    return next(i for i, choice in enumerate(CHOICES) if choice[0] == key)


def choice_index(cfg: dict, game_id: str, plugins, enderal: bool) -> int:
    """The card to start on: the saved answer, else Enderal where it is recommended and installed, else Skyrim."""
    fallback = ENDERAL.key if enderal and suits_enderal(plugins) else SKYRIM.key
    return _index(saved_choice(cfg, game_id) or fallback)


def saved_index(cfg: dict, game_id: str) -> int:
    """The answer a game is played by now: the saved one, else Skyrim."""
    return _index(saved_choice(cfg, game_id) or SKYRIM.key)


def places(cfg: dict, game_id: str, enderal: bool) -> tuple:
    """The destinations a game is played in; Skyrim alone while Enderal is not found, whatever was answered."""
    return CHOICES[saved_index(cfg, game_id)][3] if enderal else (SKYRIM,)


def enderal_advice(plugins) -> str:
    """How well a game with these plugins plays in Enderal."""
    if suits_enderal(plugins):
        return SUITS
    return next((UNSUITED[p.lower()] for p in plugins if p.lower() in UNSUITED), OTHERS)


def options(plugins, enderal: bool) -> list:
    """Each answer as a ModeOpt row; those with Enderal need it installed, and one of them offers to locate it."""
    recommended = ENDERAL.key if suits_enderal(plugins) else ""
    rows = []
    for key, name, lines, where in CHOICES:
        lacking = ENDERAL in where and not enderal
        need = "Enderal Special Edition was not found on this PC" if lacking else ""
        advice = enderal_advice(plugins) if key == ENDERAL.key else ""
        rows.append({"key": key, "name": name, "lines": lines + advice, "need": need, "ok": not lacking,
                     "tag": "Recommended" if key == recommended else "",
                     "action": "Locate Enderal" if lacking and key == ENDERAL.key else ""})
    return rows


def save_choice(session, game_id: str, index: int) -> None:
    """Save one game's answer and turn on the start mod, which is built for each game the answers name."""
    session.save(PLAY_KEY, {**(session.cfg.get(PLAY_KEY) or {}), game_id: CHOICES[index][0]})
    session.save(INCLUDE_PREFIX + "start", True)
