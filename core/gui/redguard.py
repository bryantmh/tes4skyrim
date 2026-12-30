"""The Redguard switch, with no toolkit: its own models, or the visual overhaul's remodels.

Its names match `core.gui.morrowind`'s, so the Choose screen asks either question the same way.
See: docs/commentary/core_gui.md#redguard-models
"""
import contextlib

from core.redguard_options import MODELS_KEY, MODELS_OVERHAUL, MODELS_VANILLA, REDGUARD_NAME
from tes4_export.redguard_pack import MOD_NAME, PACK_PINS, fetch_packs, is_current, may_download, owed_bytes, pack_path
from tes4_export.redguard_oblivion import CREATURES_KEY, OBLIVION, oblivion_ready, redguard_masters
from core.gui.config import EXPORT_DIR
from core.gui.tasks import LineSink
from core.plugin_masters import masters_from_export_header
from output_layout import record_dir
from version import forget_step

#: The choices in the order offered: (key, name, what it converts).
MODES = (
    (MODELS_VANILLA, "Vanilla", "Redguard's authored models."),
    (MODELS_OVERHAUL, "Redguard Remastered", "Complete high-fidelity mesh and texture replacement"),
)
#: The first-time question, the second one's name, then the menu's name and the notes at the bottom of the two menus.
ASK_TITLE = "Which models should Redguard use?"
CREATURES_TITLE = "Creatures"
MENU = "Models"
MENU_NOTE = "A change converts Redguard's meshes again."
CREATURE_NOTE = "A change exports and imports Redguard again."
#: The step that puts the models in the output, owed again when the choice changes.
MODELS_STEP = "meshes"
#: The steps that make Redguard's creatures, owed again when whose they are changes.
CREATURE_STEPS = ("export", "import_", "sounds", "scripts")
#: The creature choices in the order offered: (whether Oblivion's, name, what they are).
CREATURES = (
    (True, "Oblivion's", "Goblins, zombies and ogres as Redguard authored"),
    (False, "Skyrim's", "Skyrim's falmer, draugr, and giants stand in."),
)


def saved_mode(cfg: dict):
    """The models the user chose, or None when they have never been asked."""
    value = cfg.get(MODELS_KEY)
    return value if value in {m[0] for m in MODES} else None


def mode_asked(cfg: dict) -> bool:
    """True once the user chose the models, and the creatures when Oblivion is converted to take them from."""
    return saved_mode(cfg) is not None and (CREATURES_KEY in cfg or not oblivion_ready(cfg, EXPORT_DIR))


def mode_index(key) -> int:
    """`key`'s position in MODES (vanilla when unknown)."""
    return next((i for i, m in enumerate(MODES) if m[0] == key), 0)


def first_step(index: int) -> str:
    """What the first-time question's button does before it selects the choice at `index`: "Download", or ""."""
    return "Download" if MODES[index][0] == MODELS_OVERHAUL and owed_bytes() and may_download() else ""


def fetch(log) -> None:
    """Download the overhaul's packs, their progress going to `log`."""
    with contextlib.redirect_stdout(LineSink(log)):
        if not fetch_packs():
            raise RuntimeError("Redguard Remastered could not be downloaded.")


def mode_options(_cfg: dict, asking: bool = False) -> list:
    """Each choice as a ModeOpt row; the overhaul says what it downloads, and needs downloads or the file."""
    owed, paths = owed_bytes(), [pack_path(pin) for pin in PACK_PINS]
    ready, size = not owed, f"{owed / 1e9:.1f} GB" if owed >= 1e9 else f"{owed / 1e6:.1f} MB"
    overhaul = ("" if ready else f"{size} download" if may_download() else
                f"Downloads are off; put {', '.join(path.name for path in paths)} in {paths[0].parent}")
    return [{"key": k, "name": n, "lines": lines, "need": overhaul if k == MODELS_OVERHAUL else "",
             "ok": k != MODELS_OVERHAUL or ready or may_download(),
             "tag": "Recommended" if k == MODELS_OVERHAUL else "", "action": ""} for k, n, lines in MODES]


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


def creature_options(cfg: dict) -> list:
    """Each creature choice as a ModeOpt row; Oblivion's is usable once Oblivion is converted."""
    ready = oblivion_ready(cfg, EXPORT_DIR)
    need = f"{OBLIVION} becomes a master of {REDGUARD_NAME}." if ready else f"Needs {OBLIVION} converted first"
    return [{"key": "", "name": name, "lines": lines, "need": need if ours else "",
             "ok": ready or not ours, "tag": "Recommended" if ours else "", "action": ""} for ours, name, lines in CREATURES]


def creature_index(cfg: dict) -> int:
    """The position in CREATURES of what a conversion would use now."""
    return 0 if redguard_masters(cfg, EXPORT_DIR) else 1


def owe_creatures(session, export_dir) -> int:
    """Owe the creature steps when the exported Redguard has the other game's creatures. How many records that drops.

    Covers a changed choice, an Oblivion converted or removed since, and a Redguard converted before there was a choice.
    """
    records = record_dir(export_dir, REDGUARD_NAME)
    if not (records / "NPC_.txt").is_file() or (
            masters_from_export_header(str(records)) == redguard_masters(session.cfg, export_dir)):
        return 0
    return sum(forget_step(step, [REDGUARD_NAME]) for step in CREATURE_STEPS)


def save_creatures(session, index: int) -> None:
    """Save whose creatures Redguard gets; an answer that could only be Skyrim's is not kept, so it is asked again."""
    if oblivion_ready(session.cfg, EXPORT_DIR):
        session.save(CREATURES_KEY, CREATURES[index][0])
