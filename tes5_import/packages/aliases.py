"""Quest-package planning: which TES4 packages belong to which quest, and the
reference aliases those packages need.

Why this exists
---------------
In Oblivion a quest package is just a package sitting at the top of an actor's
AI list with a `GetStage MyQuest >= 50` condition.  The actor re-evaluates, the
condition passes, the package wins.

Skyrim has no such thing.  A package that outranks an actor's standing schedule
must be attached to a QUST *reference alias* via ALPC, and its actor/location
targets resolve through alias indices (PTDA type 4 / PLDT type 9) rather than
raw FormIDs.  Vanilla Skyrim.esm carries 4,125 ALPC entries — this is the
normal way quest AI works, not an exotic path.

So for each TES4 package we must answer:
  1. Is it quest-owned?  (Does any condition reference a quest?)
  2. Which quest?        (-> PACK.QNAM, and which quest gets the ALPC)
  3. Which actor runs it? (-> that actor needs an alias on that quest)
  4. Which refs does it name? (-> those need aliases too, e.g. the player)

Quest ownership is inferred from the package's own conditions.  TES4 condition
functions that name a quest:
    58  GetStage            param1 = QUST
    59  GetStageDone        param1 = QUST
    79  GetQuestVariable    param1 = QUST
    * plus GetQuestRunning (56) / GetQuestCompleted (?) forms
This is exactly the gate Oblivion used, so reading it back gives us the same
"this package belongs to this quest" relation the original content author meant.
"""

import re
import struct

from ..base.master_export import records_of
from ..base.text_reader import (get_formid, get_int, get_str, remap_formid,
                          get_formid_index_offset)
from .actor_wiring import authored_packages
from .greet_topic import GreetTopics


def master_records(master_export, *sigs):
    """Yield (own-space FormID, record) for the masters' records of `sigs`.

    A master record's `FormID` FIELD is in the MASTER's index space, so
    `get_formid()` — which applies OUR offset — returns the wrong id for it.
    `load_master_export` already re-keyed the dict into the space THIS plugin
    names the master by, so the KEY is the correct source id; shift it the same
    way get_formid would and every id this module produces stays in one space.
    """
    offset = get_formid_index_offset()
    for key, rec in records_of(master_export, *sigs):
        try:
            yield remap_formid(int(key, 16), offset), rec
        except (TypeError, ValueError):
            continue


def masters_then_own(by_type: dict, master_export, sig: str):
    """Yield the masters' records of `sig`, then the plugin's own."""
    yield from (rec for _key, rec in records_of(master_export, sig))
    yield from by_type.get(sig, [])


# TES4 condition functions whose first parameter is a quest FormID.
QUEST_PARAM_FUNCS = frozenset({
    58,   # GetStage
    59,   # GetStageDone
    79,   # GetQuestVariable
    56,   # GetQuestRunning
})

# TES4 PKDT.Type values whose behaviour targets a specific reference.  These are
# the ones that need alias routing when quest-owned.
REF_TARGET_TYPES = frozenset({0, 1, 2, 7, 8, 9, 11})


#: Every base type with SCRI (xEdit's 21 TES4 types, Fallout's TACT and TERM); a script var may name a REFR of any.
SCRIPTABLE_BASE_SIGS = (
    'ACTI', 'ALCH', 'APPA', 'ARMO', 'BOOK', 'CLOT', 'CONT', 'CREA', 'DOOR',
    'FLOR', 'FURN', 'INGR', 'KEYM', 'LIGH', 'LVLC', 'MISC', 'NPC_', 'QUST',
    'SGST', 'SLGM', 'TACT', 'TERM', 'WEAP',
)


#: `set [Quest.]name to` -- the only way TES4 script code writes a variable.
_SET_TARGET_RE = re.compile(
    r'(?:^|[^A-Za-z0-9_])set\s+(?:[A-Za-z0-9_]+\.)?([A-Za-z0-9_]+)\s+to'
    r'(?:[^A-Za-z0-9_]|$)', re.IGNORECASE)

#: The export escapes newlines and tabs as literal backslash sequences.
_ESCAPED_WS_RE = re.compile(r'\\+[rnt]')


