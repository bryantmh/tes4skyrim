"""TES4 PACK -> TES5 PACK conversion tests.

Every invariant asserted here was verified against real Skyrim.esm records (see
docs/commentary/tes5_import_package.md); the constants are not guesses.
"""

import struct

import pytest

from tes5_import.base.conditions import (
    GET_VM_SCRIPT_VARIABLE,
    UNRESOLVED_VAR_SENTINEL,
    convert_ctda_list_with_strings,
    papyrus_var_name,
)
from tes5_import.record_types import world_falloutnv
from tes5_import.base.script_vars import build_script_var_map
from tes5_import.packages.aliases import PackagePlan, keyless_locks
from tes5_import.packages.converter import (
    PackContext,
    SPEED_RUN,
    T5_MUST_COMPLETE,
    T5_OFFERS_SERVICES,
    T5_UNLOCK_DOORS_START,
    T5_WEAPON_DRAWN,
    build_psdt,
    convert_PACK,
    convert_flags,
)
from tes5_import.packages.use_weapon_command import write_use_weapon_quest
from tes5_import.packages.templates import (
    ACTIVATE,
    ESCORT,
    FOLLOW,
    PKDT_TYPE_PACKAGE,
    SANDBOX,
    SLEEP,
    TRAVEL,
)


def _subrecords(record: bytes) -> list:
    """[(sig, data)] from a packed TES5 record (24-byte header)."""
    out = []
    i = 24
    while i < len(record):
        sig = record[i:i + 4].decode('latin1')
        size = struct.unpack('<H', record[i + 4:i + 6])[0]
        out.append((sig, record[i + 6:i + 6 + size]))
        i += 6 + size
    return out


def _first(subs, sig):
    return next(d for s, d in subs if s == sig)


def _pack(ptype, **kw):
    rec = {
        'Signature': 'PACK', 'FormID': '00001000', 'EditorID': 'TestPack',
        'RecordFlags': '0', 'PKDT.Flags': '0', 'PKDT.Type': str(ptype),
        'PSDT.Month': '-1', 'PSDT.DayOfWeek': '-1', 'PSDT.Date': '0',
        'PSDT.Time': '-1', 'PSDT.Duration': '0',
    }
    rec.update({k: str(v) for k, v in kw.items()})
    return rec


# --- The template-instance contract -------------------------------------
# Verified by census: 5,764 of 5,961 vanilla packages are Type-18 instances
# pointing at a Type-19 root. Emitting a root (19) would give an actor a package
# with no instance data.

def test_emits_type_18_instance_not_template_root():
    b = convert_PACK(_pack(6), PackContext())
    pkdt = _first(_subrecords(b), 'PKDT')
    assert pkdt[4] == PKDT_TYPE_PACKAGE == 18


@pytest.mark.parametrize('ptype,template', [
    (6, TRAVEL),     # Travel
    (5, SANDBOX),    # Wander -> Sandbox
    (4, SLEEP),      # Sleep -> dedicated Sleep template (not Sandbox+flag)
    (1, FOLLOW),     # Follow
    (2, ESCORT),     # Escort
    (7, FOLLOW),     # Accompany -> Follow(Accompany?=1)
])
def test_type_maps_to_expected_template(ptype, template):
    b = convert_PACK(_pack(ptype), PackContext())
    count, tmpl, ver = struct.unpack('<III', _first(_subrecords(b), 'PKCU'))
    assert tmpl == template.formid
    assert count == len(template.inputs)
    assert ver == template.version


def test_data_inputs_match_template_signature_positionally():
    """The ANAM list must be the root's declared input order, and the UNAM index
    list + XNAM must be copied verbatim. A mismatch silently feeds the wrong
    value into a slot (e.g. max radius into min radius)."""
    b = convert_PACK(_pack(2, **{
        'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 0,
        'PLDT.Type': 0, 'PLDT.Location': '0003662C', 'PLDT.Radius': 1000,
    }), PackContext())
    subs = _subrecords(b)

    anams = [d.rstrip(b'\0').decode('latin1') for s, d in subs if s == 'ANAM']
    assert anams == list(ESCORT.inputs)

    unams = [struct.unpack('<b', d)[0] for s, d in subs if s == 'UNAM']
    assert unams == list(ESCORT.index_list)
    assert _first(subs, 'XNAM')[0] == ESCORT.xnam


def test_all_three_procedure_markers_present():
    subs = _subrecords(convert_PACK(_pack(6), PackContext()))
    sigs = [s for s, _ in subs]
    for marker in ('POBA', 'POEA', 'POCA'):
        assert marker in sigs


# --- Locations and targets are COPIED, not approximated -------------------

def test_location_type_and_radius_survive():
    """TES4 PLDT types 0..5 are the same enum in TES5, and vanilla uses them
    (type 1 'in cell' appears 448x), so a cell-scoped package stays cell-scoped."""
    b = convert_PACK(_pack(6, **{
        'PLDT.Type': 1, 'PLDT.Location': '0001ABCD', 'PLDT.Radius': 512,
    }), PackContext())
    ltype, value, radius = struct.unpack('<iIi', _first(_subrecords(b), 'PLDT'))
    assert (ltype, radius) == (1, 512)
    assert value & 0x00FFFFFF == 0x0001ABCD


def test_a_radius_zero_current_location_stays_with_the_actor():
    """TES4 'current location' radius 0 is near self: Skyrim's type 2 anchors where the package began."""
    b = convert_PACK(_pack(5, **{'PLDT.Type': 2, 'PLDT.Location': '00000000', 'PLDT.Radius': 0}), PackContext())
    assert struct.unpack('<iIi', _first(_subrecords(b), 'PLDT')) == (12, 0, 0)


def test_a_current_location_with_a_radius_keeps_type_2():
    """Only the radius-0 hold changes; a wander radius keeps the package-start anchor."""
    b = convert_PACK(_pack(5, **{'PLDT.Type': 2, 'PLDT.Location': '00000000', 'PLDT.Radius': 300}), PackContext())
    ltype, _, radius = struct.unpack('<iIi', _first(_subrecords(b), 'PLDT'))
    assert (ltype, radius) == (2, 300)


def test_target_type_survives():
    b = convert_PACK(_pack(1, **{
        'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 0,
    }), PackContext())
    ttype, target, _ = struct.unpack('<iIi', _first(_subrecords(b), 'PTDA'))
    assert ttype == 0
    assert target == 0x00000014


# --- Schedule ------------------------------------------------------------

def test_psdt_duration_hours_become_minutes():
    """TES4 duration is HOURS, TES5 is MINUTES. Miss it and a 6-hour sleep
    package becomes a 6-minute nap."""
    rec = _pack(4, **{'PSDT.Time': 22, 'PSDT.Duration': 8})
    month, dow, date, hour, minute, duration = struct.unpack(
        '<bbBbb3xi', build_psdt(rec))
    assert hour == 22
    assert duration == 8 * 60


# --- Flags: re-derived per bit, never blind-copied ------------------------

def test_flags_are_remapped_not_copied():
    """TES4 0x8 = 'lock doors at start'; TES5 0x8 = 'maintain speed at goal'.
    A blind copy would set an unrelated engine behaviour."""
    flags, _ = convert_flags(0x00000008, 6)      # TES4 lock-doors-at-start
    assert flags & 0x00000008 == 0               # must NOT become maintain-speed

    flags, _ = convert_flags(0x00000001, 6)      # offers services: same bit
    assert flags & T5_OFFERS_SERVICES

    flags, _ = convert_flags(0x00000004, 6)      # must complete: same bit
    assert flags & T5_MUST_COMPLETE


