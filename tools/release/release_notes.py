#!/usr/bin/env python
"""Build release-tag notes: commits since the previous tag plus the GUI
pipeline steps those commits require the user to re-run.

Used by .github/workflows/tag-on-push.yml to annotate each auto-tag; runs
standalone from the repo root (it imports version.STEP_KEYS):

    python -m tools.release.release_notes                  # last tag -> HEAD
    python -m tools.release.release_notes --from 1.07 --to HEAD
    python -m tools.release.release_notes --tag 1.08       # title the notes

See: docs/commentary/version_upgrade_planning.md#what-a-release-owes
"""
from __future__ import annotations

import argparse
import ast
import functools
import re
import subprocess
import sys
import warnings
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS
from output_layout import DATA_ROOT
from version import CHECKLIST_HEADING, STEP_KEYS, scoped_label, split_label

SCRIPT_DIR = Path(__file__).resolve().parent.parent.parent
#: Where git runs: this checkout, or the checkout a development TESRACT.exe (no .git of its own) reads data from.
GIT_ROOT = SCRIPT_DIR if (SCRIPT_DIR / ".git").exists() else DATA_ROOT
#: Holds the shared `git cat-file --batch` process once `_cat_file` starts it.
_CAT_FILE: list = []

#: Every step label in GUI run order. See: docs/commentary/version_upgrade_planning.md#one-table-not-four
STEP_ORDER = [label for _key, label in STEP_KEYS]

#: What a packer change re-runs: any producing step ends in a pack, and every plugin with archives has this one.
REPACK_STEPS = ["5. Import"]
#: The body slot patch of each game the converted ones are played in.
BODY_PATCH_STEPS = ["Body Slot Patch", "Enderal Body Slot Patch"]

#: Redguard's exporter writes its own meshes, sounds and scripts, so every converting step reads its output.
REDGUARD_STEPS = ["1. Export", "2. Meshes", "4. Creatures", "5. Import", "6. Sounds", "7. Scripts"]

#: The standalone LOD mod's packager, added only when its one producing step fires.
LOD_PACKAGING_STEP = "Pack LOD"
LOD_PRODUCING_STEP = "Create LOD"