def build_assigned_var_names(by_type: dict, master_export: dict = None) -> set:
    """Lowercased name of every script variable the plugin ever ASSIGNS.

    A variable declared and tested but never written holds its 0 default
    forever, so a `== nonzero` test on it can never pass.

    See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
    """
    names = set()
    sources = list(master_export.values()) if master_export else []
    for sig in ('SCPT', 'QUST', 'INFO'):
        sources.extend(by_type.get(sig, []))
    for rec in sources:
        for key, val in rec.items():
            if not val or (key != 'SCTX' and 'Script' not in key):
                continue
            for m in _SET_TARGET_RE.finditer(_ESCAPED_WS_RE.sub(' ', val)):
                names.add(m.group(1).lower())
    return names


def build_script_var_map(by_type: dict, master_export: dict = None) -> dict:
    """ref_fid -> {var_index: var_name} for every scripted actor/object.

    A TES4 GetScriptVariable condition stores the variable's *script-local
    index* (SLSD) in param2 — the name exists only in the SCPT record.  To turn
    such a condition back into a named Papyrus property we need, for the
    reference the condition tests, the variable table of the script attached to
    that reference's BASE record.

    Chain: condition names a REFR -> the REFR's base NPC_/CREA/ACTI -> its SCRI
    -> the SCPT's Variable[i].Index/.Name.

    `master_export` is the MASTERS' export records and is REQUIRED for a plugin
    with masters: any link in that chain may live in the master (a plugin REFR
    of a master base, or a master script), and a break anywhere leaves the
    condition without a variable NAME, so it emits no CIS2 and can never pass.

    Keys stay LOW-24 on purpose.  The only consumer is
    dialog_conditions.convert_script_var_ctda, which looks up a CTDA's param1
    — a RAW TES4 FormID with no load-order offset applied — so it masks to the
    low 24 bits.  Keying this map on the remapped fid instead makes every
    GetScriptVariable/GetQuestVariable condition miss, which silently un-gates
    all of them (Jiub repeats his first line, wrong quests fire).

    Master records are yielded BEFORE the plugin's own so that, with the
    original last-duplicate-wins assignment preserved, a plugin record still
    overrides the master's.  (Using setdefault instead flips precedence to
    first-wins among the plugin's OWN duplicates — many refs share a base and
    many bases share a script — which silently re-gates conditions: DAAzura
    started at game load and its followers packaged onto the player.)
    """
    def _recs(sig):
        """The masters' records of `sig`, then the plugin's own."""
        return masters_then_own(by_type, master_export, sig)

    # 1. SCPT fid -> {index: name}
    script_vars = {}
    for rec in _recs('SCPT'):
        sfid = get_formid(rec, 'FormID') & 0x00FFFFFF
        n = get_int(rec, 'VariableCount')
        table = {}
        for i in range(n):
            idx = get_int(rec, f'Variable[{i}].Index')
            name = get_str(rec, f'Variable[{i}].Name')
            if name:
                table[idx] = name
        if table:
            script_vars[sfid] = table

    # 2. base record fid -> its script's variable table.  EVERY base type
    #    TES4 lets a script attach to: a Find gated on a scripted WEAP (the
    #    goblin leaders' totem staffs, CreatureGoblinLeaderFindHead*) or a
    #    scripted MISC (11 INFO conditions) resolved to nothing under the
    #    shorter list and lost its variable NAME.
    base_vars = {}
    for sig in SCRIPTABLE_BASE_SIGS:
        for rec in _recs(sig):
            scri = get_formid(rec, 'SCRI') & 0x00FFFFFF
            if scri in script_vars:
                base_vars[get_formid(rec, 'FormID') & 0x00FFFFFF] = \
                    script_vars[scri]

    # 3. REFR/ACHR/ACRE fid -> base's table (conditions name the *reference*)
    out = dict(base_vars)
    for sig in ('REFR', 'ACHR', 'ACRE'):
        for rec in _recs(sig):
            base = get_formid(rec, 'NAME') & 0x00FFFFFF
            table = base_vars.get(base)
            if table:
                out[get_formid(rec, 'FormID') & 0x00FFFFFF] = table
    return out


