"""Single source of truth for the two-sided collision toggle.

On, mesh collision is built two-sided: every triangle is written both ways with
welding NONE, which is how FNV and Oblivion collide mesh triangles. FO3/FNV
sources and Morroblivion's own meshes are always two-sided regardless; the
converter forces those itself. On by default for Morrowind_ob, off elsewhere,
so Oblivion and Morrowind output is unchanged unless a user turns it on.

Resolution order (see :func:`two_sided_enabled`): the
``TESCONV_TWO_SIDED_COLLISION`` env var wins when set to a boolean, else
:func:`default_for_plugin`. That function is the only place the plugin list
lives; the CLI and the GUI both read their default from it.

See: docs/commentary/asset_convert_collision.md#two-sided-collision
"""
import os

__all__ = [
    "TWO_SIDED_ENV_VAR",
    "TWO_SIDED_DEFAULT_PLUGINS",
    "default_for_plugin",
    "two_sided_enabled",
    "env_for",
]

TWO_SIDED_ENV_VAR = "TESCONV_TWO_SIDED_COLLISION"

#: Plugins built two-sided by default, by stem, case-insensitively.
TWO_SIDED_DEFAULT_PLUGINS = frozenset({
    "morrowind_ob",
})

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def default_for_plugin(plugin: str) -> bool:
    """Whether two-sided collision defaults to on for `plugin`.

    `plugin` may be a bare name, a filename with extension, or a full path.
    """
    if not plugin:
        return False
    stem = os.path.splitext(os.path.basename(str(plugin)))[0]
    return stem.lower() in TWO_SIDED_DEFAULT_PLUGINS


def two_sided_enabled(plugin: str = None) -> bool:
    """Whether to build collision two-sided.

    The env var wins if set to a recognised boolean; otherwise
    :func:`default_for_plugin`. An unrecognised value is ignored.
    """
    raw = os.environ.get(TWO_SIDED_ENV_VAR, "").strip().lower()
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    return default_for_plugin(plugin)


def env_for(enabled: bool) -> dict:
    """Environment fragment that pins the toggle for child processes."""
    return {TWO_SIDED_ENV_VAR: "1" if enabled else "0"}