#: (repo-path regex, steps it stales); first match wins. See: docs/commentary/version_upgrade_planning.md#the-rules
RULES: list[tuple[str, list[str]]] = [
    (r"\.md$",                    []),
    (r"^tes4_export/redguard_overhaul[._]", []),
    (r"^assets/",                 []),
    (r"^tes4_export/\w*redguard",  REDGUARD_STEPS),
    (r"^tes4_export/",            ["1. Export", "5. Import"]),
    (r"^tes5_import/",            ["5. Import"]),
    (r"^script_convert/",         ["7. Scripts"]),
    (r"^papyrus_compile\.py$",    ["7. Scripts"]),
    (r"^navmesh_pins/",           ["5. Import"]),

    (r"^asset_convert/remaster/",              ["8. Remastered Items"]),
    (r"^asset_convert/audio/door_sounds\.py", ["5. Import"]),
    (r"^asset_convert/audio/mp3_length\.py", ["5. Import", "7. Scripts"]),
    (r"^asset_convert/audio/(voice_races|music_convert)\.py", ["5. Import", "6. Sounds"]),
    (r"^asset_convert/audio/morrowind_voice\.py", ["1. Export", "6. Sounds"]),
    (r"^asset_convert/audio/|^asset_convert/(video(_redguard)?|bink_file)\.py", ["6. Sounds"]),
    (r"^asset_convert/speedtree/", ["3. SpeedTrees"]),
    (r"^asset_convert/lod/bake_record\.py", []),
    (r"^asset_convert/lod/mesh_decimate\.py", ["2. Meshes", "Create LOD"]),
    (r"^asset_convert/texture/landscape_normals\.py", ["2. Meshes", "Create LOD"]),
    (r"^asset_convert/havok/(kf_decode|hkx_skeleton|hkx_ragdoll\w*|ragdoll_\w+|hkx_animobject|clip_retarget|"
     r"gun_anim_falloutnv|gun_vocabulary_falloutnv)\.py", ["2. Meshes", "4. Creatures"]),
    (r"^asset_convert/havok/(behavior_vocabulary|creature_sounds|npc_anim_table|thrown_morrowind)\.py",
     ["4. Creatures", "5. Import"]),
    (r"^asset_convert/havok/", ["4. Creatures"]),
    (r"^asset_convert/character/(face_bake|face_paint|face_skin|face_stage|faces|facegen_ctl|race_skin_falloutnv)\.py",
     ["5. Import"]),
    (r"^asset_convert/character/(face_heads|facegen_\w+)\.py", ["2. Meshes", "5. Import"]),
    (r"^asset_convert/sources/(mod_ingest|archive|source_registry|load_order_files|stage_stamp)\.py", []),
    (r"^asset_convert/sources/(export_sources|bsa_extract\w*)\.py", ["1. Export"]),
    (r"^asset_convert/sources/referenced_sounds\.py", ["6. Sounds"]),
    (r"^asset_convert/sources/tes3_chain\.py", ["5. Import"]),
    (r"^asset_convert/(?:\w+/)*(spt_\w+|flipbook)\.py", ["3. SpeedTrees"]),
    (r"^asset_convert/(?:\w+/)*(creature_pipeline|hkx_\w+|animation_data|"
     r"extract_skeleton_bones|kf_decode|kf_writer)\.py",
                                               ["4. Creatures"]),
    (r"^asset_convert/generated/",             ["4. Creatures"]),
    (r"^asset_convert/(?:\w+/)*worldmap_clouds\.py",    ["5. Import", "Create LOD"]),
    (r"^asset_convert/lod/", ["Create LOD"]),
    (r"^asset_convert/(?:\w+/)*(body_slots|mesh_cut)\.py", ["2. Meshes", *BODY_PATCH_STEPS]),
    (r"^tools/creature/patch_body_slots\.py",           BODY_PATCH_STEPS),
    (r"^asset_convert/(?:\w+/)*skin_replacement\.py",   ["2. Meshes", *BODY_PATCH_STEPS]),
    (r"^asset_convert/(?:\w+/)*(bsa_pack|bsa_write|mod_pack)\.py", REPACK_STEPS),
    (r"^asset_convert/(?:\w+/)*texture_prune\.py",      ["2. Meshes"]),
    (r"^asset_convert/(?:\w+/)*skyrim_assets\.py",
                                               ["2. Meshes", "4. Creatures",
                                                *BODY_PATCH_STEPS]),
    (r"^asset_convert/ui/(?:item_icons|scope_falloutnv|avm1)\.py$", ["5. Import", "Package SKSE Mod"]),
    (r"^asset_convert/ui/(?:ui_menus|ui_cursor|swf)\.py$", ["Convert Oblivion UI"]),
    (r"^asset_convert/ui/(?!book_inam|__init__)", ["Package SKSE Mod"]),
    (r"^asset_convert/(?:\w+/)*",                       ["2. Meshes"]),

    (r"^native/.*\.txt$|^native/src/launcher/|^native/build\.py$|^native/\.gitignore$", []),
    (r"^native/(src/|dist/_)navgrow", ["5. Import"]),
    (r"^native/(src/|dist/_)bink", ["6. Sounds"]),
    (r"^native/(src/|dist/_)speedtree", ["3. SpeedTrees"]),
    (r"^native/(src/|dist/_)headfit", ["2. Meshes"]),
    (r"^native/",                 ["2. Meshes", "4. Creatures", "Create LOD"]),
    (r"^convert_pipeline\.py$",   ["CONVERT"]),
    (r"^convert\.py$",            []),
    (r"^output_layout\.py$",      []),
    (r"^core/collision_options\.py$",  ["2. Meshes"]),
    (r"^core/(?:worker_budget|subprocess_flags|process_job|run_log|plugin_masters)\.py$", []),
    (r"^gui\.py$|^gui\.pyw$|^core/gui/|^core/", ["GUI"]),

    (r"^docs/",                   []),
    (r"^tests/",                  []),
    (r"^tools/esm/make_master\.py$",         ["5. Import"]),
    (r"^tools/release/create_lod\.py$",       ["Create LOD"]),
    (r"^tools/release/pack_lod\.py$",         ["Pack LOD"]),
    (r"^tools/release/package_start_mod\.py$", ["Package Start Mod"]),
    (r"^tools/release/make_enderal_select_esp\.py$|^EnderalGameSelect/", ["Package Enderal Start Mod"]),
    (r"^tools/release/make_enderal_nehrim_esp\.py$|^EnderalNehrim/", []),
    (r"^tools/release/enderal_files\.py$", ["Package Enderal Start Mod"]),
    (r"^tools/release/package_runtime_dll\.py$", ["Package SKSE Mod"]),
    (r"^tools/misc/convert_ui\.py$",          ["Convert Oblivion UI"]),
    (r"^tools/",                  []),
    (r"^references/",             []),
    (r"^external/",               []),
    (r"^game_bridge/|^navmesh_cache/", []),
    (r"^\.github/",               []),
    (r"^\.claude/|^\.vscode/",    []),
    (r"^TESGameSelect/",          ["Package Start Mod"]),
    (r"^tes_runtime/(?:.*/testdata/|.*_test\.cpp$)", []),
    (r"^tes_runtime/",            ["Package SKSE Mod"]),
    (r"^preflight\.py$|^convert_cli\.py$|^source_paths\.py$", []),
    (r"^requirements\.txt$",      []),
    (r"^version\.py$|^VERSION$",  []),
    (r"^CLAUDE\.md$|^README\.md$|^TODO\.txt$|^CK_WARNINGS", []),
    (r"^conversion_config\.json$|^pyproject\.toml$|^\.git\w+$", []),
    (r"^[^/]+\.code-workspace$", []),
    (r"^TES Auto-Convert\.cmd$|^skyb_retarget/", []),
]