def test_skip_fallout_behavior_keeps_an_actor_out_of_random_conversations():
    """Interrupt bit 0x02 is clear exactly when the TES4 package has flag 0x1000."""
    def interrupts(flags):
        """The interrupt flags of a Travel package with these TES4 flags."""
        return struct.unpack_from('<H', _first(_subrecords(convert_PACK(_pack(6, **{'PKDT.Flags': str(flags)}))), 'PKDT'), 8)[0]
    assert interrupts(0x0004) & 0x0002
    assert interrupts(0x1004) == interrupts(0x0004) & ~0x0003


def test_unlock_doors_at_location_opens_the_shop():
    """TES4 unlock-at-location (0x100) becomes TES5 unlock-at-start."""
    flags, _ = convert_flags(0x311, 6)
    assert flags == T5_OFFERS_SERVICES | T5_UNLOCK_DOORS_START | 0x200


def test_always_run_becomes_preferred_speed_field():
    """TES4 'always run' is a FLAG; TES5 speed is a FIELD. The old brainstorm
    proposed mapping it onto an 'Unknown' bit, which would set random behaviour."""
    flags, speed = convert_flags(0x00002000, 6)
    assert speed == SPEED_RUN


def test_ambush_sets_weapon_drawn():
    flags, _ = convert_flags(0, 9)               # TES4 Ambush
    assert flags & T5_WEAPON_DRAWN


# --- The GetScriptVariable gate (the fgc01rats mechanism) -----------------

def test_getscriptvariable_becomes_getvmscriptvariable_with_cis2():
    """Oblivion gates quest packages on GetScriptVariable(ref, varIdx).  Skyrim
    still lists function 53 but the legacy VM is gone — vanilla uses it ZERO
    times.  It must become GetVMScriptVariable(630) with the Papyrus property
    name in a companion CIS2 string, or the package can never fire.

    This is FGC01Rats' escort package: GetScriptVariable(PinarusREF, packageVAR)
    == 1, set by the dialogue INFO that agrees to help.
    """
    rec = {
        'ConditionCount': '1',
        # type=0 comp=1.0 func=53 param1=PinarusREF param2=varIdx 1
        'Condition[0].Raw':
            '000000000000803f3500000072bc00000100000000000000',
    }
    script_vars = {0x0000BC72: {1: 'packageVAR'}}
    out = convert_ctda_list_with_strings(rec, script_vars)
    assert len(out) == 1
    ctda, cis2 = out[0]

    func = struct.unpack_from('<H', ctda, 8)[0]
    assert func == GET_VM_SCRIPT_VARIABLE == 630
    assert cis2 == papyrus_var_name('packageVAR') == '::packageVAR_var'
    # comparison value survives
    assert struct.unpack_from('<f', ctda, 4)[0] == 1.0


def test_unresolvable_script_variable_reads_zero_like_tes4():
    """A GetScriptVariable we cannot name must still be emitted, against a
    sentinel that no script declares.

    TES4 returns 0 for a variable that does not exist (scriptless base,
    missing index, deleted ref), and Skyrim's GetVMScriptVariable returns 0
    for a name no attached script has — so the sentinel reproduces the
    authored outcome. Dropping the condition failed OPEN: SE08's five
    Xedilian victims (base SE08XeddefenNPC01 has no SCRI) force-greeted and
    fled unconditionally."""
    rec = {
        'ConditionCount': '1',
        'Condition[0].Raw':
            '000000000000803f3500000072bc00000100000000000000',
    }
    out = convert_ctda_list_with_strings(rec, {})
    assert len(out) == 1
    ctda, cis2 = out[0]
    assert cis2 == UNRESOLVED_VAR_SENTINEL
    assert struct.unpack_from('<H', ctda, 8)[0] == 630   # GetVMScriptVariable
    assert struct.unpack_from('<I', ctda, 12)[0] & 0xFFFFFF == 0xBC72
    assert struct.unpack_from('<f', ctda, 4)[0] == 1.0    # authored compare


# --- Quest ownership / aliasing ------------------------------------------

def test_quest_package_targets_route_through_alias():
    """A quest package names its actor/target through a reference alias (PTDA
    type 4), which is what lets it outrank the actor's standing schedule."""
    plan = PackagePlan()
    plan.owner_quest[0x00001000] = 0x00035713
    plan.alias_index[(0x00035713, 0x00000014)] = 3      # player alias
    ctx = PackContext(plan=plan)

    b = convert_PACK(_pack(2, **{
        'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 0,
    }), ctx)
    subs = _subrecords(b)

    ttype, alias, _ = struct.unpack('<iii', _first(subs, 'PTDA'))
    assert (ttype, alias) == (4, 3)          # 4 = Ref Alias
    # and the package declares its owning quest
    assert struct.unpack('<I', _first(subs, 'QNAM'))[0] & 0x00FFFFFF \
        == 0x00035713


def test_script_var_map_walks_refr_to_base_to_script():
    """A condition names a REFR; the variable table lives on the SCPT attached
    to the REFR's BASE record."""
    by_type = {
        'SCPT': [{'FormID': '00036634', 'VariableCount': '1',
                  'Variable[0].Index': '1', 'Variable[0].Name': 'packageVAR'}],
        'NPC_': [{'FormID': '0000A29D', 'SCRI': '00036634'}],
        'ACHR': [{'FormID': '0000BC72', 'NAME': '0000A29D'}],
    }
    vars_by_ref = build_script_var_map(by_type)
    assert vars_by_ref[0x0000BC72] == {1: 'packageVAR'}


def test_script_var_map_covers_every_scriptable_base():
    """A scripted WEAP/MISC ref resolves too: the goblin leaders' totem staffs
    (CreatureGoblinLeaderFindHead*, 21 PACK conditions) and 11 INFO gates on
    scripted MISC refs lost their variable name under an NPC_/CREA/ACTI/CONT/
    DOOR/QUST-only list."""
    by_type = {
        'SCPT': [{'FormID': '00000100', 'VariableCount': '1',
                  'Variable[0].Index': '2', 'Variable[0].Name': 'totemHeld'}],
        'WEAP': [{'FormID': '00000200', 'SCRI': '00000100'}],
        'MISC': [{'FormID': '00000201', 'SCRI': '00000100'}],
        'REFR': [{'FormID': '00000300', 'NAME': '00000200'},
                 {'FormID': '00000301', 'NAME': '00000201'}],
    }
    vars_by_ref = build_script_var_map(by_type)
    assert vars_by_ref[0x300] == {2: 'totemHeld'}
    assert vars_by_ref[0x301] == {2: 'totemHeld'}


def test_script_var_map_covers_a_fallout_terminal():
    """A Fallout terminal's ref resolves: Vault 112's failsafe item tests its own ProgramInfo (GetScriptVariable)."""
    by_type = {
        'SCPT': [{'FormID': '00000100', 'VariableCount': '1',
                  'Variable[0].Index': '2', 'Variable[0].Name': 'ProgramInfo'}],
        'TERM': [{'FormID': '00000200', 'SCRI': '00000100'}],
        'TACT': [{'FormID': '00000201', 'SCRI': '00000100'}],
        'REFR': [{'FormID': '00000300', 'NAME': '00000200'},
                 {'FormID': '00000301', 'NAME': '00000201'}],
    }
    vars_by_ref = build_script_var_map(by_type)
    assert vars_by_ref[0x300] == {2: 'ProgramInfo'}
    assert vars_by_ref[0x301] == {2: 'ProgramInfo'}


