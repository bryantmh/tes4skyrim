"""The Redguard switch, with no toolkit: its own models, or the visual overhaul's remodels.

Its names match `core.gui.morrowind`'s, so the Choose screen asks either question the same way.
See: docs/commentary/core_gui.md#redguard-models
"""
from tes4_export.export_redguard import REDGUARD_NAME
from tes4_export.redguard_overhaul import (MOD_NAME, MODELS_KEY, MODELS_OVERHAUL, MODELS_VANILLA, PACK_PIN, is_current,
                                           may_download, pack_path, pack_ready)
from core.release_assets import read_pin
from version import forget_step

#: The choices in the order offered: (key, name, what it converts).
MODES = (
    (MODELS_VANILLA, "Vanilla", "Redguard's own models and textures, exactly as the game has them."),
    (MODELS_OVERHAUL, "Visual overhaul",
     "Redguard's models remodeled in Skyrim-level detail. Any without a remodel yet stay Redguard's own. "
     "Adds one more mod to install."),
)
#: The words of the two places that ask.
ASK_TITLE = "Which models should Redguard use?"
ASK_BLURB = "Quests, places and collision are the same either way."
ASK_NOTE = "Changeable later; Redguard's meshes then convert again."
DIALOG_TITLE = "Redguard models"
DIALOG_BLURB = "Changing this converts Redguard's meshes again."
#: The step that puts the models in the output, owed again when the choice changes.
MODELS_STEP = "meshes"


def saved_mode(cfg: dict):
    """The models the user chose, or None when they have never been asked."""
    value = cfg.get(MODELS_KEY)
    return value if value in {m[0] for m in MODES} else None


def mode_asked(cfg: dict) -> bool:
    """True once the user chose."""
    return saved_mode(cfg) is not None


def mode_index(key) -> int:
    """`key`'s position in MODES (vanilla when unknown)."""
    return next((i for i, m in enumerate(MODES) if m[0] == key), 0)


def mode_name(key) -> str:
    """A choice's display name."""
    return MODES[mode_index(key)][1]


def mode_options() -> list:
    """Each choice as a ModeOpt row; the overhaul says what it downloads, and needs downloads or the file."""
    ready = pack_ready()
    size = f"{read_pin(PACK_PIN)['bytes'] / 1e6:.0f} MB"
    overhaul = ("Already downloaded" if ready else f"Downloads {size} when Redguard converts" if may_download() else
                f"Downloads are off; put {pack_path().name} in {pack_path().parent}")
    return [{"key": k, "name": n, "lines": lines, "need": overhaul if k == MODELS_OVERHAUL else "Needs nothing else",
             "ok": k != MODELS_OVERHAUL or ready or may_download(), "tag": "", "action": ""} for k, n, lines in MODES]


def owe_new_pack(session) -> int:
    """Owe Redguard's Meshes step when the overhaul in the output is older than this version's. How many plugins do."""
    if saved_mode(session.cfg) != MODELS_OVERHAUL or is_current(session.out_root() / MOD_NAME):
        return 0
    return forget_step(MODELS_STEP, [REDGUARD_NAME])


def save_mode(session, index: int) -> int:
    """Save the choice; a converted Redguard whose models change owes its Meshes step again. How many plugins do."""
    key, before = MODES[index][0], saved_mode(session.cfg)
    session.save(MODELS_KEY, key)
    return forget_step(MODELS_STEP, [REDGUARD_NAME]) if key != (before or MODELS_VANILLA) else 0