#: (path regex, the one plugin its files change). See: docs/commentary/version_upgrade_planning.md#scoped-steps
SCOPES: list[tuple[str, str]] = [
    (r"^navmesh_pins/(.+)\.json$", r"\1"),
    (r"^tes4_export/\w*redguard|^tes5_import/(\w+/)*redguard|^asset_convert/video_redguard\.py$", "Redguard.esm"),
]

#: Each step's percent of a full conversion. See: docs/commentary/version_upgrade_planning.md#update-size
SHARES = {"1. Export": 1, "2. Meshes": 29, "3. SpeedTrees": 1, "4. Creatures": 8, "5. Import": 25, "6. Sounds": 17,
          "7. Scripts": 1, "Create LOD": 18}

#: The pipeline file whose phase functions the step mapper reads.
PIPELINE_FILE = "convert_pipeline.py"

#: The step each pipeline phase function produces. See: docs/commentary/version_upgrade_planning.md#convert-py
PHASE_STEPS: dict[str, list[str]] = {
    "phase_export":             ["1. Export"],
    "phase_assets":             ["2. Meshes"],
    "phase_speedtrees":         ["3. SpeedTrees"],
    "phase_creatures":          ["4. Creatures"],
    "phase_import":             ["5. Import"],
    "phase_faces":              ["5. Import"],
    "phase_sounds":             ["6. Sounds"],
    "phase_scripts":            ["7. Scripts"],
    "phase_compile":            ["7. Scripts"],
    "phase_lod":                ["Create LOD"],
    "phase_modify_body_meshes": BODY_PATCH_STEPS,
    "phase_pack":               REPACK_STEPS,
    "phase_remaster":           ["8. Remastered Items"],
    "phase_pack_zip":           [],
}

#: The hand-written notes of the release after `{}`. See: docs/commentary/version_upgrade_planning.md#written-notes
WRITTEN_NOTES = "docs/releases/after_{}.md"