def _quest_fids_from_conditions(rec: dict) -> list:
    """Quest FormIDs named by a TES4 package's conditions.

    TES4 CTDA (24 bytes): Type u8, unused[3], ComparisonValue f32,
    FunctionIndex u32, Param1 u32, Param2 u32, unused[4].
    """
    out = []
    i = 0
    while True:
        raw = rec.get(f'Condition[{i}].Raw')
        if raw is None:
            break
        i += 1
        if not raw:
            continue
        try:
            blob = bytes.fromhex(raw)
            if len(blob) < 20:
                continue
            func = struct.unpack('<I', blob[8:12])[0]
            param1 = struct.unpack('<I', blob[12:16])[0]
        except (ValueError, struct.error):
            continue
        if func in QUEST_PARAM_FUNCS and param1:
            out.append(param1)
    return out


GET_SCRIPT_VARIABLE = 53


def scriptvar_refs_from_conditions(rec: dict) -> list:
    """References tested by a GetScriptVariable condition (param1)."""
    out = []
    i = 0
    while True:
        raw = rec.get(f'Condition[{i}].Raw')
        if raw is None:
            break
        i += 1
        if not raw:
            continue
        try:
            blob = bytes.fromhex(raw)
            if len(blob) < 20:
                continue
            func = struct.unpack('<I', blob[8:12])[0]
            param1 = struct.unpack('<I', blob[12:16])[0]
        except (ValueError, struct.error):
            continue
        if func == GET_SCRIPT_VARIABLE and param1:
            out.append(param1)
    return out


def _stage_scripts(rec: dict):
    """Yield every stage result script of a TES4 QUST record."""
    s = 0
    while f'Stage[{s}].Index' in rec:
        for j in range(max(get_int(rec, f'Stage[{s}].LogCount'), 1)):
            yield get_str(rec, f'Stage[{s}].Log[{j}].ResultScript')
        s += 1


def _quest_scripts(by_type: dict, master_export: dict):
    """Yield (quest_fid, script) from INFO and QUST result scripts, own first.

    A master INFO's Quest field is in the master's id space, so it resolves
    through the masters' re-keyed QUST ids by low 24 bits.
    """
    for rec in by_type.get('INFO', []):
        yield get_formid(rec, 'Quest'), get_str(rec, 'ResultScript')
    for rec in by_type.get('QUST', []):
        qfid = get_formid(rec, 'FormID')
        yield from ((qfid, text) for text in _stage_scripts(rec))
    master_quests = dict(master_records(master_export, 'QUST'))
    by_low = {q & 0x00FFFFFF: q for q in master_quests}
    for _fid, rec in master_records(master_export, 'INFO'):
        quest = get_formid(rec, 'Quest') & 0x00FFFFFF
        yield by_low.get(quest, 0), get_str(rec, 'ResultScript')
    for qfid, rec in master_quests.items():
        yield from ((qfid, text) for text in _stage_scripts(rec))


def build_scriptvar_owner_map(by_type: dict, fid_to_edid: dict,
                              master_export: dict = None) -> dict:
    """ref_fid -> quest_fid, for refs whose script variables a quest writes.

    A package gated on `GetScriptVariable(SomeRef, var)` belongs to the quest
    whose INFO or stage result script names `SomeRef.<var>`. The masters'
    scripts count too: a dependent plugin's actor lists master packages.

    See: docs/commentary/tes5_import_override.md#scriptvar-owner-reads-masters
    """
    edid_to_fid = {v.lower(): k for k, v in fid_to_edid.items() if v}
    owner = {}
    for qfid, text in _quest_scripts(by_type, master_export):
        if not text or not qfid:
            continue
        for m in re.finditer(r'\b(\w+)\s*\.\s*\w+', text):
            ref = edid_to_fid.get(m.group(1).lower())
            if ref:
                owner.setdefault(ref & 0x00FFFFFF, qfid)
    return owner


GET_IS_ID_FUNCS = frozenset({72, 73})   # GetIsID, GetIsCreature


def _speaker_from_conditions(rec: dict) -> int:
    """The actor a dialogue INFO is restricted to, via its GetIsID condition.

    Returns 0 when the INFO is not actor-specific (a shared topic), in which
    case a bare `AddScriptPackage` has no single target to resolve.
    """
    i = 0
    while True:
        raw = rec.get(f'Condition[{i}].Raw')
        if raw is None:
            return 0
        i += 1
        if not raw:
            continue
        try:
            blob = bytes.fromhex(raw)
            if len(blob) < 20:
                continue
            func = struct.unpack('<I', blob[8:12])[0]
            param1 = struct.unpack('<I', blob[12:16])[0]
        except (ValueError, struct.error):
            continue
        if func in GET_IS_ID_FUNCS and param1:
            # A CTDA param is a RAW TES4 id; the caller remaps it like every
            # other id it produces.
            return param1


