"""Cross-reference graph for TES4 FormID/EditorID/Script lookups."""

import mmap
from bisect import bisect_left
import os
import re
import sys

from script_convert.constants import (
    UNSCRIPTED_SIGNATURES,
    PLACED_REF_SIGS, PLAYER_ALIAS_EXTENDS, TYPE_MAP,
    papyrus_script_name
)
from script_convert.command_rows import (
    ACTOR_ONLY_FUNCTIONS, OBJREF_SHARED_FUNCTIONS
)
from script_convert.held_package import HOLDS
from script_convert.remote_adds import index_adds
from script_convert.script_owners import adopt_ref_scripts, listed_function
from script_convert.spoken_stage import saying_stages
from tes5_import.base.mesh_bounds import get_mesh_physics_flags
from tes5_import.base.text_reader import parse_export_file
from asset_convert.game_paths import current_namespace
from core.plugin_masters import (
    master_chain, master_dir, master_index_map, masters_from_export_header
)
from core.worker_budget import worker_count
from core.worldspace_names import converted_worldspace_edid, renames_for
from tes5_import.base.text_reader import unescape_value

# ===========================================================================
# Cross-reference graph builder
# ===========================================================================

# Record types the scan skips entirely: they have no EditorIDs and can never
# be referenced from a script, and together they are ~85% of the export bytes
# (LAND.txt alone is ~1.4 GB).
_SCAN_SKIP_SIGS = {'LAND', 'PGRD', 'ROAD'}

# Byte size of one scan job; big files split across workers at this grain.
_SCAN_CHUNK_BYTES = 16 * 1024 * 1024


def _scan_chain(export_dir: str) -> tuple:
    """(`_export_dirs_with_masters`, the worldspace renames that chain applies)."""
    dirs = _export_dirs_with_masters(export_dir)
    return dirs, renames_for(dirs)


def _export_dirs_with_masters(export_dir: str) -> list:
    """`export_dir` preceded by its masters' export dirs, deepest first.

    Masters come FIRST so the last-wins merge lets an overriding plugin's own
    version of a record win. A master with no export is reported, not skipped silently.
    See: docs/reference/pipeline.md#master-resolution
    """
    dirs = []
    for name in master_chain(export_dir):
        d = master_dir(export_dir, name)
        if os.path.isdir(d):
            dirs.append(d)
        else:
            print(f"    WARNING: master export not found ({d}); "
                  f"script references to {name}'s records will not resolve")
    return dirs + [str(export_dir)]


def _new_scan_out() -> dict:
    return {
        'formid_to_edid': {}, 'edid_to_formid': {},
        'script_formid_to_edid': {}, 'script_formid_to_type': {},
        'record_scri': {}, 'record_base': {}, 'record_type': {},
        'record_parent': {},
        'quest_edids': set(), 'repeat_stage_quests': set(), 'npc_formids': set(), 'fragment_stages': {},
        'saying_stages': {},
        'gate_scripts': set(), 'radio_scripts': set(), 'vats_messages': set(),
        'mgef_models': set(), 'spell_effects': {},
        'global_types': {}, 'global_values': {},
        'pack_type': {}, 'once_per_day_packs': set(), 'holding_packs': {}, 'actor_packages': {},
        'dead_bases': set(),
        'actor_speed': {}, 'move_gmsts': {},
        'record_model': {},
        # CELL geometry, for GetInCell: {formid: (is_interior, wrld_fid, x, y)}.
        # An EXTERIOR cell cannot back a Papyrus `Cell` property (see
        # get_cell_family), so its membership test is made from these instead.
        'cell_geom': {},
        # BOOK FormIDs carrying an ENAM: the importer writes these as SCRL, not
        # BOOK, so a property typed from the source signature would not bind.
        'enchanted_books': set(),
    }


_EFFECT_FIELD_RE = re.compile(r'Effect\[(\d+)\]\.(EFID|ActorValue)$')


def _int_or(text, default: int) -> int:
    """`text` as an int, or `default` when it is absent or not a number."""
    try:
        return int(text)
    except (TypeError, ValueError):
        return default


def _spell_effect_list(rec: dict) -> list:
    """[(effect code, actor value int), ...] in Effect[n] order."""
    effects: list[tuple[str, int]] = []
    for key, val in rec.items():
        m = _EFFECT_FIELD_RE.match(key)
        if not m:
            continue
        idx = int(m.group(1))
        while len(effects) <= idx:
            effects.append(('', -1))
        code, av = effects[idx]
        effects[idx] = ((val, av) if m.group(2) == 'EFID'
                        else (code, _int_or(val, av)))
    return effects


def index_record_details(tables: dict, sig: str, formid: str, edid: str,
                         rec: dict, rekey=lambda v: v) -> None:
    """Fill the tables a record's own fields feed: model, MGEF shader, SPEL effects, GLOB, enchanted BOOK.

    `tables` maps table name -> dict/set (a scan result, or a graph's `vars()`), so the
    CLI scan and the importer's hand-built graph index these identically; `rekey`
    corrects a master record's id fields.
    See: docs/commentary/tes5_import_pipeline.md#phase-0-xref-mirrors-cli-scan
    """
    model = rec.get('Model.MODL')
    if model:
        tables['record_model'][formid] = model
    if sig in PLACED_REF_SIGS and rec.get('XESP.Reference'):
        tables['record_parent'][formid] = rekey(rec['XESP.Reference'])
    low = edid.lower() if edid else ''
    if sig == 'MGEF' and low:
        if rec.get('Model.MODL'):
            tables['mgef_models'].add(low)
    elif sig == 'SPEL' and low:
        effects = _spell_effect_list(rec)
        if effects:
            tables['spell_effects'][low] = effects
    elif sig == 'GLOB' and low:
        if rec.get('FNAM.Type'):
            tables['global_types'][low] = rec['FNAM.Type'].strip()
        try:
            tables['global_values'][low] = float(rec.get('FLTV.Value'))
        except (TypeError, ValueError):
            pass
    elif sig == 'BOOK' and (rec.get('ENAM') or '').strip().strip('0'):
        tables['enchanted_books'].add(formid)
    _index_move_speed(tables, sig, formid, low, rec)


#: The GMSTs of TES4's walk-speed formula: walk = Min + (Max - Min) * Speed / 100.
_MOVE_GMSTS = frozenset({'fmovecharwalkmin', 'fmovecharwalkmax',
                         'fmovecreaturewalkmin', 'fmovecreaturewalkmax'})


def _index_move_speed(tables: dict, sig: str, formid: str, low: str, rec: dict) -> None:
    """An actor's authored Speed attribute, or a walk-speed GMST's value."""
    if sig in ('NPC_', 'CREA'):
        speed = _int_or(rec.get('DATA.Speed'), None)
        if speed is not None:
            tables['actor_speed'][formid] = speed
    elif sig == 'GMST' and low in _MOVE_GMSTS:
        try:
            tables['move_gmsts'][low] = float(rec.get('DATA.Value'))
        except (TypeError, ValueError):
            pass




#: An OBSE `begin Function` header at a line start, in raw or export-escaped (`\n`) SCTX text.
_UDF_BLOCK_RE = re.compile(r'(?:^|\\n)(?:\s|\\t)*begin\s+function\b', re.I | re.M)

#: SCHR.Type of a quest script.
QUEST_SCRIPT_TYPE = 1


def is_function_script(sctx: str) -> bool:
    """True for an OBSE user-function script (raw or export-escaped SCTX)."""
    return bool(_UDF_BLOCK_RE.search(sctx or ''))