#: The unit holding a file's top-level code that is not a def, class, assignment or import.
MODULE_UNIT = "<module>"


# ---------------------------------------------------------------------------
# git
# ---------------------------------------------------------------------------

def _run(args: list[str]) -> str:
    """Stdout of `git <args>` run at GIT_ROOT, stripped."""
    return subprocess.run(
        ["git", *args], cwd=GIT_ROOT, check=True,
        capture_output=True, encoding="utf-8", errors="replace", **POPEN_FLAGS,
    ).stdout.strip()


def _tag_key(tag: str) -> tuple[int, int]:
    """Rank a MAJOR.MM or MAJOR.MMM tag in thousandths; unparseable sorts first."""
    major, _, minor = tag.partition(".")
    try:
        return (int(major), int(minor) * (10 if len(minor) == 2 else 1))
    except ValueError:
        return (-1, -1)


def previous_tag() -> str | None:
    """Latest release tag (MAJOR.MM or MAJOR.MMM) in the repo; None when there is none."""
    try:
        tags = _run(["tag", "-l", "[0-9]*.[0-9][0-9]",
                     "[0-9]*.[0-9][0-9][0-9]"]).splitlines()
    except subprocess.CalledProcessError:
        return None
    tags = [t.strip() for t in tags if t.strip()]
    return max(tags, key=_tag_key) if tags else None


def commits_between(rev_from: str | None, rev_to: str) -> list[tuple[str, str]]:
    """[(short_sha, subject)] oldest-first for rev_from..rev_to."""
    rng = f"{rev_from}..{rev_to}" if rev_from else rev_to
    out = _run(["log", "--reverse", "--no-merges", "--format=%h%x1f%s", rng])
    return [tuple(line.split("\x1f", 1)) for line in out.splitlines()
            if "\x1f" in line]


def changed_files(rev_from: str | None, rev_to: str) -> list[str]:
    """Paths changed in rev_from..rev_to, or every tracked path when rev_from is None."""
    if rev_from:
        out = _run(["diff", "--name-only", f"{rev_from}..{rev_to}"])
    else:
        out = _run(["ls-tree", "-r", "--name-only", rev_to])
    return [p for p in out.splitlines() if p.strip()]


def _cat_file() -> subprocess.Popen:
    """The one `git cat-file --batch` process at GIT_ROOT that every file read shares (started on first use)."""
    if not _CAT_FILE or _CAT_FILE[0].poll() is not None:
        _CAT_FILE[:] = [subprocess.Popen(["git", "cat-file", "--batch"], cwd=GIT_ROOT, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, **POPEN_FLAGS)]
    return _CAT_FILE[0]


@functools.lru_cache(maxsize=1024)
def _source_at(rev: str, path: str) -> str | None:
    """`path`'s text at `rev`; None when it does not exist there."""
    proc = _cat_file()
    proc.stdin.write(f"{rev}:{path}\n".encode())
    proc.stdin.flush()
    header = proc.stdout.readline().split()
    if len(header) != 3:
        return None
    data = proc.stdout.read(int(header[2]))
    proc.stdout.read(1)
    return data.decode("utf-8", "replace")


def _release_tags(tags: list[str]) -> list[str]:
    """The MAJOR.MM / MAJOR.MMM release tags among `tags`, oldest first."""
    return sorted((t for t in tags if re.fullmatch(r"\d+\.\d{2,3}", t)), key=_tag_key)


@functools.lru_cache(maxsize=1)
def _unreleased() -> tuple:
    """The full hash of every commit on a branch that no numbered tag holds, asked of git once per run."""
    return tuple(_run(["rev-list", "--branches", "HEAD", "--not", "--tags=[0-9]*"]).split())


def first_release_containing(sha: str) -> str | None:
    """The oldest release tag whose commit includes `sha`; None when no release does yet."""
    if any(full.startswith(sha) for full in _unreleased()):
        return None
    found = _release_tags(_run(["tag", "--contains", sha]).split())
    return found[0] if found else None