#   ref.AddScriptPackage PkgEdid   /   AddScriptPackage PkgEdid   (implicit)
# Quoted and comma forms both occur: `AddScriptPackage "Pkg"`, `ref.foo, Pkg`.
#
# The export escapes the script's newlines and tabs as the LITERAL two-character
# sequences \r \n \t (a backslash followed by the letter), so the text arrives
# as one physical line.  Both matter here:
#   * `\t` before a ref name would otherwise be captured INTO it, turning
#     `CelebroRef` into `tCelebroRef` and resolving nothing.
#   * a `;` comment runs to the next `\r\n`, not to a real newline, so comment
#     stripping has to work on the escaped form or every commented-out call is
#     read as live code.  Nehrim's StartCelleTrigZonePlayerStoryvar01SCRIPT has
#     `;\tCelebroRef.AddScriptPackage, ...` — disabled by its author, and
#     attaching it would resurrect content the mod deliberately cut.
_ADD_SCRIPT_PACKAGE_RE = re.compile(
    r'(?:([A-Za-z]\w*)\s*\.\s*)?AddScriptPackage[\s,]+"?(\w+)"?', re.I)

_SCRIPT_ESCAPES = (('\\r\\n', '\n'), ('\\n', '\n'), ('\\r', '\n'),
                   ('\\t', ' '))

#: `set [owner.]var to value`: the variable and the value, a reference EditorID or another variable.
_SET_REF_RE = re.compile(r'^\s*set\s+(?:\w+\s*\.\s*)?(\w+)\s+to\s+(\w+)\s*$', re.I)


def _collect_ref_assignments(scan_sources) -> dict:
    """variable (lowercase) -> every value (lowercase) a script `set`s it to, over every script source."""
    assigned = {}

    def _collect(text: str, _implicit_ref: int = 0):
        """Records each `set var to value` line of `text`."""
        for line in _script_lines(text):
            m = _SET_REF_RE.match(line)
            if m:
                assigned.setdefault(m.group(1).lower(), set()).add(m.group(2).lower())

    scan_sources(_collect)
    return assigned


def _resolve_receiver(name: str, edid_to_fid: dict, assigned: dict, seen=None) -> set:
    """The reference FormIDs `name` can stand for: itself if a record, else what the scripts set it to."""
    name = name.lower()
    if name in edid_to_fid:
        return {edid_to_fid[name]}
    seen = seen if seen is not None else set()
    if name in seen:
        return set()
    seen.add(name)
    out = set()
    for value in assigned.get(name, ()):
        out |= _resolve_receiver(value, edid_to_fid, assigned, seen)
    return out


def _script_lines(text: str):
    """Yield the script's LIVE source lines, comments and escapes resolved."""
    if not text:
        return
    for old, new in _SCRIPT_ESCAPES:
        text = text.replace(old, new)
    for line in text.split('\n'):
        yield line.split(';', 1)[0]


def _raw_fid(rec: dict, field: str) -> int:
    """The record's `field` FormID as a RAW int, 0 when absent or malformed."""
    try:
        return int(rec.get(field, '0') or '0', 16)
    except ValueError:
        return 0


def _script_actor_owners(recs) -> dict:
    """script fid -> [actor fid, ...] carrying it, by inverting SCRI.

    A bare `AddScriptPackage` acts on the script's OWN actor, the majority
    form.  An object script attached to several actors forces the package on
    each, which is what TES4 does.  Ids stay RAW, like every other id the
    caller's `_scan` sees.
    """
    script_actors = {}
    for sig in ('NPC_', 'CREA'):
        for rec in recs(sig):
            sfid = _raw_fid(rec, 'SCRI')
            if sfid:
                script_actors.setdefault(sfid, []).append(
                    _raw_fid(rec, 'FormID'))
    return script_actors


