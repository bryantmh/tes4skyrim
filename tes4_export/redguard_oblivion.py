"""Redguard's monsters as Oblivion's own creatures and its shops' Oblivion armor, with Oblivion.esm as a master of the converted plugin.

A kind of `redguard_actors.json` naming an `oblivion` creature or leveled list stands on that record, as the other kinds
stand on Skyrim's; a shop's `oblivion` armor is that record. On unless turned off, once Oblivion is converted; nothing of Oblivion's is copied or changed.
See: docs/commentary/tes4_export_redguard.md#oblivion-creatures
"""

from output_layout import configured_output, paths, record_dir

#: conversion_config.json key: False keeps Skyrim's stand-ins even with Oblivion converted.
CREATURES_KEY = 'redguardOblivionCreatures'
OBLIVION = 'Oblivion.esm'
#: The export files an `oblivion` name is looked up in.
RECORD_FILES = ('LVLC.txt', 'CREA.txt', 'ARMO.txt', 'INGR.txt', 'LVLI.txt')


def oblivion_ready(config: dict, export_dir) -> bool:
    """Whether Oblivion is converted: its records exported and its plugin in the output."""
    return ((record_dir(export_dir, OBLIVION) / RECORD_FILES[0]).is_file()
            and paths(OBLIVION, export_dir, configured_output(config.get('outputDir'))).esm.is_file())


def redguard_masters(config: dict, export_dir) -> list:
    """The masters an export under `config` gives Redguard: Oblivion for its creatures, or none."""
    return [OBLIVION] if config.get(CREATURES_KEY, True) and oblivion_ready(config, export_dir) else []


def open_oblivion(config: dict, export_dir) -> tuple:
    """(the run's masters, {EditorID: FormID} of Oblivion's creatures, leveled lists, armor and ingredients), both empty when not used."""
    masters = redguard_masters(config, export_dir)
    if not masters:
        print("  Creatures: Skyrim's (Oblivion is not converted, or its creatures are turned off)")
        return [], {}
    print("  Creatures: Oblivion's, with Oblivion.esm as a master")
    forms, fid = {}, ''
    for name in RECORD_FILES:
        for line in (record_dir(export_dir, OBLIVION) / name).read_text(encoding='utf-8').splitlines():
            key, _, value = line.partition('=')
            if key == 'FormID':
                fid = value
            elif key == 'EditorID':
                forms[value] = fid
    return masters, forms