def test_alias_location_uses_reference_alias_type_8():
    """A quest package's location alias must be PLDT type 8 'Alias (reference)'.

    Type 9 is 'Alias (location)' and expects an LCTN-type alias; given a
    reference-alias index it resolves to nothing, so the procedure starts (the
    actor stands up) and never travels.  Skyrim.esm census: type 8 = 585 uses,
    type 9 = 1 use out of 6,838 PLDTs.
    """
    from tes5_import.packages.converter import build_alias_location
    ltype, alias, radius = struct.unpack('<iii', build_alias_location(5, 1000))
    assert (ltype, alias, radius) == (8, 5, 1000)


def test_quest_escort_location_routes_through_alias_as_type_8():
    """End-to-end: a quest-owned Escort whose PLDT names a ref gets type 8."""
    plan = PackagePlan()
    plan.owner_quest[0x00001000] = 0x00035713
    plan.alias_index[(0x00035713, 0x0003662C)] = 5
    ctx = PackContext(plan=plan)

    b = convert_PACK(_pack(2, **{
        'PLDT.Type': 0, 'PLDT.Location': '0003662C', 'PLDT.Radius': 1000,
        'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 0,
    }), ctx)
    ltype, alias, _ = struct.unpack('<iii', _first(_subrecords(b), 'PLDT'))
    assert (ltype, alias) == (8, 5)


# --- GetVMScriptVariable actor scripts move base->placed ref --------------
# GetVMScriptVariable(ref, "::var_var") reads the property off the script on the
# REFERENCE named in param1, not the base actor.  So an actor gated by such a
# package condition must carry the variable-bearing script on its placed ACHR,
# or the condition never passes and the quest package never wins (Pinarus stays
# put).  Verified against Skyrim.esm: 100% of vanilla func-630 package
# conditions name a REFR that carries its own VMAD.

def _reloc_setup(monkeypatch, placements):
    """Seed _OBJECT_VMAD with a base-attached actor script and a PACK condition
    reading its variable via GetScriptVariable(func 53) on a placed ACHR."""
    from tes5_import.base import object_scripts as os_
    from tes5_import.base.text_reader import set_formid_index_offset
    set_formid_index_offset(0)          # keep raw fids for a clean assertion
    os_._OBJECT_VMAD.clear()
    os_._OBJECT_VMAD[0x0000A29D] = b'VMAD\x04\x00base'   # marker bytes

    # PACK gated on GetScriptVariable(PinarusRef=0xBC72, var index 1).
    ctda = struct.pack('<B3xIHHIIII I',
                       0, struct.unpack('<I', struct.pack('<f', 1.0))[0],
                       53, 0, 0x0000BC72, 1, 0, 0, 0xFFFFFFFF)
    achrs = [{'FormID': '0000BC72', 'NAME': '0000A29D'}]
    achrs += [{'FormID': f'000B{n:04X}', 'NAME': '0000A29D'}
              for n in range(placements - 1)]
    by_type = {
        'PACK': [{'FormID': '00036633',
                  'Condition[0].Raw': ctda.hex()}],
        'ACHR': achrs,
    }
    return os_, by_type


@pytest.mark.parametrize('placements', [1, 3])
def test_actor_script_copied_to_placed_ref_and_kept_on_base(monkeypatch, placements):
    """The read ref gains the script, and the base keeps it for runtime spawns."""
    os_, by_type = _reloc_setup(monkeypatch, placements=placements)
    moved = os_._relocate_actor_scripts_to_refs(by_type, 0)
    assert moved == 1
    assert os_._OBJECT_VMAD.get(0x0000BC72) == b'VMAD\x04\x00base'
    assert os_._OBJECT_VMAD.get(0x0000A29D) == b'VMAD\x04\x00base'


def test_addscriptpackage_reaches_the_actors_quest_alias():
    """A package forced on by `AddScriptPackage` must land on the actor's alias.

    TES4's `AddScriptPackage` puts a package on an actor that does NOT list it
    in its AI array — that is the point of the call. Skyrim has no equivalent
    (`SetOverridePackage` is a Fallout 4 API; it is absent from SkyrimSE.exe
    1.6, which exports only `EvaluatePackage` and `KeepOffsetFromActor`), and
    the converter maps the call to a bare `EvaluatePackage()`. That only
    re-runs arbitration over packages the actor ALREADY has, so unless the
    forced package is attached to the actor's quest alias as an ALPC the engine
    can never select it and the package silently never runs.

    Nehrim's MQ00 is the visible case: Celebro stops following the player
    because MQ00CalebroPackage04 — added by INFO 0x11D3, which is gated
    `GetIsID Celebro02` — was on no actor at all.
    """
    from tes5_import.packages.aliases import (PackagePlan,
                                          build_script_assigned_packages)

    # INFO gated on GetIsID (func 72) -> Celebro02 (0x11C7), forcing Package04.
    getisid = struct.pack('<BBBBfIIIiI', 0, 0, 0, 0, 1.0,
                          72, 0x000011C7, 0, 0, 0xFFFFFFFF)
    getstage = struct.pack('<BBBBfIIIiI', 0x60, 0, 0, 0, 20.0,
                           58, 0x00000811, 0, 0, 0xFFFFFFFF)
    by_type = {
        'PACK': [{'FormID': '000011DD', 'EditorID': 'MQ00CalebroPackage04',
                  'Condition[0].Raw': getstage.hex()}],
        'QUST': [{'FormID': '00000811', 'EditorID': 'MQ00'}],
        'NPC_': [{'FormID': '000011C7', 'EditorID': 'Celebro02'}],
        'ACHR': [{'FormID': '000011CA', 'EditorID': 'Celebro2Ref',
                  'NAME': '000011C7'}],
        'INFO': [{'FormID': '000011D3', 'Condition[0].Raw': getisid.hex(),
                  'ResultScript':
                      'SetStage MQ00 20\r\nAddScriptPackage '
                      'MQ00CalebroPackage04'}],
    }
    fid_to_edid = {0x000011DD: 'MQ00CalebroPackage04',
                   0x000011C7: 'Celebro02', 0x000011CA: 'Celebro2Ref'}

    assigned = build_script_assigned_packages(by_type, fid_to_edid)
    assert assigned.get(0x000011DD) == {0x000011C7}, \
        'the INFO speaker (GetIsID) is who the bare call acts on'

    plan = PackagePlan()
    plan.build(by_type, {0x00000811}, {}, None, assigned)
    # The package hangs off the SPEAKER'S PLACED REF, which is what an alias
    # fills — not the base actor.
    assert plan.quest_packages[0x00000811][0x000011CA] == [0x000011DD]
    assert 0x000011CA in plan.needed_aliases[0x00000811]


def test_every_placed_copy_gets_its_quest_package():
    """A base placed three times carries its quest package on all three aliases (Nehrim's exit trolls).

    See: docs/commentary/tes5_import_package.md#every-placed-copy-gets-its-quest-package
    """
    getstage = struct.pack('<BBBBfIIIiI', 0x60, 0, 0, 0, 35.0,
                           58, 0x00000811, 0, 0, 0xFFFFFFFF)
    refs = ('00001E9D', '00001E9F', '001F3562')
    by_type = {
        'PACK': [{'FormID': '001AAEEC', 'EditorID': 'MQ00TrollTravel',
                  'Condition[0].Raw': getstage.hex()}],
        'QUST': [{'FormID': '00000811', 'EditorID': 'MQ00'}],
        'CREA': [{'FormID': '00001E9C', 'EditorID': 'MQ00troll01Ausgang',
                  'AIPackageCount': '1', 'AIPackage[0]': '001AAEEC'}],
        'ACRE': [{'FormID': r, 'NAME': '00001E9C'} for r in refs],
    }
    plan = PackagePlan()
    plan.build(by_type, {0x00000811}, {}, None, {})
    for ref in refs:
        assert plan.quest_packages[0x00000811][int(ref, 16)] == [0x001AAEEC], ref
        assert int(ref, 16) in plan.needed_aliases[0x00000811]