def hosted_script_type(schr_type: int, sctx: str) -> int:
    """SCHR type a script is HOSTED as; an OBSE function script is a quest's.

    See: docs/commentary/script_convert.md#udf-host-quest
    """
    return QUEST_SCRIPT_TYPE if is_function_script(sctx) else schr_type


def _record_fields(lines: list) -> dict:
    """A record's KEY=VALUE lines as a dict; a repeated key keeps its last value."""
    return dict(line.rstrip().partition('=')[::2] for line in lines if '=' in line)


def _int_field(rec: dict, key: str, base: int = 10):
    """The field's leading number, or None when it is absent or not a number."""
    try:
        return int(rec[key].split()[0], base)
    except (KeyError, ValueError, IndexError):
        return None


def _scan_scpt(rec: dict, formid: str, edid: str, out: dict) -> None:
    """A script's EditorID and hosting type."""
    if edid:
        out['script_formid_to_edid'][formid] = edid
    schr_type = _int_field(rec, 'SCHR.Type')
    if schr_type is not None:
        out['script_formid_to_type'][formid] = hosted_script_type(
            schr_type, rec.get('SCTX', ''))


def _scan_cell(rec: dict, formid: str, _edid: str, out: dict) -> None:
    """A cell's interior flag, worldspace and grid position, for GetInCell."""
    flags = _int_field(rec, 'DATA.Flags', 0)
    if flags is not None:
        out['cell_geom'][formid] = (bool(flags & 1), rec.get('ParentWRLD') or '',
                                    _int_field(rec, 'XCLC.X'), _int_field(rec, 'XCLC.Y'))


def _scan_actor(rec: dict, formid: str, _edid: str, out: dict) -> None:
    """An NPC_/CREA and its AI package list."""
    out['npc_formids'].add(formid)
    packs = [m.group(0) for k, v in rec.items() if k.startswith('AIPackage[')
             for m in [re.match(r'\w+', v)] if m]
    if packs:
        out['actor_packages'][formid] = packs
    if _int_or(rec.get('DATA.Health'), 1) <= 0:
        out['dead_bases'].add(formid)


def scan_pack(rec: dict, formid: str, _edid: str, out: dict) -> None:
    """A package's procedure type, and whether it is Once Per Day (PKDT flag 0x400) or holds its actor."""
    pkdt_type = _int_field(rec, 'PKDT.Type')
    if pkdt_type is not None:
        out['pack_type'][formid] = pkdt_type
    flags = _int_field(rec, 'PKDT.Flags', 0) or 0
    if flags & 0x400:
        out['once_per_day_packs'].add(formid)
    if flags & HOLDS:
        out['holding_packs'][formid] = flags & HOLDS


def _scan_qust(rec: dict, _formid: str, edid: str, out: dict) -> None:
    """A quest's EditorID, whether it allows repeated stages (DATA 0x08), its stages with a fragment and with a Say."""
    if edid:
        out['quest_edids'].add(edid.lower())
        if (_int_field(rec, 'DATA.Flags', 0) or 0) & 0x08:
            out['repeat_stage_quests'].add(edid.lower())
        out['fragment_stages'][edid.lower()] = _fragment_stages(rec)
        out['saying_stages'][edid.lower()] = saying_stages(rec)


def _fragment_stages(rec: dict) -> set:
    """Stage indices whose log has journal text or a result script, as quest_fragments.stage_fragments counts."""
    stages = set()
    for i in range(_int_field(rec, 'StageCount', 0) or 0):
        for j in range(_int_field(rec, f'Stage[{i}].LogCount', 0) or 0):
            if rec.get(f'Stage[{i}].Log[{j}].Text') or rec.get(f'Stage[{i}].Log[{j}].ResultScript', '').strip():
                stages.add(_int_field(rec, f'Stage[{i}].Index', 0) or 0)
    return stages


def _scan_door(rec: dict, _formid: str, _edid: str, out: dict) -> None:
    """The script of a door flagged Oblivion Gate (FNAM bit 0)."""
    if (_int_field(rec, 'FNAM.Flags', 0) or 0) & 0x01 and rec.get('SCRI'):
        out['gate_scripts'].add(rec['SCRI'].upper())


def _scan_activator(rec: dict, _formid: str, _edid: str, out: dict) -> None:
    """The script of an activator that is a Fallout radio (RNAM)."""
    if rec.get('RNAM.RadioStation') and rec.get('SCRI'):
        out['radio_scripts'].add(rec['SCRI'].upper())


def _scan_message(rec: dict, _formid: str, edid: str, out: dict) -> None:
    """The EditorID (lowercased) of a message that tells the player to press the VATS key."""
    if edid and '&sUActnVats;' in rec.get('DESC', ''):
        out['vats_messages'].add(edid.lower())


#: Signature -> the indexer for the fields only that record type carries.
_SIG_SCANNERS = {'SCPT': _scan_scpt, 'CELL': _scan_cell, 'NPC_': _scan_actor,
                 'CREA': _scan_actor, 'PACK': scan_pack, 'QUST': _scan_qust, 'DOOR': _scan_door,
                 'ACTI': _scan_activator, 'MESG': _scan_message}


#: The fields of a record that hold a FormID, beside its own and every `AIPackage[n]`.
_ID_FIELDS = ('SCRI', 'NAME', 'ParentWRLD', 'DATA.EffectShader', 'DATA.EnchantEffect',
              'XESP.Reference')

_FORMID_RE = re.compile(r'[0-9A-Fa-f]{8}')


def _index_remaps(export_dir: str, dirs: list) -> list:
    """For each folder of `dirs`: {index byte of its ids -> `export_dir`'s}, or None.

    None reads the ids as written: the plugin's own folder, and a master whose
    every index already agrees. A master the plugin does not list keeps only
    the indexes that name a file it does list.
    See: docs/commentary/tes5_import_override.md#script-graph-rekeys-masters
    """
    names = masters_from_export_header(export_dir)
    slot_of = {n.lower(): i for i, n in enumerate(names)}
    name_of = {master_dir(export_dir, n): n.lower() for n in master_chain(export_dir)}
    remaps = []
    for folder in dirs[:-1]:
        slot = slot_of.get(name_of.get(folder))
        remap = {k: v for k, v in master_index_map(folder, slot, names).items() if v is not None}
        identity = slot is not None and remap == {i: i for i in range(slot + 1)}
        remaps.append(None if identity else remap)
    return remaps + [None]


def _rekey(value: str, remap: dict) -> str:
    """`value` (a hex FormID, text may follow) in the plugin's index space; '' for a file it does not load."""
    m = _FORMID_RE.match(value or '')
    if not m:
        return value
    raw = int(m.group(0), 16)
    slot = remap.get(raw >> 24)
    if slot is None:
        return ''
    return '%08X%s' % (slot << 24 | raw & 0xFFFFFF, value[8:])


def _rekey_record(rec: dict, remap: dict) -> None:
    """Move a master record's own id and its id fields into the plugin's index space."""
    for key in rec:
        if key == 'FormID' or key in _ID_FIELDS or key.startswith('AIPackage['):
            rec[key] = _rekey(rec[key], remap)


def _scan_record_lines(sig: str, lines: list, out: dict, remap: dict = None):
    """Scan one record's KEY=VALUE lines into the partial result dicts.

    `remap` is given for a master's record (`_index_remaps`).
    """
    rec = _record_fields(lines)
    if remap is not None:
        _rekey_record(rec, remap)
    formid = rec.get('FormID')
    if not formid:
        return
    edid = rec.get('EditorID')
    if edid:
        out['formid_to_edid'][formid] = edid
        out['edid_to_formid'][edid.lower()] = formid
    scanner = _SIG_SCANNERS.get(sig)
    if scanner:
        scanner(rec, formid, edid, out)
    index_record_details(out, sig, formid, edid, rec)
    if rec.get('SCRI'):
        out['record_scri'][formid] = rec['SCRI']
    if rec.get('NAME') and sig in PLACED_REF_SIGS:
        out['record_base'][formid] = rec['NAME']
    out['record_type'][formid] = sig