def _scan_scpt_packages(recs, scan) -> None:
    """Scan every SCPT's text, attributing a bare call to each owning actor."""
    script_actors = _script_actor_owners(recs)
    for rec in recs('SCPT'):
        text = get_str(rec, 'ScriptText') or get_str(rec, 'SCTX')
        if not text:
            continue
        owners = script_actors.get(_raw_fid(rec, 'FormID'), [])
        if owners:
            for owner in owners:
                scan(text, owner)
        else:
            scan(text)


def _scan_info_packages(recs, scan) -> None:
    """Scan every INFO result script, attributing a bare call to the SPEAKER.

    The speaker is named by the INFO's own GetIsID/GetIsCreature condition —
    authored data, exactly how Oblivion restricts a response to one NPC.
    """
    for rec in recs('INFO'):
        text = get_str(rec, 'ResultScript')
        if not text:
            continue
        scan(text, _speaker_from_conditions(rec))


def _scan_qust_packages(recs, scan) -> None:
    """Scan every QUST stage log's result script; no implicit actor applies."""
    for rec in recs('QUST'):
        s = 0
        while f'Stage[{s}].Index' in rec:
            lc = get_int(rec, f'Stage[{s}].LogCount')
            for j in range(max(lc, 1)):
                scan(get_str(rec, f'Stage[{s}].Log[{j}].ResultScript'))
            s += 1


def build_script_assigned_packages(by_type: dict, fid_to_edid: dict,
                                   master_export: dict = None) -> dict:
    """pack_fid -> set(actor ref_fid) for packages forced on by script (TES4 `AddScriptPackage`).

    `ref.AddScriptPackage Pkg` names the actor, directly or through a ref variable resolved over the scripts'
    `set var to Ref` lines; a bare call targets the script's owner (an INFO's SPEAKER). Skyrim has no such
    call, so each package is wired onto those actors' aliases.
    See: docs/commentary/tes5_import_package.md#package-hosts
    """
    # `fid_to_edid` is keyed on RAW export FormIDs, but every id this plan
    # produces has to be in the same space as `get_formid()` — which applies
    # the load-order index offset — or PackagePlan's base_to_ref/alias lookups
    # miss and the ALPC is never written.
    edid_to_fid = {v.lower(): k for k, v in fid_to_edid.items() if v}
    offset = get_formid_index_offset()
    out = {}

    def _recs(sig):
        """The masters' records of `sig`, then the plugin's own."""
        return masters_then_own(by_type, master_export, sig)

    def _sources(scan):
        """Every script source, in one order: SCPT, INFO results, QUST stage results."""
        _scan_scpt_packages(_recs, scan)
        _scan_info_packages(_recs, scan)
        _scan_qust_packages(_recs, scan)

    assigned = _collect_ref_assignments(_sources)

    def _scan(text: str, implicit_ref: int = 0):
        if not text or 'addscriptpackage' not in text.lower():
            return
        for line in _script_lines(text):
            for m in _ADD_SCRIPT_PACKAGE_RE.finditer(line):
                pfid = edid_to_fid.get(m.group(2).lower())
                refs = (_resolve_receiver(m.group(1), edid_to_fid, assigned) if m.group(1)
                        else {implicit_ref} - {0})
                for ref in refs if pfid else ():
                    out.setdefault(remap_formid(pfid, offset), set()).add(remap_formid(ref, offset))

    _sources(_scan)
    return out


#: TES4 record flag Initially Disabled.
_INITIALLY_DISABLED = 0x800


def initially_disabled(by_type: dict, master_export: dict = None) -> frozenset:
    """Low-24 FormIDs of the placed references that start disabled."""
    return frozenset(
        _raw_fid(rec, 'FormID') & 0x00FFFFFF
        for sig in ('REFR', 'ACHR', 'ACRE') for rec in masters_then_own(by_type, master_export, sig)
        if get_int(rec, 'RecordFlags') & _INITIALLY_DISABLED)


def keyless_locks(by_type: dict, master_export: dict = None) -> frozenset:
    """Low-24 FormIDs of the placed references that start locked with no key to open them."""
    return frozenset(
        _raw_fid(rec, 'FormID') & 0x00FFFFFF
        for rec in masters_then_own(by_type, master_export, 'REFR')
        if get_int(rec, 'XLOC.Level') > 0 and not _raw_fid(rec, 'XLOC.Key') & 0x00FFFFFF)