def test_commented_out_addscriptpackage_is_not_resurrected():
    """A disabled call must stay disabled.

    The export escapes script newlines/tabs as the LITERAL sequences \r\n and
    \t, so a `;` comment runs to the escaped newline rather than a real one.
    Scanning the raw text treats every commented-out call as live — Nehrim's
    StartCelleTrigZonePlayerStoryvar01SCRIPT carries
    `;\tCelebroRef.AddScriptPackage, ...`, and attaching it would resurrect
    content the author deliberately cut. The escaped `\t` also has to be
    resolved or the ref name is captured as `tCelebroRef` and resolves to
    nothing.
    """
    from tes5_import.packages.aliases import build_script_assigned_packages

    by_type = {'SCPT': [{
        'FormID': '00001111', 'EditorID': 'S',
        'SCTX': 'scn S\r\n;\tCelebroRef.AddScriptPackage, Pkg\r\n'
                '\tCelebroRef.AddScriptPackage, LivePkg\r\n',
    }]}
    fid_to_edid = {0x00000D91: 'CelebroRef', 0x00000E9D: 'Pkg',
                   0x00000E9E: 'LivePkg'}
    assigned = build_script_assigned_packages(by_type, fid_to_edid)
    assert 0x00000E9D not in assigned, 'commented-out call was resurrected'
    assert assigned.get(0x00000E9E) == {0x00000D91}, \
        'the live call on the next line must still resolve (tab-stripped)'


def test_cross_cell_follow_stays_follow_not_escort():
    """A TES4 Follow whose PLDT is in ANOTHER cell must stay Follow.

    A Follow carrying a destination becomes Skyrim's FollowTo so the
    package can ARRIVE and fire OnPackageEnd (CGEmperorToMarkerB ends
    CharacterGen stage 16) while still trailing its target. But the
    destination is a goal, and there is no navmesh route between two
    interiors — so a cross-cell one leaves the actor unable to move.

    Verified live on Nehrim MQ00 (2026-08-17): Celebro stands in StartCelle,
    MQ00CelebroPosition01 is in SchattenrufMinePart01, and he moved 5 units in
    6 seconds with the alias filled, condition passing, SpeedMult 100 and
    Paralysis 0.

    The split is authored: same-cell destinations are the arrival-driven ones
    (9 in Oblivion); cross-cell ones are "follow me elsewhere" quests by name
    (MQ16MartinFollowPCToPalace, MG01ErthorFollowPlayer, FGD07AjumFollow).
    """
    from tes5_import.packages.converter import _choose, PackContext, T4_FOLLOW
    from tes5_import.packages.templates import ESCORT, FOLLOW, FOLLOW_TO

    rec = {'Signature': 'PACK', 'FormID': '00000E9D',
           'EditorID': 'MQ00CalebroPackage02', 'PKDT.Type': str(T4_FOLLOW),
           'PKDT.Flags': '8192', 'PLDT.Type': '0',
           'PLDT.Location': '000010D1', 'PLDT.Radius': '0',
           'PTDT.Type': '0', 'PTDT.Target': '00000014', 'PTDT.Count': '200'}

    cross = PackContext(ref_cell={0x0010D1: 0x000F21},
                        pack_runner_cells={0x000E9D: {0x000B9B}})
    assert _choose(rec, cross, 0x00000E9D).t is FOLLOW, \
        'cross-cell Escort has no navmesh route; the actor never moves'

    # Same cell keeps the arrival behaviour the reroute exists for.
    same = PackContext(ref_cell={0x0010D1: 0x000B9B},
                       pack_runner_cells={0x000E9D: {0x000B9B}})
    assert _choose(rec, same, 0x00000E9D).t is FOLLOW_TO
    assert _choose(rec, PackContext(), 0x00000E9D).t is FOLLOW_TO, \
        'an unknown cell must not downgrade a package that was fine'
    horse = dict(rec, **{'PKDT.Flags': str(8192 | 0x800000)})
    assert _choose(horse, same, 0x00000E9D).t is ESCORT, \
        'FollowTo cannot ride; a Use Horse follow keeps the riding Escort'


def test_hunt_at_actor_base_becomes_a_follow_chain_nearest_first():
    """A Find at an actor BASE with several placements is a CHAIN of Follow
    packages (one per placed target, nearest the hunter first), each gated on
    the target being in the hunter's cell, enabled and alive, followed by the
    source package as the tail.

    Measured live 2026-08-18 on FGC06: with a wander-only in-cell Sandbox all
    three fighters were RUNNING their hunt package (getiscurrentpackage) and
    stayed within ~300 units of spawn; a PLDT type-4 'Object ID' location
    patched into the live package left them standing.  Skyrim seeks a
    REFERENCE (Follow) — so the chain does the seeking, and the engine walks
    it as each target dies.
    """
    from tes5_import.packages.converter import (hunt_chain_targets, PackContext,
                                            convert_PACK_records,
                                            T4_FIND, CTDA_GET_DEAD,
                                            CTDA_GET_DISABLED,
                                            CTDA_GET_IN_SAME_CELL)
    from tes5_import.packages.templates import FOLLOW, SANDBOX
    from tes5_import.base.text_reader import set_formid_index_offset
    set_formid_index_offset(1)
    try:
        rec = {'Signature': 'PACK', 'FormID': '000292CD',
               'EditorID': 'FGC06RiennaGoblinHunt', 'RecordFlags': '0',
               'PKDT.Type': str(T4_FIND), 'PKDT.Flags': '4096',
               'PTDT.Type': '1', 'PTDT.Target': '0002888E',
               'PTDT.Count': '10', 'ConditionCount': '1',
               # GetStage(FGC06Courier) >= 30
               'Condition[0].Raw': '600000000000f0413a0000008e7f0200'
                                   '0000000000000000'}
        far, near, mid = 0x01048F45, 0x010288A4, 0x01048F41
        ctx = PackContext(
            base_sig={0x02888E: 'CREA'},
            base_placements={0x02888E: ((far, 0x028869), (near, 0x028869),
                                        (mid, 0x028869))},
            interior_cells={0x028869},
            pack_runner_refs={0x0292CD: {0x0288AA}},
            actor_pos={0x0288AA: (1295.0, 7.0, 2.0),
                       0x048F45: (3378.0, 1143.0, -345.0),
                       0x0288A4: (2560.0, 224.0, -352.0),
                       0x048F41: (2552.0, 400.0, -341.0)},
            pack_runner_cells={0x0292CD: {0x028869}})
        assert hunt_chain_targets(rec, ctx, 0x010292CD) == [near, mid, far], \
            'nearest to the hunter first'

        ctx.hunt_chains = {0x010292CD: [(0x01F00001, near), (0x01F00002, mid),
                                        (0x01F00003, far)]}
        recs = convert_PACK_records(rec, ctx)
        assert len(recs) == 4, 'three seek links + the source tail'
        # Every link is a Follow of its target under the source's gates plus
        # the three target gates.
        for k, (b, ref) in enumerate(zip(recs[:3], (near, mid, far)), 1):
            subs = _subrecords(b)
            assert struct.unpack('<I', b[12:16])[0] == 0x01F00000 + k
            assert _first(subs, 'EDID').rstrip(b'\0') == \
                f'FGC06RiennaGoblinHuntSeek{k:02d}'.encode()
            pkcu = struct.unpack('<III', _first(subs, 'PKCU'))
            assert pkcu[1] == FOLLOW.formid
            ctdas = [d for s, d in subs if s == 'CTDA']
            funcs = [struct.unpack_from('<H', d, 8)[0] for d in ctdas]
            assert funcs[0] == 58, 'the source GetStage gate is kept'
            assert funcs[1:] == [CTDA_GET_IN_SAME_CELL, CTDA_GET_DISABLED,
                                 CTDA_GET_DEAD]
            # GetInSameCell(target) runs on the hunter; the other two run ON
            # the target reference (RunOn 2 + reference).
            assert struct.unpack_from('<I', ctdas[1], 12)[0] == ref
            for d in ctdas[2:]:
                run_on, reference = struct.unpack_from('<II', d, 20)
                assert (run_on, reference) == (2, ref)
                assert struct.unpack_from('<f', d, 4)[0] == 0.0
            ptda = struct.unpack('<iIi', _first(subs, 'PTDA'))
            assert ptda == (0, ref, 0), 'Follow THIS placed goblin'
        tail = _subrecords(recs[3])
        assert struct.unpack('<III', _first(tail, 'PKCU'))[1] == SANDBOX.formid
    finally:
        set_formid_index_offset(0)