def _scan_range(args: tuple) -> dict:
    """Scan the records whose BEGIN delimiter starts in [start, end).

    args = (fpath, sig, start, end, remap). Module-level so it is picklable for
    ProcessPoolExecutor; boundary rule matches text_reader.parse_file_range.
    """

    from tes5_import.base.text_reader import (DELIM_BEGIN, DELIM_END,
                                              find_delim_line)

    fpath, sig, start, end, remap = args
    out = _new_scan_out()
    try:
        f = open(fpath, 'rb')
    except OSError:
        return out
    with f:
        try:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:  # empty file
            return out
        try:
            begin = find_delim_line(mm, DELIM_BEGIN, start)
            while begin != -1 and begin < end:
                nl = mm.find(b'\n', begin)
                if nl < 0:
                    break
                rec_end = find_delim_line(mm, DELIM_END, nl + 1)
                if rec_end < 0:
                    break
                block = mm[nl + 1:rec_end].decode('utf-8', errors='replace')
                _scan_record_lines(sig, block.split('\n'), out, remap)
                begin = find_delim_line(mm, DELIM_BEGIN,
                                         rec_end + len(DELIM_END))
        finally:
            mm.close()
    return out


def _model_is_held(model: str) -> bool:
    """Does the converted NIF of this AUTHORED model path hold a keyframed body (physics bit 1)?"""
    if not model:
        return False
    key = model.replace('\\\\', '/').replace('\\', '/').lower().lstrip('/')
    return bool(get_mesh_physics_flags(current_namespace() + '/' + key) & 2)


def _agreed(sigs) -> str:
    """The ONE signature every entry names, or '' when any is unknown or they differ."""
    found = set(sigs)
    return found.pop() if len(found) == 1 else ''


