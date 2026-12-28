"""Redguard's plugin name and the keys of its choices in conversion_config.json, apart from the exporter's weight.

See: docs/commentary/core_gui.md#light-imports
"""

REDGUARD_NAME = 'Redguard.esm'
#: conversion_config.json key: the Redguard install folder, or its install disc (.cue, .bin or DATA1.CAB).
SOURCE_KEY = 'redguardSource'
#: conversion_config.json key for the choice; absent until the user makes it, and then no output is touched.
MODELS_KEY = 'redguardModels'
MODELS_VANILLA, MODELS_OVERHAUL = 'vanilla', 'overhaul'