def test_hunt_chain_runs_ahead_of_its_source_on_alias_and_pkid_lists():
    from tes5_import.packages.actor_wiring import (npc_packages, set_package_chains,
                                      set_quest_packages)
    plan = PackagePlan()
    plan.owner_quest[0x0100AAAA] = 0x01000900
    plan.quest_packages[0x01000900] = {0x01000BB1: [0x0100AAAA, 0x0100AAAB]}
    plan.expand_packages({0x0100AAAA: [0x0100C001, 0x0100C002]})
    assert plan.quest_packages[0x01000900][0x01000BB1] == \
        [0x0100C001, 0x0100C002, 0x0100AAAA, 0x0100AAAB]
    assert plan.owner_quest[0x0100C001] == 0x01000900

    set_quest_packages(())
    set_package_chains({0x0100DDDD: [0x0100E001]})
    try:
        assert npc_packages([0x0100DDDD, 0x0100DDDE]) == \
            [0x0100E001, 0x0100DDDD, 0x0100DDDE]
    finally:
        set_package_chains({})


def test_quest_only_actor_holds_in_place():
    """An NPC with no package, or whose every package is quest-owned, stands where it is; others keep the sandbox list.

    See: docs/commentary/tes5_import_package.md#quest-only-actors-hold-in-place
    """
    from tes5_import.packages.actor_wiring import (DPLT_NPC_LIST, default_package_list,
                                                   set_quest_packages, set_stand_still_list)
    set_quest_packages({0x011EF2D5, 0x010011DD})
    set_stand_still_list(0x01ABCDEF)
    try:
        assert default_package_list([0x011EF2D5], DPLT_NPC_LIST) == 0x01ABCDEF
        assert default_package_list([0x011EF2D5, 0x01000D95], DPLT_NPC_LIST) == DPLT_NPC_LIST
        assert default_package_list([], DPLT_NPC_LIST) == 0x01ABCDEF
    finally:
        set_quest_packages(())
        set_stand_still_list(0)


def _pkdt_flags(rec: dict, ctx) -> int:
    """The PKDT flags convert_PACK writes for `rec`."""
    return struct.unpack_from('<I', _first(_subrecords(convert_PACK(rec, ctx)), 'PKDT'))[0]