class CrossRefGraph:
    """Builds FormID->EditorID and EditorID->ScriptName lookup tables."""

    def __init__(self):
        """Empty tables, filled by load_from_export and build_script_indexes."""
        self._init_records()
        self._init_scripts()
        self._init_tables()

    def _init_records(self):
        """Tables about records: names, bases, scripts, cells and models."""
        self.formid_to_edid: dict[str, str] = {}
        self.edid_to_formid: dict[str, str] = {}
        #: Source worldspace EDID -> converted EDID; see core/worldspace_names.py.
        self.worldspace_renames: dict[str, str] = renames_for()
        #: Record FormID -> SCRI FormID.
        self.record_scri: dict[str, str] = {}
        self.listed_function = ''
        #: Record FormID -> record signature.
        self.record_type: dict[str, str] = {}
        #: Record FormID -> Model.MODL as authored, so the converter can ask the converted mesh about its physics.
        self.record_model: dict[str, str] = {}
        #: (sizes of the tables it was made from, sorted CELL EditorIDs) of `_cell_names`.
        self.cell_names: tuple = (None, [])
        #: CELL FormID -> (is_interior, parent WRLD FormID, grid X, grid Y), for get_cell_family's exteriors.
        self.cell_geom: dict[str, tuple] = {}
        #: BOOK records with an ENAM: written as SCRL, so `Book` would not bind.
        self.enchanted_books: set[str] = set()
        #: Placed ref FormID -> base record FormID (NAME).
        self.record_base: dict[str, str] = {}
        #: How many masters the plugin has: a FormID whose index is below it is a master's.
        self.master_count: int = 0
        #: Base FormID (upper) -> its ONE placed ref FormID; inverted lazily by unique_placed_ref().
        self._base_to_unique_ref: 'dict[str, str] | None' = None
        #: Placed ref FormID -> its ENABLE PARENT's FormID (XESP), what `getParentRef` returns.
        self.record_parent: dict[str, str] = {}
        self.quest_edids: set[str] = set()
        #: Lowercased EditorIDs of quests whose stages may be set again (TES4 Allow Repeated Stages).
        self.repeat_stage_quests: set[str] = set()
        #: Lowercased quest EditorID -> the stage indices that have a stage fragment.
        self.fragment_stages: dict[str, set] = {}
        #: Lowercased quest EditorID -> the stages whose fragment waits for a line it says (spoken_stage).
        self.saying_stages: dict[str, set] = {}
        #: FormIDs of scripts attached to a DOOR flagged Oblivion Gate.
        self.gate_scripts: set[str] = set()
        #: The scripts of activators that are Fallout radios.
        self.radio_scripts: set[str] = set()
        self.npc_formids: set[str] = set()

    def _init_scripts(self):
        """Tables read off script source: variables, cross-script writes and reads."""
        self.script_formid_to_edid: dict[str, str] = {}
        self.script_formid_to_type: dict[str, int] = {}
        #: (script EditorID, variable), lowercase, that ANOTHER script assigns (`set Owner.var to X`).
        self.remote_writes: set[tuple[str, str]] = set()
        #: (script, variable) pairs another script adds to: the owner carries an add helper for each.
        self.remote_adds: set[tuple[str, str]] = set()
        #: Of those, the counters GameMode blocks of two or more scripts add to (settled like one Oblivion frame).
        self.frame_counters: set[tuple[str, str]] = set()
        #: Variable names assigned through an owner no script could be found for; these veto by name.
        self.remote_write_names: set[str] = set()
        #: Lowercased Papyrus names of this plugin's own scripts (a master's compiled copy may predate a helper).
        self.own_scripts: set[str] = set()
        #: (script, var) lowercase: a `ref` variable only ever assigned or compared as an integer.
        self.ref_as_int: set[tuple[str, str]] = set()
        #: (script, var) lowercase: a `ref` variable assigned a BASE record, possibly by another script; declared Form.
        self.ref_as_base_form: set[tuple[str, str]] = set()
        #: Script lowercase -> its ref-typed variable names (build_ref_as_int_map).
        self.script_ref_vars: dict[str, set[str]] = {}
        #: Script lowercase -> {variable lowercase: declared type}.
        self.script_all_vars: dict[str, dict[str, str]] = {}
        #: Script lowercase -> ref variables it calls an Actor-only method on: the only ones a writer may cast `as Actor`.
        self.script_actor_vars: dict[str, set[str]] = {}

    def _init_tables(self):
        """Tables about magic, globals, packages and movement."""
        #: MGEF EditorIDs (lower) with a model, which is what PlayMagicEffectVisuals plays.
        self.mgef_models: set[str] = set()
        #: MESG EditorIDs (lower) that tell the player to press the VATS key.
        self.vats_messages: set[str] = set()
        #: SPEL EditorID (lower) -> [(effect code, actor value int), ...], for IsSpellTarget.
        self.spell_effects: dict[str, list[tuple[str, int]]] = {}
        #: GLOB EditorID (lower) -> TES4 FNAM type char; a float global read needs no `as Int`.
        self.global_types: dict[str, str] = {}
        #: GLOB EditorID (lower) -> FLTV as authored (TimeScale-tuned real-seconds idioms read it).
        self.global_values: dict[str, float] = {}
        #: PACK FormID -> PKDT.Type, so GetCurrentAIPackage comparisons become a test over the actor's packages.
        self.pack_type: dict[str, int] = {}
        #: PACK FormIDs flagged Once Per Day.
        self.once_per_day_packs: set[str] = set()
        #: PACK FormID -> the PKDT flags that hold its actor (held_package.HOLDS).
        self.holding_packs: dict[str, int] = {}
        #: NPC_/CREA FormID -> [PACK FormID, ...] in AIPackage[n] order.
        self.actor_packages: dict[str, list] = {}
        self.dead_bases: set[str] = set()
        #: NPC_/CREA FormID -> authored DATA.Speed attribute.
        self.actor_speed: dict[str, int] = {}
        #: Walk-speed GMST (lower EditorID) -> value, for the TES4 speed formula.
        self.move_gmsts: dict[str, float] = {}
        #: The GREETING lines' speakers by quest (dialogue.scripted_greetings.GreetingIndex), set by each graph builder.
        self.greetings = None
        #: Script EditorID (lower) -> topics it says and waits on (awaited_lines.awaited_lines), set by the pipeline.
        self.awaited_lines: dict[str, set] = {}
        #: The highest Aggression that never starts a fight in the source game, set by the pipeline.
        self.calm_aggression = 5
        #: PACK FormID -> {(script EditorID, variable)} its conditions read (evp_window.package_tests).
        self.package_tests: dict[str, set] = {}
        #: (script, variable) -> {(carrier ref EditorID, reader script)} whose GameMode reads it (poll_wake.watched_reads).
        self.watched_reads: dict[tuple, set] = {}
        #: (placed reference, variable) its own GameMode names -> the quest scripts whose GameMode sets it (stand_aside).
        self.contested_writes: dict[tuple, set] = {}

    def load_from_export(self, export_dir: str, workers: int = None):
        """Load cross-reference data from all export .txt files.

        An OVERRIDE plugin's own export holds only the records it authors, so
        every EditorID it merely *references* — the GLOBs, quests and refs that
        live in its masters — is absent.  Unresolvable names fall through
        `_convert_ref` as bare identifiers with no property declared, which the
        compiler rejects ("undefined identifier `SetGewitter`").  So the
        masters' exports are scanned too, TRANSITIVELY and MASTERS FIRST: the
        merge is last-wins, and a plugin that overrides a master's record must
        be the version this graph reports.

        The scan is pure-Python line matching over ~2 GB of text, so files are
        split into byte ranges (record-boundary aligned, same contract as
        text_reader.parse_file_range) and scanned across a process pool.
        """
        if not os.path.isdir(export_dir):
            return

        jobs = []
        dirs, self.worldspace_renames = _scan_chain(export_dir)
        self.master_count = len(masters_from_export_header(export_dir))
        for d, remap in zip(dirs, _index_remaps(export_dir, dirs)):
            if remap == {}:
                continue
            for fname in sorted(os.listdir(d)):
                if not fname.endswith('.txt'):
                    continue
                sig = fname[:-4]
                if sig in _SCAN_SKIP_SIGS:
                    continue
                fpath = os.path.join(d, fname)
                try:
                    size = os.path.getsize(fpath)
                except OSError:
                    continue
                for start in range(0, size, _SCAN_CHUNK_BYTES):
                    jobs.append((fpath, sig, start,
                                 min(start + _SCAN_CHUNK_BYTES, size), remap))

        if workers is None:
            workers = worker_count()
        workers = min(workers, max(1, len(jobs)))
        if workers <= 1 or len(jobs) <= 2:
            results = map(_scan_range, jobs)
            for out in results:
                self._merge_scan(out)
        else:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=workers) as ex:
                # map preserves job order -> same last-wins merge semantics
                # as the old serial whole-file scan.
                for out in ex.map(_scan_range, jobs):
                    self._merge_scan(out)

    def _merge_scan(self, out: dict):
        """Fold one scan-range result (see _scan_range) into this graph; base FormIDs are interned (one string each).

        See: docs/commentary/performance.md#script-worker-memory
        """
        self.formid_to_edid.update(out['formid_to_edid'])
        self.edid_to_formid.update(out['edid_to_formid'])
        self.script_formid_to_edid.update(out['script_formid_to_edid'])
        self.script_formid_to_type.update(out['script_formid_to_type'])
        self.record_scri.update(out['record_scri'])
        self.record_base.update((ref, sys.intern(base)) for ref, base in out['record_base'].items())
        self.record_parent.update(out['record_parent'])
        self.record_type.update(out['record_type'])
        self.record_model.update(out['record_model'])
        self.cell_geom.update(out['cell_geom'])
        self.enchanted_books.update(out['enchanted_books'])
        self.quest_edids.update(out['quest_edids'])
        self.repeat_stage_quests.update(out['repeat_stage_quests'])
        self.fragment_stages.update(out['fragment_stages'])
        self.saying_stages.update(out['saying_stages'])
        self.gate_scripts.update(out['gate_scripts'])
        self.radio_scripts.update(out['radio_scripts'])
        self.vats_messages.update(out['vats_messages'])
        self.npc_formids.update(out['npc_formids'])
        self.mgef_models.update(out['mgef_models'])
        self.spell_effects.update(out['spell_effects'])
        self.global_types.update(out['global_types'])
        self.global_values.update(out['global_values'])
        self.pack_type.update(out['pack_type'])
        self.once_per_day_packs.update(out['once_per_day_packs'])
        self.holding_packs.update(out['holding_packs'])
        self.actor_packages.update(out['actor_packages'])
        self.dead_bases |= out['dead_bases']
        self.actor_speed.update(out['actor_speed'])
        self.move_gmsts.update(out['move_gmsts'])

    def get_extends_class(self, script_formid: str) -> str:
        """The Papyrus extends class for a script.

        For a type-0 script the base must be one EVERY attaching record
        can bind, since Papyrus refuses a script whose declared base
        does not match the form.  A script attached ONLY to the player's
        base NPC_ extends the alias type instead, because the importer
        rehosts it on a quest's PlayerRef alias.

        See: docs/commentary/script_convert.md#player-base-script-needs-quest-alias
        """
        schr_type = self.script_formid_to_type.get(script_formid, 0)

        if schr_type == 1:
            return 'Quest'
        if schr_type == 256:
            return 'ActiveMagicEffect'

        attached = self.attached_records(script_formid)
        sigs = self.attached_signatures(script_formid)
        if 'QUST' in sigs:
            return 'Quest'

        if attached and all(self._is_player_base(f) for f in attached):
            return PLAYER_ALIAS_EXTENDS

        if sigs & {'NPC_', 'CREA'} and not (sigs - {'NPC_', 'CREA'}):
            return 'Actor'

        return 'ObjectReference'

    def attached_records(self, script_formid: str) -> list:
        """Every record whose SCRI names `script_formid`; the index is built on first use."""
        index = getattr(self, '_attached_index', None)
        if index is None:
            index = {}
            for rec_fid, scri_fid in self.record_scri.items():
                index.setdefault(scri_fid, []).append(rec_fid)
            self._attached_index = index
        return index.get(script_formid, [])

    def attached_signatures(self, script_formid: str) -> set:
        """Record signatures of every record the script is attached to."""
        return {self.record_type.get(rec_fid, '')
                for rec_fid in self.attached_records(script_formid)}

    @staticmethod
    def _is_player_base(rec_fid: str) -> bool:
        """True for the player's base NPC_ record (TES4 FormID 0x00000007)."""
        try:
            return (int(rec_fid, 16) & 0x00FFFFFF) == 0x07
        except (TypeError, ValueError):
            return False

    # TES4 magic-school enum -> the EFSH each school's enchantment glow uses.
    # Fallback for MGEFs with neither an EffectShader nor an EnchantEffect
    # (bound armor, summons): the school glow is what Oblivion shows on the
    # enchant anyway, and every one of these EditorIDs exists in Oblivion.esm.
    def is_quest_ref(self, name: str) -> bool:
        """Check if a name refers to a known quest."""
        return name.lower() in self.quest_edids

    def unique_placed_ref(self, base_fid: str) -> str:
        """The ONE placed reference of a base record, or '' when there is none
        or more than one.

        Oblivion resolves a unique actor's base EditorID to its placed
        instance, so a script property that names an NPC_/CREA base means the
        ACHR/ACRE — Skyrim's VM refuses the base into a reference-typed
        property and it reads None (see constants.wants_placed_reference).
        Ambiguity binds to nothing new: with several placements the base is
        returned unchanged by the caller, exactly as before this existed.
        """
        if self._base_to_unique_ref is None:
            first: dict[str, str] = {}
            dup: set[str] = set()
            for ref_fid, b in self.record_base.items():
                key = (b or '').upper()
                if not key:
                    continue
                if key in first:
                    dup.add(key)
                else:
                    first[key] = ref_fid
            self._base_to_unique_ref = {k: v for k, v in first.items()
                                        if k not in dup}
        return self._base_to_unique_ref.get((base_fid or '').upper(), '')

    def is_gate_script(self, script_edid: str) -> bool:
        """Whether the script named `script_edid` sits on a door flagged Oblivion Gate."""
        low = (script_edid or '').lower()
        return any(self.script_formid_to_edid.get(fid, '').lower() == low for fid in self.gate_scripts)

    def get_quest_script_type(self, quest_name: str) -> str:
        """Get the Papyrus script class name for a quest, e.g. 'TES4_MyQuestScript'.
        Returns 'Quest' if no attached script is found."""
        low = quest_name.lower()
        fid = self.edid_to_formid.get(low, '')
        if not fid:
            return 'Quest'
        scri_fid = self.record_scri.get(fid, '')
        if not scri_fid:
            return 'Quest'
        script_edid = self.script_formid_to_edid.get(scri_fid, '')
        if not script_edid:
            return 'Quest'
        return papyrus_script_name(script_edid)

    def settling_script(self, quest_name: str) -> str:
        """The quest's own script, which tracks its stage fragment; else ''.

        See: docs/commentary/script_convert.md#a-stage-fragment-runs-before-its-poll
        """
        script = self.get_quest_script_type(quest_name)
        return script if script.lower() in self.own_scripts else ''

    def fragment_stages_of(self, script: str) -> list:
        """Stages with a fragment, of every quest settled by `script`."""
        return sorted({stage for quest, stages in self.fragment_stages.items()
                       if self.settling_script(quest) == script for stage in stages})

    def get_cell_family(self, cell_name: str) -> list:
        """CELL EditorIDs that TES4 `GetInCell <cell_name>` matches.

        TES4 matches GetInCell by EditorID PREFIX, not by identity, so
        `GetInCell Chorrol` is true in all 86 cells whose EditorID starts with
        "Chorrol" (ChorrolCastle, ChorrolMagesGuild, ...).  Oblivion leans on
        this hard: 62 CELL records exist purely as the named anchor for a
        family and hold no refs at all, several saying so outright
        (`FULL=Dummy cell for GetInCell`).  Those anchors are cells the player
        can never stand in, so translating the call as a single equality
        against the named cell yields a condition that is permanently false.

        Returns the matching EditorIDs (original case), the exact-name match
        first so a single-cell result keeps its identity.  Empty if unknown.
        """
        low, names, out = cell_name.lower(), self._cell_names(), []
        for at in range(bisect_left(names, low), len(names)):
            if not names[at].startswith(low):
                break
            out.append(self.formid_to_edid.get(self.edid_to_formid[names[at]], ''))
        out = [e for e in out if e]
        out.sort(key=lambda e: (e.lower() != low, e.lower()))
        return out

    def _cell_names(self) -> list:
        """Every CELL's lowercased EditorID, sorted; made again when the graph has taken in more records."""
        size = len(self.edid_to_formid), len(self.record_type)
        if self.cell_names[0] != size:
            self.cell_names = size, sorted(low for low, fid in self.edid_to_formid.items()
                                           if self.record_type.get(fid) == 'CELL')
        return self.cell_names[1]

    def split_cell_family(self, cell_name: str) -> tuple:
        """get_cell_family split into (interior EditorIDs, exterior grid keys).

        A Papyrus `Cell` property only ever binds to an INTERIOR cell. Every
        vanilla Skyrim script bears this out -- all 43 of its Cell properties
        name interiors (HelgenKeep, Jorrvaskr, MarkarthAbandonedHouse, ...) and
        not one names an exterior. Declaring a property for an exterior grid
        cell produces, at runtime,

            Property <X> ... cannot be bound because (<fid>) is not the right
            type

        and the property reads None thereafter. That was 773 of the binding
        failures in one session, all of them exterior cells, while the
        interiors of the very same families bound fine (MS08BoatScript: 44
        interior OK, 41 exterior failed, no exceptions).

        Exteriors are still part of the TES4 prefix match, so dropping them
        would quietly narrow the test. They are returned as
        (worldspace EditorID, x, y) grid keys instead, which the emitted helper
        compares against the ref's own worldspace and grid position -- an exact
        equivalent that needs no property binding.
        """
        interior, exterior = [], []
        for edid in self.get_cell_family(cell_name):
            fid = self.edid_to_formid.get(edid.lower(), '')
            geom = self.cell_geom.get(fid)
            if geom is None:
                # No geometry recorded: treat as interior, which is the
                # behaviour before this split and still binds when correct.
                interior.append(edid)
                continue
            is_int, wrld_fid, x, y = geom
            if is_int:
                interior.append(edid)
                continue
            wrld_edid = converted_worldspace_edid(
                self.formid_to_edid.get(wrld_fid, ''), self.worldspace_renames)
            if x is None or y is None:
                # An exterior with no XCLC is the worldspace's own persistent
                # "dummy cell". It holds no grid square, so the faithful test is
                # membership of the WORLDSPACE itself -- and it still cannot
                # back a Cell property, so it must not fall through to one.
                if wrld_edid:
                    exterior.append((wrld_edid, None, None))
                continue
            exterior.append((wrld_edid, x, y))
        return interior, exterior

    def get_script_owner_packages_of_type(self, script_edid: str,
                                          pkg_type: int) -> list:
        """Same as get_actor_packages_of_type for a BARE (self) call.

        A bare `GetCurrentAIPackage` runs on whatever actor the script is
        attached to, so the owner is found by walking SCRI back to the
        NPC_/CREA that names this script.  When the script is attached to more
        than one actor the union is returned: the test must be true whenever
        ANY of them is running a package of that type, and the disjunction the
        caller emits is exactly that.
        """
        out = []
        for actor_fid in self.script_owner_actors(script_edid):
            for pack_fid in self.actor_packages.get(actor_fid, ()):
                if self.pack_type.get(pack_fid) != pkg_type:
                    continue
                edid = self.formid_to_edid.get(pack_fid, '')
                if edid and edid not in out:
                    out.append(edid)
        return out

    def script_owner_actors(self, script_edid: str) -> list:
        """FormIDs of the records whose SCRI names the script `script_edid`."""
        want = script_edid.lower()
        script_fid = next((fid for fid, edid in self.script_formid_to_edid.items()
                           if edid.lower() == want), '')
        return [fid for fid, scri in self.record_scri.items()
                if script_fid and scri == script_fid]

    def owner_starts_dead(self, script_edid: str) -> bool:
        """True when an actor authored without health, a body, carries the script."""
        return not self.dead_bases.isdisjoint(self.script_owner_actors(script_edid))

    def actor_formid(self, name: str) -> str:
        """The FormID `name` names, following a placed reference to its base."""
        fid = self.edid_to_formid.get(name.lower(), '')
        return self.record_base.get(fid, fid)

    def walk_speed_formula(self, actor_fids) -> tuple | None:
        """(authored Speed, walk min, walk max) shared by every actor, else None.

        See: docs/commentary/script_convert.md#speed-write-becomes-speedmult
        """
        forms = {(self.actor_speed.get(f), self.record_type.get(f)) for f in actor_fids}
        if len(forms) != 1:
            return None
        speed, sig = forms.pop()
        kind = 'creature' if sig == 'CREA' else 'char'
        low, high = (self.move_gmsts.get(f'fmove{kind}walk{end}') for end in ('min', 'max'))
        if speed is None or low is None or high is None:
            return None
        return speed, low, high

    def get_actor_packages_of_type(self, actor_name: str, pkg_type: int) -> list:
        """PACK EditorIDs of `actor_name`'s own packages whose PKDT.Type matches.

        TES4 `GetCurrentAIPackage` returns the running package's TYPE code;
        Skyrim's `Actor.GetCurrentPackage()` returns the Package form and
        neither vanilla `Package.psc` nor SKSE exposes its type, so the numeric
        comparison has no direct equivalent.  It is reconstructed instead: the
        set of packages an actor can be running is fixed at conversion time by
        its own AIPackage list, so `x.GetCurrentAIPackage == 5` becomes an
        equality against each of x's Wander packages, OR'd together.

        Scoping to the actor's OWN list is what makes this tractable — the
        plugin has 1,820 Wander packages overall but the affected actors carry
        between one and three apiece.

        `actor_name` may name the base NPC_/CREA or a placed ACHR/ACRE, which
        is followed through NAME.  Returns [] when the actor or its packages
        are unknown, which keeps the caller on the old no-op path.
        """
        fid = self.edid_to_formid.get(actor_name.lower(), '')
        if not fid:
            return []
        if fid not in self.actor_packages:
            base = self.record_base.get(fid, '')
            if base:
                fid = base
        out = []
        for pack_fid in self.actor_packages.get(fid, ()):
            if self.pack_type.get(pack_fid) != pkg_type:
                continue
            edid = self.formid_to_edid.get(pack_fid, '')
            if edid:
                out.append(edid)
        return out

    def get_base_signature(self, name: str) -> str:
        """Record signature a name ultimately refers to ('ACTI', 'NPC_', ...).

        For a placed reference (REFR/ACHR/ACRE) this follows the NAME chain to
        the BASE record, so `CGPrisonSecretWallRef` reports 'ACTI' (its base
        `prisonSecretWall01`) rather than 'REFR'. Returns '' when unknown.

        Callers use this to tell an ANIMATED OBJECT from an ACTOR, which decide
        completely different animation APIs — see PlayGroup in converter.py.
        """
        fid = self.edid_to_formid.get(name.lower(), '')
        if not fid:
            return ''
        base_fid = self.record_base.get(fid, '')
        if base_fid:
            return self.record_type.get(base_fid, '')
        return self.record_type.get(fid, '')

    def needs_havok_release(self, name: str) -> bool:
        """True if *name*'s mesh ships bodies HELD until a script releases them.

        The converted NIF carries KEYFRAMED bodies that kept a non-zero mass —
        `physics_flags_from_data` bit 1 — which `_convert_collision` writes for
        breakaway pieces and constrained trap islands only.  Those are exactly
        the objects whose `playgroup` must be followed by
        SetMotionType(Motion_Dynamic); every other animated object converts to
        a mass-0 keyframed body that cannot fall no matter what the script does.

        Resolves through a placed reference to its base record, like
        get_base_signature, so `CTrapLogs01Ref.playgroup` works.
        """
        fid = self.edid_to_formid.get(name.lower(), '')
        if not fid:
            return False
        return _model_is_held(
            self.record_model.get(self.record_base.get(fid, '') or fid, ''))

    def script_owner_needs_havok_release(self, script_edid: str) -> bool:
        """needs_havok_release for a BARE (self) `playgroup`.

        A bare call runs on whatever record the script is attached to, so walk
        SCRI back to the owners.  True if ANY owner's mesh is held — a script
        shared between a held trap and something else still has to release the
        trap, and the release is inert on anything that is not held.
        """
        want = (script_edid or '').lower()
        if not want:
            return False
        script_fid = ''
        for fid, edid in self.script_formid_to_edid.items():
            if edid.lower() == want:
                script_fid = fid
                break
        if not script_fid:
            return False
        return any(_model_is_held(self.record_model.get(rec_fid, ''))
                   for rec_fid, scri in self.record_scri.items()
                   if scri == script_fid)

    def placed_refs(self, base_fid: str) -> list:
        """Every placed reference of a base record; the index is built on first use."""
        index = getattr(self, '_placed_index', None)
        if index is None:
            index = {}
            for ref_fid, base in self.record_base.items():
                index.setdefault(base, []).append(ref_fid)
            self._placed_index = index
        return index.get(base_fid, [])

    def script_self_signature(self, script_edid: str) -> str:
        """Signature every record carrying the script shares (its `getSelf`), or ''."""
        return _agreed(self.record_type.get(fid, '')
                       for fid in self.script_owner_actors(script_edid))

    def script_parent_signature(self, script_edid: str) -> str:
        """Base signature `getParentRef` resolves to in this script, or '' unless proven.

        Proven means every record carrying the script is placed, every
        placement names an enable parent (XESP), and every parent's base
        record has the same signature.  A placement with no parent, or two
        that disagree, proves nothing.
        See: docs/commentary/script_convert.md#playgroup-variable-target
        """
        sigs = []
        for owner in self.script_owner_actors(script_edid):
            refs = self.placed_refs(owner)
            if not refs:
                return ''
            sigs += [self.record_type.get(self.record_base.get(
                self.record_parent.get(ref, ''), ''), '') for ref in refs]
        return _agreed(sigs)

    def get_record_script_type(self, name: str) -> str:
        """Get the Papyrus script class name for any record with an attached script.
        For placed references (ACHR/ACRE/REFR), follows the NAME chain to the
        base record to find the attached script.
        Returns '' if the record has no attached script."""
        low = name.lower()
        # `player`/`playerref` is a converter KEYWORD emitted as
        # `Game.GetPlayer()`, never a bound property — so it must never take a
        # script type, even though the player's base NPC_ has EditorID "Player"
        # and CAN carry a SCRI (Nehrim's GlobalplayerScript).  Typing it made
        # every caller declare `TES4_GlobalplayerScript Property Player`, which
        # then failed to convert to ObjectReference at each use.
        if low in ('player', 'playerref'):
            return ''
        fid = self.edid_to_formid.get(low, '')
        if not fid:
            return ''
        holder = fid if self.record_scri.get(fid) else self.record_base.get(fid, '')
        scri_fid = self.record_scri.get(holder, '')
        if not scri_fid or self.record_type.get(holder) in UNSCRIPTED_SIGNATURES:
            return ''
        script_edid = self.script_formid_to_edid.get(scri_fid, '')
        if not script_edid:
            return ''
        return papyrus_script_name(script_edid)

    def build_ref_as_int_map(self, scpt_path: str):
        """Scan all SCPT SCTX sources to find ref variables used only as integers.

        TES4 'ref' type can hold both references and integers.  When a ref
        variable is only ever assigned/compared with numeric literals across
        ALL scripts that touch it, it should be typed Int in Papyrus.

        The masters' SCPT sources are scanned alongside the plugin's own, for
        the same reason load_from_export scans their records: an override
        plugin's script reaching into a MASTER's script variable
        (`SomeMasterQuest.someVar`) can only be typed if that script's
        declarations are known here.  Masters first — a plugin that overrides a
        master's SCPT must be the source that wins.
        """
        export_dir = os.path.dirname(scpt_path)
        records = []
        for d in _export_dirs_with_masters(export_dir):
            p = os.path.join(d, os.path.basename(scpt_path))
            if os.path.isfile(p):
                records.extend(parse_export_file(p))

        # Phase A: collect variable declarations per script
        _decl_re = re.compile(r'^\s*ref\s+(\w+)', re.IGNORECASE)
        _all_decl_re = re.compile(r'^\s*(short|long|int|float|ref)\s+(\w+)',
                                  re.IGNORECASE)
        script_ref_vars: dict[str, set[str]] = {}
        script_all_vars: dict[str, dict[str, str]] = {}
        script_actor_vars: dict[str, set[str]] = {}
        script_sources: dict[str, str] = {}
        _actor_only = sorted(ACTOR_ONLY_FUNCTIONS - OBJREF_SHARED_FUNCTIONS)
        _actor_call_re = re.compile(
            r'(\w+)\s*\.\s*(?:' +
            '|'.join(re.escape(f) for f in _actor_only) +
            r')(?:\s|$|\()', re.IGNORECASE)

        for rec in records:
            edid = rec.get('EditorID', '')
            sctx = rec.get('SCTX', '')
            if not edid or not sctx:
                continue
            scn_low = edid.lower()
            script_sources[scn_low] = sctx
            ref_vars = set()
            all_vars: dict[str, str] = {}
            for line in sctx.split('\n'):
                stripped = line.strip()
                m = _decl_re.match(stripped)
                if m:
                    ref_vars.add(m.group(1).lower())
                am = _all_decl_re.match(stripped)
                if am:
                    vtype = am.group(1).lower()
                    vname = am.group(2).lower()
                    all_vars[vname] = TYPE_MAP.get(vtype, 'Int')
            if ref_vars:
                script_ref_vars[scn_low] = ref_vars
                # COMMENTS ARE NOT USES.  DAHermaeusScript's only
                # `target.GetDead` sits behind a `;`, and counting it declared
                # `Actor Property target` on a variable the script never uses
                # as one -- every cross-script write into it then needed a
                # downcast that the owning script's real type does not want.
                actor_used = {m.group(1).lower()
                              for m in _actor_call_re.finditer(
                                  _strip_comments(sctx))}
                actor_used &= ref_vars
                if actor_used:
                    script_actor_vars[scn_low] = actor_used
            if all_vars:
                script_all_vars[scn_low] = all_vars

        # Persist for cross-script type lookups
        self.script_ref_vars = script_ref_vars
        self.script_all_vars = script_all_vars
        self.script_actor_vars = script_actor_vars

        if not script_ref_vars:
            return

        # Phase B: scan ALL scripts for usage of ref vars
        _set_re = re.compile(
            r'\bset\s+(?:(\w+)\.)?(\w+)\s+to\s+(.+)',
            re.IGNORECASE
        )
        # (script_lower, var_lower) -> {'zero', 'int', 'ref'}
        usage: dict[tuple[str, str], set[str]] = {}
        # dest_var -> {source_vars}: `set A.x to y` where y is another variable
        # rather than a record name. Used to propagate 'baseform' along
        # variable-to-variable copies (see Phase C).
        ref_flow: dict[tuple[str, str], set[tuple[str, str]]] = {}

        for scn_low, sctx in script_sources.items():
            for raw_line in sctx.split('\n'):
                line = raw_line.strip()
                if not line or line.startswith(';'):
                    continue

                # Detect ref usage: var.method() patterns on local ref variables
                if scn_low in script_ref_vars:
                    for ref_var in script_ref_vars[scn_low]:
                        if re.search(r'\b' + re.escape(ref_var) + r'\.\w+',
                                     line, re.IGNORECASE):
                            key = (scn_low, ref_var)
                            if key not in usage:
                                usage[key] = set()
                            usage[key].add('ref')

                # Check 'set [obj.]var to value' patterns
                sm = _set_re.match(line)
                if sm:
                    target_obj = (sm.group(1) or '').lower()
                    var_name = sm.group(2).lower()
                    value = sm.group(3).strip()
                    # Strip TES4 inline comments ("; comment text")
                    semi_idx = value.find(';')
                    if semi_idx >= 0:
                        value = value[:semi_idx].strip()
                    if target_obj:
                        owner = target_obj
                    else:
                        owner = scn_low
                    # Resolve owner to its script name
                    owner_script = None
                    if owner in script_ref_vars and var_name in script_ref_vars[owner]:
                        owner_script = owner
                    elif owner != scn_low:
                        base_fid = self.edid_to_formid.get(owner, '')
                        if base_fid:
                            scri_fid = self.record_scri.get(base_fid, '')
                            if scri_fid:
                                se = self.script_formid_to_edid.get(scri_fid, '')
                                if se:
                                    se_low = se.lower()
                                    if se_low in script_ref_vars and var_name in script_ref_vars[se_low]:
                                        owner_script = se_low

                    if owner_script:
                        key = (owner_script, var_name)
                        if key not in usage:
                            usage[key] = set()
                        if re.match(r'^-?\d+(\.\d+)?$', value):
                            if value.strip() == '0':
                                usage[key].add('zero')
                            else:
                                usage[key].add('int')
                        else:
                            usage[key].add('ref')
                            # A BASE record assigned here (not a placed ref):
                            # ObjectReference cannot hold it. TES4 lets a form
                            # name be quoted (`Set X to "0probeUbent"`), so
                            # strip quotes before the EditorID lookup.
                            value = value.strip('"')
                            if re.match(r'^\w+$', value):
                                v_fid = self.edid_to_formid.get(
                                    value.lower(), '')
                                v_rtype = (self.record_type.get(v_fid, '')
                                           if v_fid else '')
                                if v_rtype and v_rtype not in PLACED_REF_SIGS:
                                    usage[key].add('baseform')
                                elif not v_fid:
                                    # Not a record name -- it is another
                                    # variable. Remember the edge so a base
                                    # form reaching THAT variable propagates
                                    # here too (moXscrXtrapXwritedynamicdata
                                    # fills local XLOCALXProbeIDA* with probe
                                    # MISCs, then copies them into
                                    # memorystorage.XCURRENTprobeID).
                                    ref_flow.setdefault(key, set()).add(
                                        (scn_low, value.lower()))
                            else:
                                # `A.x = B.y` -- a QUALIFIED source. Resolve
                                # B to its script so the edge still links the
                                # two variables (XcurrentTRAPeffect is fed
                                # from the same script's XSpellIDA*).
                                qm = re.match(r'^(\w+)\.(\w+)$', value)
                                if qm:
                                    src_owner = qm.group(1).lower()
                                    src_var = qm.group(2).lower()
                                    src_script = None
                                    if (src_owner in script_ref_vars
                                            and src_var
                                            in script_ref_vars[src_owner]):
                                        src_script = src_owner
                                    else:
                                        s_fid = self.edid_to_formid.get(
                                            src_owner, '')
                                        s_scri = (self.record_scri.get(
                                            s_fid, '') if s_fid else '')
                                        s_ed = (self.script_formid_to_edid
                                                .get(s_scri, '')
                                                if s_scri else '')
                                        if s_ed:
                                            src_script = s_ed.lower()
                                    if src_script:
                                        ref_flow.setdefault(key, set()).add(
                                            (src_script, src_var))

        # Phase C: ref vars with ONLY non-zero integer usage -> retype to Int
        for (script_low, var_low), types in usage.items():
            if 'ref' not in types and 'int' in types:
                self.ref_as_int.add((script_low, var_low))
            elif 'baseform' in types:
                self.ref_as_base_form.add((script_low, var_low))
        # Propagate 'holds a base form' along variable-to-variable copies until
        # it stops spreading. A local that received a base record makes every
        # variable it is copied into a base-form holder too, however many hops
        # away and across script boundaries.
        changed = True
        while changed:
            changed = False
            for dest, sources in ref_flow.items():
                if dest in self.ref_as_base_form:
                    continue
                if any(s in self.ref_as_base_form for s in sources):
                    self.ref_as_base_form.add(dest)
                    changed = True

    def build_script_indexes(self, export_dir: str) -> None:
        """Every index read off script SOURCE, the masters' too; the one entry both graph builders call.

        A plugin with no scripts of its own needs them as much: its quests write its masters' variables.
        See: docs/commentary/script_convert.md#plugin-without-scripts
        """
        scpt_path = os.path.join(export_dir, 'SCPT.txt')
        self.build_ref_as_int_map(scpt_path)
        texts = _script_texts(export_dir)
        adopt_ref_scripts(self, texts, [pair for text in texts for pair in _REMOTE_WRITE_RE.findall(text)])
        self.listed_function = listed_function(export_dir, self.script_formid_to_edid)
        self.index_remote_writes(texts)
        own = _own_script_edids(scpt_path)
        self.own_scripts = {papyrus_script_name(edid).lower() for edid in own}
        self.index_remote_adds(texts, own)

    def index_remote_writes(self, texts) -> None:
        """Record every `set Owner.var to X` in `texts` against the script that OWNS var.

        The owner is a script, a quest or object carrying one, or a placed
        reference whose base carries one.  An owner that resolves to no script
        vetoes the variable NAME instead: a write the scan cannot place must
        never read as "nobody else assigns this".
        See: docs/commentary/script_convert.md#playgroup-variable-target
        """
        known = {e.lower() for e in self.script_formid_to_edid.values()}
        for text in texts:
            for owner, var in _REMOTE_WRITE_RE.findall(text):
                scripts = self._scripts_of(owner, known)
                self.remote_writes.update((s, var.lower()) for s in scripts)
                if not scripts:
                    self.remote_write_names.add(var.lower())

    def index_remote_adds(self, texts, own: set) -> None:
        """Fill remote_adds and frame_counters from `texts` (see remote_adds.index_adds)."""
        known = {e.lower() for e in self.script_formid_to_edid.values()}
        index_adds(texts, own, lambda owner: self._scripts_of(owner, known), self.remote_adds, self.frame_counters)

    def adds_remotely(self, owner: str, var_name: str) -> bool:
        """Does every script `owner` reaches carry the add helper for this variable?"""
        known = {e.lower() for e in self.script_formid_to_edid.values()}
        scripts = self._scripts_of(owner, known)
        return bool(scripts) and all((s, var_name.lower()) in self.remote_adds for s in scripts)

    def holds(self, owner: str) -> bool:
        """Does every script `owner` reaches carry the TES4Hold / TES4Release pair (it has an add helper)?"""
        known = {e.lower() for e in self.script_formid_to_edid.values()}
        scripts = self._scripts_of(owner, known)
        helped = {script for script, _var in self.remote_adds}
        return bool(scripts) and scripts <= helped

    def _scripts_of(self, name: str, known: set) -> set:
        """Lowercase EditorIDs of the scripts `name` reaches: itself, its SCRI, its base's SCRI."""
        low = name.lower()
        found = {low} & known
        fid = self.edid_to_formid.get(low, '')
        for rec_fid in (fid, self.record_base.get(fid, '')):
            edid = self.script_formid_to_edid.get(
                self.record_scri.get(rec_fid, ''), '')
            if edid:
                found.add(edid.lower())
        return found

    def remotely_assigned(self, script_edid: str, var_name: str) -> bool:
        """Does another script assign this variable, or one indistinguishable from it?"""
        var = var_name.lower()
        return ((script_edid or '').lower(), var) in self.remote_writes \
            or var in self.remote_write_names

    def is_remote_ref_var(self, owner_edid: str, var_name: str) -> bool:
        """Check if a variable on a remote record's script is ref-typed in TES4.

        *owner_edid* is the EditorID of the quest/NPC/object (e.g. 'MQ00').
        *var_name* is the property name (e.g. 'nearOblivionGate').
        Returns True if the remote script declares that variable as 'ref'
        AND it is not a ref-as-int variable (used only as integers).
        """
        var_low = var_name.lower()
        owner_low = owner_edid.lower()
        # Direct script name match
        if owner_low in self.script_ref_vars:
            if var_low in self.script_ref_vars[owner_low]:
                return (owner_low, var_low) not in self.ref_as_int
            return False
        # Resolve owner EditorID -> script name
        fid = self.edid_to_formid.get(owner_low, '')
        if not fid:
            return False
        scri_fid = self.record_scri.get(fid, '')
        if not scri_fid:
            return False
        se = self.script_formid_to_edid.get(scri_fid, '')
        if not se:
            return False
        se_low = se.lower()
        if se_low in self.script_ref_vars:
            if var_low in self.script_ref_vars[se_low]:
                return (se_low, var_low) not in self.ref_as_int
        return False


