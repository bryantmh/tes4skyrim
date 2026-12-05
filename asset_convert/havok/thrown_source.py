"""Whose animations Morrowind's thrown weapons play: New Vegas's throwing knife, or Morrowind's own throw.

The choice is `morrowindThrowAnims` in conversion_config.json, asked in the GUI with the Morrowind
mode. New Vegas's clips come from a registered install's archive holding its knife throw; unset,
they are used whenever one is found. Kept apart from the animation code so the GUI reads it cheaply.
See: docs/commentary/tes_runtime_guns.md#new-vegas-throw
"""

import os
from pathlib import Path

from asset_convert.havok.gun_vocabulary_falloutnv import MORROWIND_THROWN_TYPE
from asset_convert.sources import source_registry
from asset_convert.sources.bsa_extract import bsa_has
from tes5_import.base.text_reader import parse_export_file

#: conversion_config.json key naming whose animations the thrown weapons play, and its values.
THROW_ANIMS_KEY = 'morrowindThrowAnims'
THROW_NEW_VEGAS, THROW_MORROWIND = 'newvegas', 'morrowind'
#: New Vegas's throwing knife's throw (AttackAnim 162) and finger grip (DNAM Grip Animation 230, HandGrip1).
NEW_VEGAS_THROW, NEW_VEGAS_GRIP = 'attackthrow8', 'handgrip1'
#: The stored folder of the character animations, and the clip that marks an archive holding the throw.
CHARS = 'meshes\\characters\\'
THROW_MARK = f'{CHARS}_male\\1gt{NEW_VEGAS_THROW}.kf'


def has_thrown_weapons(export_dir: str) -> bool:
    """Whether the plugin's own WEAPs include a Morrowind thrown weapon."""
    weap = os.path.join(export_dir, 'WEAP.txt')
    return os.path.isfile(weap) and any(int(rec.get('MorrowindWeaponType', -1)) == MORROWIND_THROWN_TYPE
                                        for rec in parse_export_file(weap))


def new_vegas_archive(export_root: str):
    """The first registered install's archive holding New Vegas's knife throw, or None."""
    for row in source_registry.directories(export_root):
        if Path(row['path']).is_dir():
            bsa = next((b for b in sorted(Path(row['path']).glob('*.bsa')) if bsa_has(b, THROW_MARK)), None)
            if bsa:
                return str(bsa)
    return None


def throw_source(config: dict, export_root: str):
    """The New Vegas archive the thrown weapons' clips come from; None for Morrowind's own."""
    if config.get(THROW_ANIMS_KEY, THROW_NEW_VEGAS) != THROW_NEW_VEGAS:
        return None
    return new_vegas_archive(export_root)