def test_an_armed_force_greet_drops_once_per_day():
    """Ocato's MQ16OcatoToTempleEND: its armed faction gates it, so Once Per Day is not written.

    See: docs/commentary/tes5_import_package.md#a-completion-gate-replaces-once-per-day
    """
    rec = _pack(0, **{'PKDT.Flags': 0x2404, 'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 150})
    armed = PackContext()
    armed.done_latches[0x00001000] = (b'', b'CTDA')
    assert _pkdt_flags(rec, PackContext()) & 0x400
    assert not _pkdt_flags(rec, armed) & 0x400


def test_a_force_greet_never_holds_its_actor():
    """Melvin's MQ09MelvinAnsprechenSpieler drops Continue If PC Near; a Find of another actor keeps it.

    See: docs/commentary/tes5_import_package.md#a-force-greet-never-holds-its-actor
    """
    find = {'PKDT.Flags': 0x604, 'PTDT.Type': 0, 'PTDT.Count': 0}
    assert not _pkdt_flags(_pack(0, **find, **{'PTDT.Target': '00000014'}), PackContext()) & 0x200
    assert _pkdt_flags(_pack(0, **find, **{'PTDT.Target': '00001234'}), PackContext()) & 0x200


def test_a_script_variable_ends_the_package_it_picks():
    """MQ09MelvinBeiWolff (own state == 18) drops Continue If PC Near; one picked by a stage keeps it."""
    by_state = {'ConditionCount': 1, 'Condition[0].Raw': '00000000000090413500000082331d000100000000000000'}
    by_stage = {'ConditionCount': 1, 'Condition[0].Raw': '00000000000020423a000000c93b1d000000000000000000'}
    assert not _pkdt_flags(_pack(6, **{'PKDT.Flags': 0x206}, **by_state), PackContext()) & 0x200
    assert _pkdt_flags(_pack(6, **{'PKDT.Flags': 0x206}, **by_stage), PackContext()) & 0x200


def _pkdt_interrupt(rec: dict) -> int:
    """The PKDT interrupt flags convert_PACK writes for `rec`."""
    return struct.unpack_from('<H', _first(_subrecords(convert_PACK(rec, PackContext())), 'PKDT'), 8)[0]


def test_a_fallout_package_writes_its_authored_behavior_flags(monkeypatch):
    """CG02AmataGreetPlayerBeginning chooses its behaviors, and chose none; a package that does not choose allows all.

    TES4 greets and converses from any package that does not skip fallout behavior.

    See: docs/commentary/tes5_import_package.md#fallout-behavior-flags
    """
    fields = {'PKDT.Flags': 4096, 'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 150}
    assert _pkdt_interrupt(_pack(0, **fields)) == 0xFEF0
    assert _pkdt_interrupt(_pack(6)) == 0x43
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    assert _pkdt_interrupt(_pack(0, **fields, **{'PKDT.Behavior': 0})) == 0xFE4C
    assert _pkdt_interrupt(_pack(6, **{'PKDT.Flags': 4096, 'PKDT.Behavior': 0xCD03})) == 0x47
    assert _pkdt_interrupt(_pack(12, **{'PKDT.Behavior': 0})) == 0xF7


def test_a_fallout_use_weapon_package_fires_at_its_target_two(monkeypatch):
    """MQ11PrimeToGatePKG02bus01: UseWeapon at its place, the PTD2 reference as target, PKW3's bursts.

    See: docs/commentary/tes5_import_package.md#fallout-use-weapon
    """
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    rec = _pack(16, **{'PLDT.Type': 0, 'PLDT.Location': '000AE23D', 'PLDT.Radius': 1500,
                       'PTDT.Type': 1, 'PTDT.Target': '00033FE2', 'PTDT.Count': 0,
                       'PTD2.Type': 0, 'PTD2.Target': '0007902E', 'PTD2.Count': 0,
                       'PKW3.Flags': 0, 'PKW3.FireRate': 0, 'PKW3.FireCount': 0, 'PKW3.Bursts': 3,
                       'PKW3.ShotsMin': 1, 'PKW3.ShotsMax': 6, 'PKW3.PauseMin': 1.0, 'PKW3.PauseMax': 2.0})
    subs = _subrecords(convert_PACK(rec, PackContext()))
    assert struct.unpack_from('<I', _first(subs, 'PKCU'), 4)[0] == 0x0001C338
    targets = [struct.unpack('<iIi', d) for s, d in subs if s == 'PTDA']
    assert targets[1][:2] == (0, 0x7902E) and targets[2][:2] == (0, 0x7902E)
    assert [struct.unpack('<iIi', d) for s, d in subs if s == 'PLDT'][1] == (0, 0xAE23D, 1500)
    prime = PackContext(pack_runner_refs={0x1000: {0x5FD25}}, ref_base_sig={0x5FD25: 'CREA'})
    subs = _subrecords(convert_PACK(rec, prime))
    assert struct.unpack_from('<I', _first(subs, 'PKCU'), 4)[0] == 0x0004F750
    ptda = [struct.unpack('<iIi', d) for s, d in subs if s == 'PTDA']
    assert ptda[0][0] == 1 and ptda[0][1] & 0xFFFFFF == 0x33FE2 and ptda[1][:2] == (0, 0x7902E)


class _PoolWriter:
    """Just enough PluginWriter for a generated pool: one id per key, every record kept."""

    def __init__(self):
        self.records, self.ids = [], {}

    def derive_formid(self, site: str, key) -> int:
        """A stand-in id per (site, key)."""
        return self.ids.setdefault((site, repr(key)), 0x01000100 + len(self.ids))

    def add_record(self, sig: str, data: bytes) -> None:
        """Keep the record."""
        self.records.append((sig, data))


def test_a_scripted_use_weapon_slot_shoots_from_its_spot_alias_at_its_target_alias(monkeypatch):
    """Prime's `useWeapon ... 3 0 0 1`: UseWeaponCreature at alias 1, firing at alias 2; three aliases per slot.

    See: docs/commentary/script_convert.md#useweapon-is-a-package
    """
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    writer = _PoolWriter()
    write_use_weapon_quest(writer, {'mq11ldprimeref|libertyprimelaser|3|0|0|1|0': (0, 1)},
                           {'ACRE': [{'EditorID': 'MQ11LDPrimeREF'}],
                            'WEAP': [{'EditorID': 'LibertyPrimeLaser', 'FormID': '00033FE2'}]})
    (pack_sig, pack), (quest_sig, quest) = writer.records
    assert (pack_sig, quest_sig) == ('PACK', 'QUST')
    subs = _subrecords(pack)
    assert struct.unpack_from('<I', _first(subs, 'PKCU'), 4)[0] == 0x0004F750
    assert [struct.unpack('<iIi', d) for s, d in subs if s == 'PLDT'] == [(8, 1, 0)]
    ptda = [struct.unpack('<iIi', d) for s, d in subs if s == 'PTDA']
    assert ptda[0][::2] == (1, 0) and ptda[0][1] & 0xFFFFFF == 0x33FE2 and ptda[1] == (4, 2, 0)
    assert [s for s, _ in _subrecords(quest)].count('ALST') == 3


def _conversation_locations(ltype: int, monkeypatch) -> list:
    """(type, place, radius) of each location input CG02DadToInsideTargetRange writes, its PLDT type set to `ltype`."""
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    rec = _pack(15, **{'PKDT.Flags': 4096, 'PLDT.Type': ltype, 'PLDT.Location': '000304DC', 'PLDT.Radius': 0,
                       'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 150,
                       'PKDD.Topic': '00000000', 'PKDD.Type': 'Conversation'})
    return [struct.unpack('<iIi', d) for s, d in _subrecords(convert_PACK(rec, PackContext())) if s == 'PLDT']


def test_a_player_conversation_placed_at_a_reference_triggers_near_it(monkeypatch):
    """At a reference: trigger within radius + reach of it; another location type keeps the default.

    See: docs/commentary/tes5_import_package.md#placed-player-conversation
    """
    assert _conversation_locations(0, monkeypatch)[:2] == [(0, 0x304DC, 0), (0, 0x304DC, 150)]
    assert _conversation_locations(2, monkeypatch)[1] == (2, 0, 1000)


def _vmad(record: bytes) -> bytes:
    """The VMAD subrecord's bytes of a packed PACK, or b'' without one."""
    return next((d for s, d in _subrecords(record) if s == 'VMAD'), b'')


def test_a_force_greet_holds_the_exit_on_begin():
    """A Find of the player opens a conversation the source forced: its OnBegin arms the exit hold.

    See: docs/commentary/tes_runtime_dialogue.md#no-exit-while-choices-are-offered
    """
    greet = _pack(0, **{'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 150})
    walk = _pack(0, **{'PTDT.Type': 2, 'PTDT.Target': '00000014', 'PTDT.Count': 1})
    vmad = _vmad(convert_PACK(greet, PackContext()))
    assert b'TES4_ForceGreetHold' in vmad and b'Fragment_0' in vmad
    assert _vmad(convert_PACK(walk, PackContext())) == b''


def test_a_find_around_the_player_seeks_anywhere():
    """No location, or one around the player, puts the trigger on the player; a place elsewhere keeps the default."""
    from tes5_import.packages.converter import NPC_NEAR_RADIUS
    anywhere = struct.pack('<iIi', 0, 0x14, int(NPC_NEAR_RADIUS))

    def seeks(**place):
        """Does a Find of the player with this location carry the anywhere trigger?"""
        rec = _pack(0, **{'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 0, **place})
        return anywhere in convert_PACK(rec, PackContext())

    assert seeks()
    assert seeks(**{'PLDT.Type': 0, 'PLDT.Location': '00000014', 'PLDT.Radius': 200})
    assert not seeks(**{'PLDT.Type': 0, 'PLDT.Location': '00019AB0', 'PLDT.Radius': 2048})
    assert not seeks(**{'PLDT.Type': 2, 'PLDT.Location': '00000000', 'PLDT.Radius': 4000})


def test_hold_fragment_sits_beside_the_done_fragment():
    """An armed force greet and a StartConversation slot carry Fragment_Hold OnBegin; a flee slot does not."""
    from tes5_import.dialogue.force_greets import pool_package
    from tes5_import.packages.converter import force_greet_inputs, build_pkdt
    from tes5_import.packages.hosts import armed_gate
    held, plain = armed_gate(0x01000F00, hold=True)[0], armed_gate(0x01000F00)[0]
    assert b'Fragment_Hold' in held and b'Fragment_Hold' not in plain
    pkdt = build_pkdt(0, SPEED_RUN, 0)
    slot = pool_package('Slot', 0x01000F01, 0, 0x01000F02, force_greet_inputs((1, 0)), pkdt, hold=True)
    flee = pool_package('Flee', 0x01000F03, 0, 0x01000F02, force_greet_inputs((1, 0)), pkdt)
    assert b'Fragment_Hold' in _vmad(slot) and b'Fragment_Hold' not in _vmad(flee)


def test_a_scripted_speaker_comes_as_near_as_the_source_and_the_engine_allow():
    """See: docs/commentary/tes5_import_package.md#how-near-the-speaker-comes"""
    from tes5_import.dialogue.force_greets import _package
    assert struct.pack('<4sHiIi', b'PLDT', 12, 0, 0x14, 200) in _package('P', 0x01000F01, 0, 0x01000F02, (1, 0))


def test_forced_greet_pool_outranks_the_package_host():
    """A script's StartConversation slot (pool) beats the actor's own list on the host (SE03A Kiliban).

    See: docs/commentary/tes5_import_package.md#package-hosts
    """
    from tes5_import.dialogue import force_greets
    from tes5_import.packages import hosts
    assert force_greets.POOL_PRIORITY == 100
    assert hosts.HOST_PRIORITY < force_greets.POOL_PRIORITY


def test_a_force_greet_no_quest_decides_opens_hello(monkeypatch):
    """Haskill's summon force-greet (greetings in 17 quests, a spell forces it) opens Hello, not nothing."""
    from types import SimpleNamespace
    from tes5_import.dialogue import converter as dialogue
    from tes5_import.dialogue.force_greets import HELLO
    from tes5_import.packages import converter
    blob = lambda fid: (b'PACK' + struct.pack('<4I', 14, 0, fid, 0) + b'\0' * 4
                        + b'PDTO' + struct.pack('<H2I', 8, 0, 0))
    writer = SimpleNamespace(_top_groups={'PACK': [blob(0x01000A01), blob(0x01000A02)]})
    monkeypatch.setattr(converter, '_FORCEGREET_PENDING', {0x01000A01: None, 0x01000A02: 0x01000B00})
    monkeypatch.setattr(dialogue, 'GREET_TOPIC_BY_QUEST', {0x01000B00: 0x01000C00})
    assert converter.patch_forcegreet_topics(writer) == 2
    undecided, decided = writer._top_groups['PACK']
    assert struct.unpack_from('<2I', undecided, 30) == HELLO
    assert struct.unpack_from('<2I', decided, 30) == (0, 0x01000C00)


def test_a_force_greet_outranked_by_another_greeting_quest_opens_the_pool(monkeypatch):
    """Harkness (FO3): his greet is gated on DialogueRivetCity (25), and MQ03 (60) owns his gangplank greeting.

    See: docs/commentary/tes5_import_package.md#a-force-greet-opens-the-greeting-pool
    """
    from types import SimpleNamespace
    from tes5_import.dialogue import converter as dialogue
    from tes5_import.dialogue.force_greets import HELLO
    from tes5_import.packages import converter
    from tes5_import.packages.greet_topic import GreetTopics
    topics = GreetTopics.__new__(GreetTopics)
    topics.lines = {0x156AA: [(0x1D572, []), (0x14E89, [])]}
    topics.base_of, topics.priority = {}, {0x1D572: 25, 0x14E89: 60}
    assert topics.outranked(0x1D572, [0x156AA]) and not topics.outranked(0x14E89, [0x156AA])
    blob = (b'PACK' + struct.pack('<4I', 14, 0, 0x01000A01, 0) + b'\0' * 4 + b'PDTO' + struct.pack('<H2I', 8, 0, 0))
    writer = SimpleNamespace(_top_groups={'PACK': [blob]})
    monkeypatch.setattr(converter, '_FORCEGREET_PENDING', {0x01000A01: 0x0101D572})
    monkeypatch.setattr(converter, '_FORCEGREET_POOLED', {0x01000A01})
    monkeypatch.setattr(dialogue, 'GREET_TOPIC_BY_QUEST', {0x0101D572: 0x01000C00})
    assert converter.patch_forcegreet_topics(writer) == 1
    assert struct.unpack_from('<2I', writer._top_groups['PACK'][0], 30) == HELLO


def test_a_force_greet_that_can_fire_again_rests_after_its_greeting():
    """Without Once Per Day a force greet rests on its own global (SE06 Arctus); with it, or a walk, it does not.

    See: docs/commentary/tes5_import_package.md#a-force-greet-rests-after-its-greeting
    """
    from tes5_import.packages.done_latch import latch_condition, rest_vmad, rests_after_greeting
    greet = _pack(0, **{'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 150})
    daily = _pack(0, **{'PKDT.Flags': 0x400, 'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 150})
    walk = _pack(0, **{'PTDT.Type': 2, 'PTDT.Target': '00000014', 'PTDT.Count': 1})
    assert rests_after_greeting(greet) and not rests_after_greeting(daily) and not rests_after_greeting(walk)
    from tes5_import.base.text_reader import get_formid
    ctx = PackContext()
    ctx.done_latches[get_formid(greet, 'FormID')] = (rest_vmad(0x01000F10), latch_condition(0x01000F10))
    packed = convert_PACK(greet, ctx)
    vmad = _vmad(packed)
    assert b'TES4_ForceGreetRest' in vmad and b'Fragment_Hold' in vmad
    gates = [d for s, d in _subrecords(packed) if s == 'CTDA' and struct.unpack('<I', d[4:8])[0] == 0x01000F10]
    assert len(gates) == 1


def test_a_daily_force_greet_latches_on_completion_and_holds_its_exit(monkeypatch):
    """CGBaurusGreetPlayer (Once Per Day, quest-gated): the latch replaces the engine flag a cut-off run spends.

    See: docs/commentary/tes5_import_package.md#once-per-day-completion-latch
    """
    from tes5_import.base.text_reader import get_formid
    from tes5_import.packages.done_latch import latch_condition, latch_vmad
    from tes5_import.packages.converter import latches_when_done
    daily = _pack(0, **{'PKDT.Flags': 0x1404, 'PTDT.Type': 0, 'PTDT.Target': '00000014', 'PTDT.Count': 200})
    ctx = PackContext()
    monkeypatch.setattr(ctx, 'quest_of', lambda fid: 0x01000B00)
    assert latches_when_done(daily, ctx)
    ctx.done_latches[get_formid(daily, 'FormID')] = (latch_vmad(0x01000F11, hold=True), latch_condition(0x01000F11))
    packed = convert_PACK(daily, ctx)
    vmad = _vmad(packed)
    assert b'TES4_PackageDone' in vmad and b'Fragment_Hold' in vmad
    assert not _pkdt_flags(daily, ctx) & 0x400


def test_a_gun_creature_routes_its_attack_press_to_the_gun_leaf():
    """A gun creature's ActionRightAttack tree ends in a TES4GunFire leaf on GetEquippedItemType == 12 (a gun).

    See: docs/commentary/asset_convert_falloutnv.md#creature-guns
    """
    from tes5_import.actors.creature_idles import build_creature_idles
    writer = _PoolWriter()
    build_creature_idles(writer, 'libertyprime', {'behavior_hkx': 'Actors/x/Behaviors/b.hkx', 'has_gun': True,
                                                  'has_ragdoll': True})
    leaves = [_subrecords(d) for _sig, d in writer.records]
    gun = [subs for subs in leaves if ('ENAM', b'TES4GunFire\0') in subs]
    assert len(gun) == 1
    assert struct.unpack_from('<f', _first(gun[0], 'CTDA'), 4)[0] == 12.0
    assert not [subs for subs in leaves if ('ENAM', b'bowAttackStart\0') in subs]


def test_a_caster_that_blocks_casts_with_the_left_hand():
    """One ActionLeftAttack root holds the cast branch, then the guard; the right hand casts only a staff.

    See: docs/commentary/asset_convert_creature.md#cast-idle-tree
    """
    from tes5_import.actors.creature_idles import build_creature_idles
    writer = _PoolWriter()
    build_creature_idles(writer, 'wraith', {'behavior_hkx': 'Actors/x/Behaviors/b.hkx', 'has_cast': True,
                                            'has_block': True})
    idles = {_first(subs, 'EDID').rstrip(b'\0').decode(): subs for subs in
             (_subrecords(d) for _sig, d in writer.records)}
    events = {name: _first(subs, 'ENAM') for name, subs in idles.items() if ('EDID', name.encode() + b'\0') in subs
              and any(sig == 'ENAM' for sig, _d in subs)}
    assert events['TES4wraithMagicFireForget'] == b'Spell_FireForget_LH\0'
    staff = struct.pack('<fHHI', 8.0, 597, 0, 1)
    for leaf in ('AttackMagic', 'Release', 'Ready', 'Interrupt'):
        assert _first(idles[f'TES4wraithRight{leaf}'], 'CTDA')[4:16] == staff, leaf
    assert events['TES4wraithRightMagicFireForget'] == b'Spell_FireForget_RH\0'
    root, previous = struct.unpack('<II', _first(idles['TES4wraithLeftAttackBlock'], 'ANAM'))
    magic_root, first = struct.unpack('<II', _first(idles['TES4wraithLeftAttackMagic'], 'ANAM'))
    assert root == magic_root and first == 0
    assert previous == writer.derive_formid('CREA_IDLE', 'TES4wraithLeftAttackMagic')
    assert 'TES4wraithLeftAttackBlockRoot' not in idles


def _idle_events(clips):
    """{idle suffix: ENAM event} of a goblin rig with these clips."""
    from tes5_import.actors.creature_idles import build_creature_idles
    writer = _PoolWriter()
    build_creature_idles(writer, 'goblin', {'behavior_hkx': 'Actors/x/Behaviors/b.hkx', 'clips': clips})
    rows = [_subrecords(d) for _sig, d in writer.records]
    return {_first(subs, 'EDID').rstrip(b'\0').decode()[len('TES4goblin'):]:
            b''.join(d for sig, d in subs if sig == 'ENAM').rstrip(b'\0').decode() for subs in rows}


def test_a_weapon_is_drawn_sheathed_and_swapped_by_its_own_clip():
    """Draw, sheathe and force-equip each reach the held weapon's clip; the bare stance follows the armed one.

    See: docs/commentary/asset_convert_creature.md#equip-clips
    """
    got = _idle_events(['Equip_OneH', 'Unequip_OneH', 'Equip_Bow', 'Unequip_Bow'])
    for swap, verb in (('Draw', 'equipStart'), ('Sheathe', 'unequipStart'), ('Swap', 'equipStart')):
        assert [got[f'{swap}{leaf}'] for leaf in ('OneH', 'Bow', 'Spare')] == [f'{verb}_OneH', f'{verb}_Bow', f'{verb}_OneH']
    assert (got['CombatStance'], got['DrawBare']) == ('', 'combatStanceStart')
    assert (got['CombatStanceStop'], got['SheatheBare']) == ('', 'combatStanceStop')


def test_a_bare_handed_rig_takes_its_stance_at_the_root():
    """No armed equip clip: the stance event stays on the root, with no weapon node under it."""
    got = _idle_events(['Equip_H2H', 'Unequip_H2H'])
    assert got['CombatStance'] == 'combatStanceStart' and 'DrawBare' not in got


def test_a_caster_with_a_bow_shares_the_right_hand_roots():
    """The bow leaves follow the staff leaves under one ActionRightAttack and one ActionRightRelease root."""
    from tes5_import.actors.creature_idles import build_creature_idles
    writer = _PoolWriter()
    build_creature_idles(writer, 'goblin', {'behavior_hkx': 'Actors/x/Behaviors/b.hkx', 'has_cast': True,
                                            'has_bow': True})
    rows = [_subrecords(d) for _sig, d in writer.records]
    names = [_first(subs, 'EDID').rstrip(b'\0').decode() for subs in rows]
    assert len(names) == len(set(names))
    idles = dict(zip(names, rows))
    for leaf, root, staff in (('BowAttack', 'RightAttackRoot', 'RightAttackMagic'),
                              ('BowRelease', 'RightReleaseRoot', 'RightRelease')):
        assert struct.unpack('<II', _first(idles[f'TES4goblin{leaf}'], 'ANAM')) == tuple(
            writer.derive_formid('CREA_IDLE', f'TES4goblin{name}') for name in (root, staff))


def _find_at_a_door(key: str, **more):
    """The template of a Find, at a marker, of a door locked at 100 with `key`."""
    door = {'FormID': '001CF72F', 'NAME': '00025E23', 'XLOC.Level': 100, 'XLOC.Key': key}
    ctx = PackContext(ref_base_sig={0x1CF72F: 'DOOR'}, plan=PackagePlan())
    ctx.plan.keyless_locks = keyless_locks({'REFR': [door]})
    rec = _pack(0, **{'PTDT.Type': 0, 'PTDT.Target': '001CF72F', 'PTDT.Count': 500, **more})
    b = convert_PACK(rec, ctx)
    return struct.unpack('<I', _first(_subrecords(b), 'PKCU')[4:8])[0]


def test_a_find_at_a_keyless_lock_goes_to_its_location():
    """A lock with a key, or a Find with no location, stays an Activate."""
    place = {'PLDT.Type': 0, 'PLDT.Location': '001D3380', 'PLDT.Radius': 0}
    assert _find_at_a_door('00000000', **place) == TRAVEL.formid
    assert _find_at_a_door('0001F14C', **place) == ACTIVATE.formid
    assert _find_at_a_door('00000000') == ACTIVATE.formid


def test_a_cast_package_without_count_or_place_casts_once_on_the_spot():
    """Nehrim's Arantheal: PTDT.Count 0 and no PLDT cast the teleport where he stands."""
    subs = _subrecords(convert_PACK(_pack(11, **{
        'PTDT.Type': 1, 'PTDT.Target': '001DB261', 'PTDT.Count': 0,
    }), PackContext()))
    assert struct.unpack('<iIi', _first(subs, 'PLDT')) == (12, 0, 500)
    ints = [subs[i + 1][1] for i, (sig, data) in enumerate(subs) if sig == 'ANAM' and data.rstrip(b'\0') == b'Int']
    assert [struct.unpack('<I', value)[0] for value in ints] == [1, 1]


def test_a_cast_package_is_not_held_past_an_evp():
    """A held package is reset by every `evp`, and a script that repeats it never lets the cast finish."""
    subs = _subrecords(convert_PACK(_pack(11, **{
        'PKDT.Flags': 0x200, 'PTDT.Type': 1, 'PTDT.Target': '001DB261',
    }), PackContext()))
    assert not struct.unpack_from('<I', _first(subs, 'PKDT'))[0] & 0x200


def test_a_follow_located_at_its_leader_has_no_destination():
    """The leader as the location is no place to arrive at (docs/commentary/tes5_import_package.md#a-follower-left-in-another-cell-travels)."""
    from tes5_import.packages.converter import PackContext, T4_FOLLOW, _choose
    from tes5_import.packages.templates import FOLLOW_TO

    rec = {'Signature': 'PACK', 'FormID': '001DBBC4', 'EditorID': 'Follow01', 'PKDT.Type': str(T4_FOLLOW),
           'PKDT.Flags': '0', 'PLDT.Type': '0', 'PLDT.Location': '00000014', 'PLDT.Radius': '180',
           'PTDT.Type': '0', 'PTDT.Target': '00000014', 'PTDT.Count': '180'}
    assert _choose(rec, PackContext(), 0x001DBBC4).t is not FOLLOW_TO


def test_a_follow_of_reference_alias_zero_travels_to_its_leader():
    """Alias 0 is a real target (docs/commentary/tes5_import_package.md#a-follower-left-in-another-cell-travels)."""
    from tes5_import.packages import ambush_near
    from tes5_import.packages.converter import _follow_across, build_alias_target

    ambush_near.set_ambush_template_fid(0x01000ABC)
    try:
        root, place = _follow_across(build_alias_target(0))
    finally:
        ambush_near.set_ambush_template_fid(0)
    assert root.edid == ambush_near.AMBUSH_NEAR_EDID
    assert place[8:12] == bytes(4)
    assert ambush_near.place_reference(place)[:8] == build_alias_target(0)[:8]