# ===========================================================================
# Script converter
# ===========================================================================



def _strip_comments(text: str) -> str:
    """TES4 source with `;` comments removed, line structure preserved.

    A scan for uses must not see commented-out code: it is exactly the code
    the author DISABLED, so counting it types variables off statements that
    never run.
    """
    nl = chr(10)
    return nl.join(line.split(';', 1)[0] for line in text.split(nl))


#: `set Owner.var to` / `let Owner.var :=` (and its compound forms) at a statement start.
_REMOTE_WRITE_RE = re.compile(
    r'^[ \t]*(?:set|let)[ \t]+(\w+)[ \t]*\.[ \t]*(\w+)[ \t]*(?:to\b|[-+*/^]?:=)',
    re.I | re.M)


def _own_script_edids(scpt_path: str) -> set:
    """Lowercase EditorIDs of the scripts in one export's SCPT file."""
    if not os.path.isfile(scpt_path):
        return set()
    with open(scpt_path, encoding='utf-8', errors='replace') as handle:
        return {line[9:].strip().lower() for line in handle if line.startswith('EditorID=')}


#: Export fields holding script source: a SCPT's text, INFO's two result halves, a QUST stage log entry's.
_SCRIPT_TEXT_RE = re.compile(
    r'(?:SCTX|ResultScript|ResultScriptEnd|Stage\[\d+\]\.Log\[\d+\]\.ResultScript)=(.*)')


def _script_texts(export_dir: str) -> list:
    """Every SCPT, INFO-result and QUST-stage script of the plugin AND its masters, as source text."""
    texts = []
    for d in _export_dirs_with_masters(export_dir):
        for name in ('SCPT.txt', 'INFO.txt', 'QUST.txt'):
            for line in _export_lines(os.path.join(d, name)):
                m = _SCRIPT_TEXT_RE.match(line)
                if m:
                    texts.append(unescape_value(m.group(1)))
    return texts


def _export_lines(path: str):
    """The lines of one export file; nothing when it is missing or unreadable."""
    if not os.path.isfile(path):
        return
    try:
        with open(path, 'r', encoding='utf-8') as f:
            yield from f
    except (OSError, UnicodeDecodeError):
        return