# ---------------------------------------------------------------------------
# Python structure: which top-level units really changed
# ---------------------------------------------------------------------------

def _parse(source: str) -> ast.Module:
    """`ast.parse`, without the SyntaxWarnings an old revision's escapes raise."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(source)


def _strip_docstrings(tree: ast.AST) -> ast.AST:
    """Drop every module, class and function docstring from `tree` in place."""
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                              ast.AsyncFunctionDef))
                and body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            node.body = body[1:] or [ast.Pass()]
    return tree


def _unit_name(node: ast.stmt) -> str | None:
    """The name a top-level def, class or single-name assignment binds, else None."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    targets = getattr(node, "targets", None) or [getattr(node, "target", None)]
    if isinstance(node, (ast.Assign, ast.AnnAssign)) and len(targets) == 1 \
            and isinstance(targets[0], ast.Name):
        return targets[0].id
    return None


def _units(source: str) -> dict[str, tuple[str, bool]] | None:
    """{unit name: (AST dump, decorated)} for a file's top level; None if unparseable.

    Imports are omitted, and every statement that binds no name is pooled
    into MODULE_UNIT.
    """
    try:
        tree = _strip_docstrings(_parse(source))
    except SyntaxError:
        return None
    units: dict[str, tuple[str, bool]] = {}
    loose: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        name = _unit_name(node)
        if name is None:
            loose.append(ast.dump(node))
        else:
            units[name] = (ast.dump(node), bool(getattr(node, "decorator_list", ())))
    units[MODULE_UNIT] = ("\n".join(loose), False)
    return units


def modified_units(path: str, rev_from: str | None, rev_to: str) -> set[str] | None:
    """Top-level units of a Python file whose code changed; None when not comparable.

    A brand-new undecorated unit is not a change: nothing runs it until a
    caller changes, and that caller is a change of its own.  Comments,
    docstrings and imports never count.
    See: docs/commentary/version_upgrade_planning.md#python-files
    """
    if not path.endswith(".py") or not rev_from:
        return None
    sources = [_source_at(rev, path) for rev in (rev_from, rev_to)]
    if None in sources:
        return None
    old, new = (_units(s) for s in sources)
    if old is None or new is None:
        return None
    return ({name for name, unit in old.items() if new.get(name) != unit}
            | {name for name, (_dump, decorated) in new.items()
               if name not in old and decorated})


def _references(node: ast.AST) -> set[str]:
    """Every bare name `node` loads."""
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _reachable(graph: dict[str, set[str]], start: str) -> set[str]:
    """`start` plus every top-level unit it references, transitively."""
    seen, todo = set(), [start]
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(graph.get(name, ()))
    return seen


def convert_py_steps(rev_from: str | None, rev_to: str) -> list[str] | None:
    """Steps a pipeline change stales: each phase_* that reaches a changed unit.

    A changed unit no phase reaches (main, the run and dispatch helpers) is
    orchestration and costs nothing.  None -- every step -- when the file is
    new, unparseable, or its loose top-level code changed.
    See: docs/commentary/version_upgrade_planning.md#convert-py
    """
    changed = modified_units(PIPELINE_FILE, rev_from, rev_to)
    if changed is None or MODULE_UNIT in changed:
        return None
    tree = _parse(_source_at(rev_to, PIPELINE_FILE))
    graph = {_unit_name(n): _references(n) for n in tree.body if _unit_name(n)}
    steps = {step for phase, mapped in PHASE_STEPS.items()
             if _reachable(graph, phase) & changed for step in mapped}
    return sorted(steps)


def inert_paths(paths: list[str], rev_from: str | None, rev_to: str) -> set[str]:
    """Python files among `paths` whose change modified no top-level unit."""
    return {p for p in paths if p != PIPELINE_FILE
            and modified_units(p, rev_from, rev_to) == set()}


# ---------------------------------------------------------------------------
# Paths to steps
# ---------------------------------------------------------------------------

