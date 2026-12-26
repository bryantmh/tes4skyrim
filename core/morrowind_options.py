"""The Morrowind mode's key and values in conversion_config.json, apart from the exporter's weight.

See: docs/commentary/core_gui.md#light-imports
"""

#: conversion_config.json key choosing which converted plugins a Morrowind mod borrows from.
MORROWIND_SOURCE_KEY = 'morrowindSource'
SOURCE_VANILLA = 'vanilla'
SOURCE_MORROBLIVION = 'morroblivion'
SOURCE_HYBRID = 'hybrid'

#: The vanilla ESMs Morroblivion replaces wholesale.
VANILLA_MASTERS = ('morrowind.esm', 'tribunal.esm', 'bloodmoon.esm')
