"""The games converted mods install into: Skyrim Special Edition and Enderal Special Edition.

One output serves both. Each game has its own folder in each mod manager, so a mod can go into either or both.
See: docs/commentary/enderal.md#install
"""

from dataclasses import dataclass
from pathlib import Path

from core.mo2 import GAMES as SKYRIM_INSTANCES
from output_layout import BODY_SLOTS_PATCH
from source_paths import find_game_path

#: conversion_config.json key: the game Install & play installs into.
GAME_CONFIG_KEY = "installGame"
#: Enderal's own master, which tells its Data folder from Skyrim's.
FORGOTTEN_STORIES = "Enderal - Forgotten Stories.esm"


@dataclass(frozen=True)
class Destination:
    """One game: its name, its id in Vortex, its names in MO2, the settings its manager folders are saved under, the
    name of its folder under My Games and LocalAppData, its ini, the plugins always loaded, and its body patch's folder."""

    key: str
    label: str
    vortex: str
    instances: tuple
    staging_key: str
    mo2_key: str
    profile: str
    ini: str
    masters: tuple
    body_patch: str


SKYRIM = Destination("skyrim", "Skyrim", "skyrimse", SKYRIM_INSTANCES, "vortex.staging", "mo2Path",
                     "Skyrim Special Edition", "Skyrim.ini", ("Skyrim.esm",), BODY_SLOTS_PATCH)
ENDERAL = Destination("enderal", "Enderal", "enderalspecialedition", ("enderal special edition",), "vortex.stagingEnderal",
                      "mo2PathEnderal", "Enderal Special Edition", "Enderal.ini", ("Skyrim.esm", FORGOTTEN_STORIES),
                      f"{BODY_SLOTS_PATCH} (Enderal)")
#: Every destination, in the order the switch shows them.
DESTINATIONS = (SKYRIM, ENDERAL)
#: Mods made for one game only; every other installs into both.
ONLY_IN = {"TESGameSelect": SKYRIM.key, SKYRIM.body_patch: SKYRIM.key, "Quest Journal Stage Text": SKYRIM.key,
           "EnderalGameSelect": ENDERAL.key, ENDERAL.body_patch: ENDERAL.key}


def by_key(key: str) -> Destination:
    """The destination saved as `key`, else Skyrim."""
    return next((d for d in DESTINATIONS if d.key == key), SKYRIM)


def installs_into(mod_name: str, destination: Destination) -> bool:
    """Whether the mod is for `destination`."""
    return ONLY_IN.get(mod_name, destination.key) == destination.key


def enderal_data(config: dict) -> str:
    """Enderal Special Edition's Data folder, or "" when it is not installed."""
    data = find_game_path("enderal", config)
    return data if data and (Path(data) / FORGOTTEN_STORIES).is_file() else ""
