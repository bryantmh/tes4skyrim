"""Load a compiled extension module from native/dist/ by path.

The .pyd files live outside the Python packages (beside their sources and
build script, and committed there), so a plain import cannot find them. Each
one is REQUIRED: a missing or mismatched .pyd raises with build instructions,
never falls back to a Python path that could make output depend on whether a
build artifact happened to be present.
"""

import importlib.machinery
import importlib.util
import os
import sys
import sysconfig

#: The folder the committed .pyd files are in.
DIST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'native', 'dist')

_CACHED = {}


def _not_found(mod, path):
    """The ImportError for a missing .pyd, naming what IS present (often a build for another Python)."""
    have = []
    if os.path.isdir(DIST):
        have = sorted(f for f in os.listdir(DIST)
                      if f.startswith(mod) and f.endswith(('.pyd', '.so')))
    return ImportError(
        f'native extension {mod} not found.\n'
        f'  expected: {path}\n'
        f'  present : {", ".join(have) if have else "(none)"}\n'
        '  build it: python native/build.py')


def load_native(mod):
    """Import and return an extension module by name (cached per process).

    A module already in sys.modules (a worker inherited it) is reused.  It is
    registered there BEFORE exec: extension init can look itself up, and pool
    workers then reuse the entry instead of re-loading.
    """
    if mod in _CACHED:
        return _CACHED[mod]
    if mod in sys.modules:
        _CACHED[mod] = sys.modules[mod]
        return _CACHED[mod]
    path = os.path.join(DIST, mod + (sysconfig.get_config_var('EXT_SUFFIX') or '.pyd'))
    if not os.path.exists(path):
        raise _not_found(mod, path)
    loader = importlib.machinery.ExtensionFileLoader(mod, path)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(mod, loader, origin=path))
    sys.modules[mod] = m
    loader.exec_module(m)
    _CACHED[mod] = m
    return m