def rule_for(path: str) -> list[str] | None:
    """The steps RULES maps `path` to (first match wins); None when no rule matches."""
    p = path.replace("\\", "/")
    return next((mapped for pattern, mapped in RULES if re.search(pattern, p)), None)


def _forces_all(mapped: list[str], convert_steps: list[str] | None) -> bool:
    """True when a rule's result means every step."""
    return "ALL" in mapped or ("CONVERT" in mapped and convert_steps is None)


def all_steps_causes(paths: list[str], convert_steps: list[str] | None) -> list[str]:
    """The paths that forced every step, for the notes to name."""
    return [p for p in paths
            if (mapped := rule_for(p)) is not None and _forces_all(mapped, convert_steps)]


def _rule_steps(mapped: list[str], convert_steps: list[str] | None) -> list[str]:
    """The concrete steps one rule's result stands for."""
    if _forces_all(mapped, convert_steps):
        return STEP_ORDER
    if "CONVERT" in mapped:
        return convert_steps
    return [] if "GUI" in mapped else mapped


def scope_of(path: str) -> str | None:
    """The one plugin a change to `path` reaches; None when it reaches every plugin."""
    p = path.replace("\\", "/")
    return next((m.expand(plugin) for pattern, plugin in SCOPES if (m := re.search(pattern, p))), None)


def _with_packaging(steps: dict[str, set]) -> list[str]:
    """`steps` ({step: its files' scopes}) plus the packaging they imply, as checklist labels in GUI order."""
    if LOD_PRODUCING_STEP in steps:
        steps[LOD_PACKAGING_STEP] = {None}
    return [s if None in steps[s] else scoped_label(s, steps[s]) for s in STEP_ORDER if s in steps]


def steps_for_paths(paths: list[str],
                    convert_steps: list[str] | None = None,
                    ) -> tuple[list[str], list[str], bool]:
    """→ (ordered checklist labels, paths no rule matched, gui_only_change).

    `convert_steps` is `convert_py_steps`'s answer; None means every step.
    `gui_only_change` is True when the GUI changed but no conversion output did.
    """
    steps: dict[str, set] = {}
    unmatched: list[str] = []
    gui_touched = False
    for path in paths:
        mapped = rule_for(path)
        if mapped is None:
            unmatched.append(path.replace("\\", "/"))
            continue
        gui_touched |= "GUI" in mapped
        for step in _rule_steps(mapped, convert_steps):
            steps.setdefault(step, set()).add(scope_of(path))
    return _with_packaging(steps), unmatched, (gui_touched and not steps)


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def _commit_lines(rev_from: str | None, commits: list[tuple[str, str]]) -> list[str]:
    """The notes' header block listing each commit."""
    count = f"{len(commits)} commit{'' if len(commits) == 1 else 's'}"
    head = f"Changes since {rev_from} ({count}):" if rev_from else f"Initial release ({count}):"
    body = [f"  {sha}  {subject}" for sha, subject in commits] or ["  (no commits)"]
    return [head, "", *body, ""]


def lines_changed(rev_from: str | None, rev_to: str) -> list[str]:
    """The notes' block counting the lines added and removed since `rev_from`; empty for the first release."""
    if not rev_from:
        return []
    stat = _run(["diff", "--shortstat", rev_from, rev_to])
    files, added, removed = (int(m[1]) if (m := re.search(rf"(\d+) {word}", stat)) else 0
                             for word in ("file", "insertion", "deletion"))
    return [f"Lines added: {added:,}. Lines removed: {removed:,}. Files changed: {files:,}.", ""]


def written_notes(rev_from: str | None, rev_to: str) -> str | None:
    """The hand-written notes committed at `rev_to` for the release after `rev_from`; None when there are none."""
    return _source_at(rev_to, WRITTEN_NOTES.format(rev_from))


def _folded(lines: list[str]) -> list[str]:
    """A block of `_commit_lines` as a dropdown under its first line, which GitHub shows closed."""
    head, _blank, *body, _end = lines
    return ["<details>", f"<summary>{head.rstrip(':')}</summary>", "", "```", *body, "```", "", "</details>", ""]