class PackagePlan:
    """The quest/alias wiring for every converted package.

    Built once in Phase 0 (before QUST and PACK are converted) so that the QUST
    converter can emit the aliases and ALPCs, and the PACK converter can point
    its PTDA/PLDT at the same alias indices.  Both read this one object, so the
    indices cannot drift apart.
    """

    def __init__(self):
        self.owner_quest = {}      # pack_fid -> qust_fid
        self.quest_packages = {}   # qust_fid -> {actor_fid: [pack_fid, ...]}
        self.needed_aliases = {}   # qust_fid -> set(ref_fid)
        self.alias_index = {}      # (qust_fid, ref_fid) -> alias id
        self.actor_packages = {}   # actor_fid -> [pack_fid,...] (TES4 order)
        self.alias_actor = {}      # ref_fid -> base actor fid
        self.hosts = None
        self.armed = set()
        self.armed_factions = {}
        self.source_quest = {}
        self.greet_topics = None
        self.forced_on = {}
        self.starts_disabled = frozenset()
        self.keyless_locks = frozenset()
        self.forced_lists = ({}, False)

    # -- build ----------------------------------------------------------

    def build(self, by_type: dict, quest_fids: set,
              scriptvar_owner: dict = None, master_export: dict = None,
              script_assigned: dict = None) -> None:
        """Wire packages to quests and aliases.

        `master_export` is the MASTERS' export records and is REQUIRED for a
        plugin with masters. A dependent plugin's actors overwhelmingly run
        THEIR MASTER'S packages (1,637 of ElsweyrAnequina.esp's 2,454 AIPackage
        references), and every lookup below is a resolution step: a package that
        is not in `packs`, an actor whose ACHR is not in `base_to_ref`, or a
        quest that is not in `quest_fids` simply drops out, so the actor falls
        back to its standing Sandbox schedule and the quest package never runs.

        Masters are added FIRST throughout, so this plugin's own record — an
        override included — overwrites the master's on the same key.
        """
        packs = {}
        for fid, rec in master_records(master_export, 'PACK'):
            packs[fid] = rec
        for rec in by_type.get('PACK', []):
            fid = get_formid(rec, 'FormID')
            if fid:
                packs[fid] = rec

        # The masters' quests own the masters' packages. Keyed low-24 below, so
        # this only has to be the same id space as everything else here.
        quest_fids = set(quest_fids)
        quest_fids.update(fid for fid, _ in
                          master_records(master_export, 'QUST'))

        scriptvar_owner = scriptvar_owner or {}

        self._own_quests(packs, quest_fids, scriptvar_owner)
        self._read_actor_lists(by_type, master_export)
        self.greet_topics = GreetTopics(by_type, master_export)
        self.forced_on = script_assigned or {}
        self._arm_unlisted(script_assigned)
        base_to_refs = self._wire_actor_packages(by_type, master_export)
        self._wire_script_assigned(base_to_refs, script_assigned)
        self._wire_package_targets(packs)

    def _own_quests(self, packs: dict, quest_fids: set,
                    scriptvar_owner: dict) -> None:
        """Fill `owner_quest` from each package's own conditions.

        Two gates appear in Oblivion and BOTH are handled: GetStage /
        GetQuestVariable names the quest directly, while
        GetScriptVariable(ref, var) is answered by asking who WRITES that
        variable (`scriptvar_owner`).  A CTDA param1 is a RAW TES4 FormID but
        `quest_fids` has the load-order offset applied, so the match is on the
        low 24 bits and the REMAPPED fid is kept as the owner.
        """
        quest_by_low = {q & 0x00FFFFFF: q for q in quest_fids}

        for fid, rec in packs.items():
            owner = None
            for qfid in _quest_fids_from_conditions(rec):
                owner = quest_by_low.get(qfid & 0x00FFFFFF)
                if owner:
                    break
            if owner is None:
                for ref in scriptvar_refs_from_conditions(rec):
                    owner = scriptvar_owner.get(ref & 0x00FFFFFF)
                    if owner:
                        break
            if owner:
                self.source_quest[fid] = owner
                self.owner_quest[fid] = self.hosts.of(owner) if self.hosts else owner

    def greet_quest(self, pack_fid: int, edid: str, gated: int):
        """The quest whose GREETING force-greet `pack_fid` opens: its gating quest, else its speakers'."""
        own = self.source_quest.get(pack_fid) or gated or None
        if self.greet_topics is None:
            return own
        return self.greet_topics.quest_of(edid, self._speakers(pack_fid), [own]) or own

    def greet_pooled(self, pack_fid: int, quest: int) -> bool:
        """Should force-greet `pack_fid` open the GREETING pool rather than `quest`'s own topic?"""
        return bool(quest and self.greet_topics) and self.greet_topics.outranked(quest, self._speakers(pack_fid))

    def _speakers(self, pack_fid: int) -> list:
        """The actors that run `pack_fid`: those listing it, then those a script forces it on."""
        actors = [a for a, plist in self.actor_packages.items() if pack_fid in plist]
        return actors + sorted(self.forced_on.get(pack_fid, ()))

    def _read_actor_lists(self, by_type: dict, master_export: dict) -> None:
        """Fill `actor_packages` from every actor's authored list; an override's list wins."""
        recs = list(master_records(master_export, 'NPC_', 'CREA'))
        recs += [(get_formid(r, 'FormID'), r) for r in by_type.get('NPC_', []) + by_type.get('CREA', [])]
        for afid, rec in recs:
            plist = [p for p in authored_packages(rec) if p]
            if plist:
                self.actor_packages[afid] = plist

    def _arm_unlisted(self, script_assigned: dict) -> None:
        """Move script-forced packages no actor lists to the forced host and mark them armed.

        See: docs/commentary/tes5_import_package.md#package-hosts
        """
        if self.hosts is None:
            return
        listed = {p for plist in self.actor_packages.values() for p in plist}
        for pfid in script_assigned or ():
            if pfid not in listed:
                self.owner_quest[pfid] = self.hosts.host
                self.armed.add(pfid)

    @staticmethod
    def _build_base_to_refs(by_type: dict, master_export: dict) -> dict:
        """base actor fid -> every ACHR/ACRE that places it, in record order.

        Oblivion runs a base's packages on every copy, so each placement needs
        its own alias. This plugin's placements of a base replace the masters'.
        """
        base_to_refs = {}
        for _fid, r in master_records(master_export, 'ACHR', 'ACRE'):
            base = get_formid(r, 'NAME')
            if base:
                base_to_refs.setdefault(base, []).append(_fid)
        own_refs = {}
        for sig in ('ACHR', 'ACRE'):
            for r in by_type.get(sig, []):
                base = get_formid(r, 'NAME')
                if base:
                    own_refs.setdefault(base, []).append(get_formid(r, 'FormID'))
        base_to_refs.update(own_refs)
        return base_to_refs

    def _add_alias_package(self, q: int, aref: int, pfid: int) -> None:
        """List `pfid` once on `aref`'s alias of quest `q`."""
        pkgs = self.quest_packages.setdefault(q, {}).setdefault(aref, [])
        if pfid not in pkgs:
            pkgs.append(pfid)
        self.needed_aliases.setdefault(q, set()).add(aref)

    def _wire_actor_packages(self, by_type: dict, master_export: dict) -> dict:
        """Wire each actor's quest packages to every placement's alias; return
        base_to_refs.

        A quest alias fills a *reference* (ALFR); actors with no placement
        (levelled spawns) keep their packages on the base's PKID list.
        """
        base_to_refs = self._build_base_to_refs(by_type, master_export)
        fallback = self.hosts.host if self.hosts else None
        for afid, plist in self.actor_packages.items():
            for aref in base_to_refs.get(afid, ()):
                for pfid in self._alias_list(plist):
                    self._add_alias_package(self.owner_quest.get(pfid, fallback), aref, pfid)
                    self.alias_actor[aref] = afid
        return base_to_refs

    def _alias_list(self, plist: list) -> list:
        """The packages of an authored list that go on the actor's alias.

        With a host and any hosted package in it, the WHOLE list in order;
        else the list as is, of which only quest-owned packages are wired.
        See: docs/commentary/tes5_import_package.md#package-hosts
        """
        host = self.hosts.host if self.hosts else None
        if host is None or any(self.owner_quest.get(p) == host for p in plist):
            return plist
        return [p for p in plist if self.owner_quest.get(p) is not None]

    def _wire_script_assigned(self, base_to_refs: dict,
                              script_assigned: dict) -> None:
        """Hang `AddScriptPackage` packages off the actor's alias on the package's host.

        Skyrim has no such call, so an ALPC is the only way arbitration can
        select one.  A call names the placed ref, or a base, which resolves to
        its first placement; anything else cannot take an alias and is skipped.
        See: docs/commentary/tes5_import_package.md#package-hosts
        """
        ref_to_base = {r: b for b, refs in base_to_refs.items() for r in refs}
        for pfid, refs in (script_assigned or {}).items():
            q = self.owner_quest.get(pfid)
            if q is None:
                continue
            for ref in refs:
                aref = ref if ref in ref_to_base else (base_to_refs.get(ref) or [None])[0]
                if aref is None:
                    continue
                self._add_alias_package(q, aref, pfid)
                if pfid in self.armed:
                    pkgs = self.quest_packages[q][aref]
                    pkgs.insert(0, pkgs.pop(pkgs.index(pfid)))
                self.alias_actor.setdefault(aref, ref_to_base.get(aref, ref))

    def _wire_package_targets(self, packs: dict) -> None:
        """Alias the refs quest packages point AT: escort/follow targets and
        PLDT "near reference" destinations."""
        for pfid, qfid in self.owner_quest.items():
            rec = packs.get(pfid)
            if rec is None:
                continue
            if get_int(rec, 'PTDT.Type', -1) == 0:
                tfid = get_formid(rec, 'PTDT.Target')
                if tfid:
                    self.needed_aliases.setdefault(qfid, set()).add(tfid)
            if get_int(rec, 'PLDT.Type', -1) == 0:
                lfid = get_formid(rec, 'PLDT.Location')
                if lfid:
                    self.needed_aliases.setdefault(qfid, set()).add(lfid)

    # -- alias index assignment -----------------------------------------

    def assign_aliases(self, qfid: int, existing: dict) -> list:
        """Allocate alias ids for a quest's package refs.

        `existing` is {ref_fid: alias_id} for aliases the QUST converter already
        created (its quest targets).  Returns the newly-added [(ref_fid,
        alias_id)] in id order.  Reuses an existing alias when the ref already
        has one — an actor that is both a quest target and a package runner gets
        ONE alias, not two.
        """
        added = []
        next_id = max(existing.values()) + 1 if existing else 0
        for ref in sorted(self.needed_aliases.get(qfid, ())):
            if ref in existing:
                self.alias_index[(qfid, ref)] = existing[ref]
                continue
            self.alias_index[(qfid, ref)] = next_id
            existing[ref] = next_id
            added.append((ref, next_id))
            next_id += 1
        return added

    def expand_packages(self, chains: dict) -> None:
        """Replace each source package with its chain (chain fids first, then
        the source) wherever an alias lists it, and give the chain fids the
        source's owner quest.  `chains`: source pack fid -> [chain fid, ...].
        See pack_converter.hunt_chain_targets."""
        for src, links in chains.items():
            q = self.owner_quest.get(src)
            if q is not None:
                for c in links:
                    self.owner_quest[c] = q
        for per_actor in self.quest_packages.values():
            for aref, pkgs in per_actor.items():
                if not any(p in chains for p in pkgs):
                    continue
                out = []
                for p in pkgs:
                    # Same uniqueness rule as the builder above: a chain link
                    # shared by two source packages, or a source already
                    # present, is not listed twice.
                    for c in chains.get(p, ()):
                        if c not in out:
                            out.append(c)
                    if p not in out:
                        out.append(p)
                per_actor[aref] = out

    def alias_of(self, qfid: int, ref_fid: int):
        return self.alias_index.get((qfid, ref_fid))

    def packages_for_alias(self, qfid: int, actor_fid: int) -> list:
        """Packages to hang off this actor's alias on this quest (ALPC)."""
        return self.quest_packages.get(qfid, {}).get(actor_fid, [])

    def is_quest_package(self, pack_fid: int) -> bool:
        return pack_fid in self.owner_quest

    # -- reporting -------------------------------------------------------

    def summary(self) -> str:
        nq = len(set(self.owner_quest.values()))
        na = sum(len(v) for v in self.needed_aliases.values())
        return (f'{len(self.owner_quest)} quest-owned packages across {nq} '
                f'quests; {na} package aliases')
