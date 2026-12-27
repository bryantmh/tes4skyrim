"""Where each converted game is played, with no toolkit: Skyrim, Enderal or both, and the shared mods that needs.

One answer per game, asked on Choose. A game nobody answered for plays in Skyrim.
See: docs/commentary/core_gui.md#play-in
"""

from core.gui.destinations import DESTINATIONS, ENDERAL, SKYRIM
from core.gui.session import INCLUDE_PREFIX

#: conversion_config.json key: {game id: a destination's key, or `BOTH`}.
PLAY_KEY = "playIn"
#: The answer naming every destination.
BOTH = "both"
#: The answers in the order offered: (key, name, what it means, the destinations).
CHOICES = (
    (SKYRIM.key, "Skyrim", "Converted games share Skyrim's leveling, perks and menus, and one save can travel between them.",
     (SKYRIM,)),
    (ENDERAL.key, "Enderal", "Played inside Enderal Special Edition, with Enderal's leveling, talents and menus.", (ENDERAL,)),
    (BOTH, "Both", "Converted once and installed into each game, which keeps its own mods and saves.", DESTINATIONS),
)
#: Destination key -> the shared mod that starts converted games there.
START_MODS = {SKYRIM.key: "start", ENDERAL.key: "enderal"}
#: Plugin, lowercased -> the shared mod that plays it by Enderal's own progression.
ENDERAL_PROGRESSION = {"nehrim.esm": "enderal-nehrim"}


def progression_mods(plugins) -> list:
    """The shared mods that play these plugins by Enderal's progression."""
    return [ENDERAL_PROGRESSION[name] for name in sorted({p.lower() for p in plugins}) if name in ENDERAL_PROGRESSION]


def saved_choice(cfg: dict, game_id: str):
    """The answer given for a game, or None when it was never given."""
    value = (cfg.get(PLAY_KEY) or {}).get(game_id)
    return value if value in {c[0] for c in CHOICES} else None


def must_ask(cfg: dict, game_id: str, plugins) -> bool:
    """Whether Choose asks before showing the plugins: a game with a mod for Enderal's progression, not answered yet."""
    return saved_choice(cfg, game_id) is None and bool(progression_mods(plugins))


def choice_index(cfg: dict, game_id: str, plugins, enderal: bool) -> int:
    """The card to start on: the saved answer, else Enderal where it is recommended and installed, else Skyrim."""
    fallback = ENDERAL.key if enderal and progression_mods(plugins) else SKYRIM.key
    key = saved_choice(cfg, game_id) or fallback
    return next(i for i, choice in enumerate(CHOICES) if choice[0] == key)


def places(cfg: dict, game_id: str) -> tuple:
    """The destinations a game is played in."""
    key = saved_choice(cfg, game_id) or SKYRIM.key
    return next(c[3] for c in CHOICES if c[0] == key)


def summary(cfg: dict, game_id: str) -> str:
    """The answer in a few words, for the game's header."""
    return "Plays in " + " and ".join(d.label for d in places(cfg, game_id))


def options(plugins, enderal: bool) -> list:
    """Each answer as a ModeOpt row; those with Enderal need it installed, and one of them offers to locate it."""
    recommended = ENDERAL.key if progression_mods(plugins) else ""
    rows = []
    for key, name, lines, where in CHOICES:
        lacking = ENDERAL in where and not enderal
        need = "Enderal Special Edition was not found on this PC" if lacking else \
            "Enderal Special Edition found" if ENDERAL in where else "Needs nothing else"
        rows.append({"key": key, "name": name, "lines": lines, "need": need, "ok": not lacking,
                     "tag": "Recommended" if key == recommended else "",
                     "action": "Locate Enderal" if lacking and key == ENDERAL.key else ""})
    return rows


def needed_mods(destination, plugins) -> list:
    """The shared mods that converted `plugins` cannot be played without in `destination`."""
    progression = progression_mods(plugins) if destination is ENDERAL else []
    return ["runtime", START_MODS[destination.key], *progression]


def save_choice(session, game_id: str, index: int, plugins_of: dict) -> None:
    """Save one game's answer and turn on the start mods and progression mods the answers call for.

    `plugins_of` is {game id: its plugin names} of every listed game. Enderal's mods no game calls for go back to
    their default, off; Skyrim's start mod is only ever turned on.
    """
    session.save(PLAY_KEY, {**(session.cfg.get(PLAY_KEY) or {}), game_id: CHOICES[index][0]})
    there = {d: [p for g, plugins in plugins_of.items() if d in places(session.cfg, g) for p in plugins] for d in DESTINATIONS}
    wanted = {START_MODS[d.key] for d in DESTINATIONS if there[d]} | set(progression_mods(there[ENDERAL]))
    for key in sorted({*START_MODS.values(), *ENDERAL_PROGRESSION.values()}):
        if key in wanted:
            session.save(INCLUDE_PREFIX + key, True)
        elif key != START_MODS[SKYRIM.key]:
            session.save(INCLUDE_PREFIX + key, None)