def _percent(steps: list[str], plugin: str = "") -> int:
    """The share of a full conversion that `steps` cost `plugin` ("": a plugin no step is scoped to)."""
    return sum(SHARES.get(label, 0) for label, only in map(split_label, steps) if not only or plugin in only)


def _size_text(percent: int) -> str:
    """`percent` of a full conversion in words."""
    return f"about {percent}%" if percent >= 5 else "under 5%"


def size_line(steps: list[str]) -> str:
    """The notes' one line on how long updating takes. See: docs/commentary/version_upgrade_planning.md#update-size"""
    every = _percent(steps)
    named = sorted({name for step in steps for name in split_label(step)[1]})
    more = [f"{name}: {_size_text(size)}" for name in named if (size := _percent(steps, name)) > every]
    if not steps:
        return "Converted games need no updating."
    extra = f" ({', '.join(more)})" if more else ""
    return f"Updating a converted game takes {_size_text(every)} of the time of a full conversion{extra}."


def _step_lines(steps: list[str], causes: list[str]) -> list[str]:
    """The checklist block that version.py parses back, plus why every step fired."""
    lines = [CHECKLIST_HEADING, "", *(f"  [x] {step}" for step in steps)]
    if causes:
        lines += ["", "  Every step, because of: " + ", ".join(causes)]
    return lines


def _unmatched_lines(unmatched: list[str]) -> list[str]:
    """The trailing block listing paths no rule covers, capped at 20."""
    uniq = sorted(set(unmatched))
    if not uniq:
        return []
    more = [f"  ... and {len(uniq) - 20} more"] if len(uniq) > 20 else []
    return ["", "Unmapped paths (no step selected -- judge for yourself, and "
            "add a rule in tools/release/release_notes.py):",
            *[f"  {p}" for p in uniq[:20]], *more]


def _live_changes(rev_from: str | None, rev_to: str) -> tuple[list[str], list[str] | None]:
    """(paths rev_from..rev_to really changed, the steps the pipeline's change costs)."""
    paths = changed_files(rev_from, rev_to)
    inert = inert_paths(paths, rev_from, rev_to)
    return [p for p in paths if p not in inert], convert_py_steps(rev_from, rev_to)


def build_notes(tag: str | None, rev_from: str | None, rev_to: str) -> str:
    """The full tag message: title, lines changed, commits, how long updating takes, and the app's hidden checklist.

    With written notes, those come first and the commits fold into a dropdown.
    See: docs/commentary/version_upgrade_planning.md#hidden-checklist
    """
    paths, convert_steps = _live_changes(rev_from, rev_to)
    steps, unmatched, _gui_only = steps_for_paths(paths, convert_steps)
    lines = [f"Release {tag}" if tag else "Release notes", ""]
    lines += lines_changed(rev_from, rev_to)
    commits = _commit_lines(rev_from, commits_between(rev_from, rev_to))
    written = written_notes(rev_from, rev_to)
    lines += [written.strip(), "", *_folded(commits)] if written else commits
    lines += [size_line(steps), "", "<!--", *_step_lines(steps, all_steps_causes(paths, convert_steps)),
              *_unmatched_lines(unmatched), "-->"]
    return "\n".join(lines) + "\n"


def main() -> int:
    """CLI entry point: print or write the notes for --from..--to."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="rev_from", default=None,
                    help="Start revision (default: latest MAJOR.MM tag)")
    ap.add_argument("--to", dest="rev_to", default="HEAD",
                    help="End revision (default: HEAD)")
    ap.add_argument("--tag", default=None,
                    help="Tag name to title the notes with")
    ap.add_argument("--output", default=None,
                    help="Write notes to this file instead of stdout")
    args = ap.parse_args()

    rev_from = args.rev_from if args.rev_from is not None else previous_tag()
    notes = build_notes(args.tag, rev_from, args.rev_to)
    if args.output:
        Path(args.output).write_text(notes, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
