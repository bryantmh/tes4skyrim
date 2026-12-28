"""Generated IDLE records: the engine action → graph event routing table.

The engine does NOT send behavior events like moveStart directly. It fires
Actor Actions (AACT: ActionMoveStart, ActionDraw, ...) and walks the IDLE
record tree parented under each action, filtered by DNAM == the actor's
root behavior graph file; the matching IDLE's ENAM string is what gets sent
to the graph (vanilla: DogMoveStart = DNAM DogBehavior.hkx, ENAM moveStart,
parent ActionMoveStart — one such set exists per creature project, 36
different MoveStart IDLEs in Skyrim.esm alone). A generated behavior file
with NO IDLE records receives NO events whatsoever: the actor translates
(movement controller works via MOVT) but plays its idle forever and never
shows attack animations — the third and final stuck-in-idle layer
(2026-07-09), after the AI-package and MOVT/iState registration fixes.

Attack events are NOT routed here: the combat controller sends the RACE's
ATKE strings directly — but only after the draw handshake (ActionDraw →
combatStanceStart in, graph replies weaponDraw out via the root-level
StartCombat/StopCombat expression-modifier pair in
asset_convert/havok/hkx_behavior.py) and only while the graph's IsAttackReady /
bEquipOK variables read 1 (vanilla initial values).  Death routes through
the DeathWait tree (DeathAnimation conditioned / Ragdoll fall-through,
vanilla dog layout) into the graph's ragdoll wrapper states.

Layouts mirror the vanilla dog set byte-for-byte (DATA group/flag bytes and
the swim IsSwimming CTDA copied verbatim from Skyrim.esm DogMoveStart/
DogSwimRoot/DogSwimStart/DogSwimStop etc.).
"""

import struct

from ..base.writer import pack_record, pack_subrecord, pack_string_subrecord

# Vanilla Skyrim.esm AACT records (master index 0 — written unremapped)
_ACTIONS = {
    'ActionMoveStart': 0x000959F8,
    'ActionMoveStop': 0x000959F9,
    'ActionMoveForward': 0x0005EDC9,
    'ActionMoveBackward': 0x0005EDCC,
    'ActionTurnLeft': 0x000959FD,
    'ActionTurnRight': 0x000959FC,
    'ActionTurnStop': 0x000959FE,
    'ActionResetGraph': 0x000D1FDE,
    'ActionStaggerStart': 0x000138D2,
    'ActionRecoil': 0x00013AF5,
    'ActionRecoilLarge': 0x00013EC8,
    'ActionIdleStop': 0x00018BA8,
    'ActionIdleStopInstant': 0x0007F8E3,
    'ActionDraw': 0x000132AF,
    'ActionSheath': 0x00046BAF,
    'ActionDeathWait': 0x0005DD59,
    'ActionSwimStateChange': 0x00013003,
    'ActionKnockDown': 0x000D1FDC,
    'ActionRagdollInstant': 0x0009BB4E,
    'ActionGetUp': 0x000D1FDD,
    'ActionIdle': 0x00013002,
    'ActionIdleWarn': 0x00098886,
    # magic / block action entry points (vanilla creature casters and
    # blockers route these through per-creature IDLE trees — see
    # _build_cast_idles/_build_block_idles)
    'ActionLeftAttack': 0x00013004,
    'ActionRightAttack': 0x00013005,
    'ActionLeftRelease': 0x00013451,
    'ActionLeftReady': 0x00013452,
    'ActionLeftInterrupt': 0x00013453,
    'ActionRightRelease': 0x00013454,
    'ActionRightReady': 0x00013455,
    'ActionRightInterrupt': 0x00013456,
    'ActionForceEquip': 0x0002ADF1,
    'ActionBlockAnticipate': 0x000193CE,
    'ActionBlockHit': 0x00013AF4,
}

# (edid suffix, graph event, action, vanilla-dog DATA hex)
_LEAVES = [
    ('MoveStart', 'moveStart', 'ActionMoveStart', '000000C10000'),
    ('MoveStop', 'moveStop', 'ActionMoveStop', '000000C10000'),
    ('MoveForward', 'moveForward', 'ActionMoveForward', '000000800000'),
    ('MoveBackward', 'moveBackward', 'ActionMoveBackward', '000000800000'),
    ('TurnLeft', 'turnLeft', 'ActionTurnLeft', '000000000000'),
    ('TurnRight', 'turnRight', 'ActionTurnRight', '000000000000'),
    ('TurnStop', 'turnStop', 'ActionTurnStop', '000000000000'),
    ('ResetGraph', 'returnToDefault', 'ActionResetGraph', '000000410000'),
    ('Stagger', 'staggerStart', 'ActionStaggerStart', '0000003F0000'),
    ('Recoil', 'recoilStart', 'ActionRecoil', '000000000000'),
    ('RecoilLarge', 'recoilLargeStart', 'ActionRecoilLarge', '0000003F0000'),
    ('IdleStop', 'IdleStop', 'ActionIdleStop', '0000001B0000'),
    ('IdleStopInstant', 'IdleStop', 'ActionIdleStopInstant', '000000650000'),
    ('CombatStance', 'combatStanceStart', 'ActionDraw', '000000110000'),
    ('CombatStanceStop', 'combatStanceStop', 'ActionSheath',
     '000000200000'),
    # death is handled by the DeathWait TREE below (DeathAnimation/Ragdoll —
    # Oblivion creatures have no death anims, the ragdoll IS the death)
    ('Knockdown', 'Ragdoll', 'ActionKnockDown', '000000630000'),
    ('RagdollInstant', 'RagdollInstant', 'ActionRagdollInstant',
     '000000740000'),
    ('GetUp', 'GetUpBegin', 'ActionGetUp', '000000720000'),
]

#: Leaves whose event only a ragdoll graph handles; written without ENAM otherwise (build_creature_idles).
_RAGDOLL_ONLY_LEAVES = {'Knockdown', 'RagdollInstant', 'GetUp'}

# IsSwimming == 1 condition, verbatim from vanilla DogSwimStart
_SWIM_CTDA = bytes.fromhex(
    '000F8B000000803FB900933300000000000000000000000000000000FFFFFFFF')
# Aware-vocal DATA bytes, verbatim from vanilla WolfIdleWarn.
#
# NEVER add an IDLE record under ActionIdle (0x00013002) for these graphs:
# it sends the actor into an engine-tracked dynamic idle whose lifecycle our
# minimal graphs do not complete, and every creature stopped walking and
# floated in its idle (2026-08-07). Vanilla parents its vocal idles
# (WolfIdleHowl) under per-creature NonCombatIdle chains with graph-side
# idle handling we do not generate yet.
_VOCAL_WARN_DATA = bytes.fromhex('000000000000')
_SWIM_DATA = bytes.fromhex('0000003F0000')
#: DATA of vanilla's DraugrDraw and DraugrWeaponRightHandForceEquip.
_WEAPON_NODE_DATA = bytes.fromhex('000000000000')
# vanilla DogDeathWait conditions (verbatim) — gate the DeathAnimation
# branch; when false the walk falls through to the Ragdoll sibling
_DEATH_ANIM_CTDAS = [bytes.fromhex(
    '00AC8D00000000004402B92000000000000000000000000000000000FFFFFFFF'),
    bytes.fromhex(
    '00AC8D00000000003901B92000000000000000000000000000000000FFFFFFFF')]
_DEATH_ROOT_DATA = bytes.fromhex('000000000000')
_DEATH_ANIM_DATA = bytes.fromhex('000000730000')
_DEATH_RAGDOLL_DATA = bytes.fromhex('000000740000')


def _idle(writer, edid: str, dnam: str, enam: str, parent: int,
          previous: int, data: bytes, ctda=None) -> int:
    """One IDLE record (subrecord order: EDID CTDA* DNAM ENAM ANAM DATA);
    ANAM = (parent, previous sibling). ctda: bytes or list of bytes.
    Returns the new FormID."""
    # `edid` is TES4<folder><suffix> from the _LEAVES constant — a stable
    # name, not an ordinal, so it keys the derived id directly.
    fid = writer.derive_formid('CREA_IDLE', edid)
    subs = pack_string_subrecord('EDID', edid)
    for c in ([ctda] if isinstance(ctda, bytes) else (ctda or [])):
        subs += pack_subrecord('CTDA', c)
    subs += pack_string_subrecord('DNAM', dnam)
    if enam:
        subs += pack_string_subrecord('ENAM', enam)
    subs += pack_subrecord('ANAM', parent.to_bytes(4, 'little')
                           + previous.to_bytes(4, 'little'))
    subs += pack_subrecord('DATA', data)
    writer.add_record('IDLE', pack_record('IDLE', fid, 0, subs))
    return fid


# CTDA function indices (xEdit wbDefinitionsTES5 condition table) used by
# the vanilla cast/block IDLE trees. Casting source enum: 0 Left, 1 Right.
_FN_GET_WANT_BLOCKING = 0
_FN_HAS_EQUIPPED_SPELL = 570
_FN_GET_CURRENT_CASTING_TYPE = 571
_FN_GET_EQUIPPED_ITEM_TYPE = 597
_FN_IS_WEAPON_OUT = 101
_FN_IS_SWIMMING = 185
_FN_GET_REPLACED_ITEM_TYPE = 664
_CASTING_TYPE_FIRE_FORGET = 1.0
_ITEM_TYPE_SPELL = 9.0
#: CTDA type bytes: `!=`, and `==` ORed with the next condition.
_NOT_EQUAL, _EQUAL_OR = 0x20, 0x01
_RIGHT_HAND = 1
_ITEM_TYPE_STAFF = 8.0


def _ctda(func: int, value: float, param1: int = 0, kind: int = 0) -> bytes:
    """One 32-byte CTDA: `func(param1) == value`, run on subject; `kind` is its operator and OR byte."""
    return struct.pack('<B3xfHHIIIIi', kind, value, func, 0, param1, 0, 0, 0,
                       -1)


#: Equip state suffix -> the GetEquippedItemType values it draws, in the order the leaves are tried.
_STANCE_ITEM_TYPES = {'OneH': (1, 2, 3, 4), 'TwoH': (5, 6), 'Bow': (7,), 'Staff': (8,), 'Gun': (12,)}

#: (suffix, ENAM verb, conditions before the weapon test): how each action reaches an equip state.
_WEAPON_SWAPS = (
    ('Draw', 'equipStart', [_ctda(_FN_IS_SWIMMING, 0.0)]),
    ('Sheathe', 'unequipStart', [_ctda(_FN_IS_SWIMMING, 0.0)]),
    ('Swap', 'equipStart', [_ctda(_FN_IS_WEAPON_OUT, 1.0),
                            _ctda(_FN_GET_REPLACED_ITEM_TYPE, -1.0, _RIGHT_HAND, _NOT_EQUAL)]),
)


def _build_weapon_idles(writer, base: str, dnam: str, swap: str, root: int, states: set) -> int:
    """One of _WEAPON_SWAPS under `root`: a node for an armed right hand, a leaf per weapon stance.

    The last leaf serves a weapon whose stance the rig has no clip for.
    Returns the node's FormID, the previous sibling of whatever follows it; 0
    for a rig with no such clip.
    See: docs/commentary/asset_convert_creature.md#equip-clips
    """
    verb, gates = next((v, c) for name, v, c in _WEAPON_SWAPS if name == swap)
    prefix = 'Equip_' if verb == 'equipStart' else 'Unequip_'
    own = [stance for stance in _STANCE_ITEM_TYPES if prefix + stance in states]
    spare = next(iter(own), 'H2H' if prefix + 'H2H' in states else None)
    if spare is None:
        return 0
    node = _idle(writer, f'{base}{swap}Weapon', dnam, '', root, 0, _WEAPON_NODE_DATA, ctda=gates + [
        _ctda(_FN_GET_EQUIPPED_ITEM_TYPE, bare, _RIGHT_HAND, _NOT_EQUAL) for bare in (0.0, _ITEM_TYPE_SPELL)])
    previous = 0
    for stance in own:
        types = _STANCE_ITEM_TYPES[stance]
        previous = _idle(writer, f'{base}{swap}{stance}', dnam, f'{verb}_{stance}', node, previous,
                         _WEAPON_NODE_DATA, ctda=[
                             _ctda(_FN_GET_EQUIPPED_ITEM_TYPE, float(t), _RIGHT_HAND, _EQUAL_OR if t != types[-1] else 0)
                             for t in types])
    _idle(writer, f'{base}{swap}Spare', dnam, f'{verb}_{spare}', node, previous, _WEAPON_NODE_DATA)
    return node


#: (_LEAVES suffix, swap, event of the leaf an unarmed or swimming actor falls to).
_STANCE_LEAVES = (('CombatStance', 'Draw', 'combatStanceStart'), ('CombatStanceStop', 'Sheathe', 'combatStanceStop'))


def _build_stance_idles(writer, base: str, dnam: str, states: set) -> None:
    """ActionDraw and ActionSheath: the weapon's own clip, else the bare combat stance event."""
    for suffix, swap, event in _STANCE_LEAVES:
        root = writer.derive_formid('CREA_IDLE', f'{base}{suffix}')
        node = _build_weapon_idles(writer, base, dnam, swap, root, states)
        if node:
            _idle(writer, f'{base}{swap}Bare', dnam, event, root, node, _WEAPON_NODE_DATA)


def _build_force_equip_idles(writer, base: str, dnam: str, cast: bool, states: set) -> None:
    """ActionForceEquip, an equip the actor makes by itself: a drawn weapon is drawn again, a spell readied.

      root -> weapon node (`_build_weapon_idles`), then node -> leaf ENAM
      Magic_Equip while the left hand holds a spell
    """
    feroot = writer.derive_formid('CREA_IDLE', f'{base}ForceEquipRoot')
    node = _build_weapon_idles(writer, base, dnam, 'Swap', feroot, states)
    if not (node or cast):
        return
    _idle(writer, f'{base}ForceEquipRoot', dnam, '', _ACTIONS['ActionForceEquip'], 0, bytes.fromhex('000000320000'))
    if not cast:
        return
    fe = _idle(writer, f'{base}ForceEquip', dnam, '', feroot, node,
               bytes.fromhex('000000330000'))
    _idle(writer, f'{base}EquipMagic', dnam, 'Magic_Equip', fe, 0,
          bytes.fromhex('000000330000'),
          ctda=_ctda(_FN_GET_EQUIPPED_ITEM_TYPE, 9.0))


def _build_cast_idles(writer, base: str, dnam: str, hand: str) -> None:
    """One hand's magic action tree, node-for-node the vanilla flame atronach's.

      Action<hand>Attack (AACT) -> <hand>AttackRoot -> <hand>AttackMagic
        -> MagicFireForgetRoot -> MagicFireForget (ENAM Spell_FireForget_LH/RH)
      Action<hand>Release/Ready/Interrupt -> root -> leaf ENAM Spell_<same>

    The left hand casts spells; the right one only a staff, every leaf gated on
    it, so a spell the AI holds there too never cuts into the left hand's cast.
    See: docs/commentary/asset_convert_creature.md#cast-idle-tree
    """
    left = hand == 'Left'
    source, event, key = (0, 'Spell_FireForget_LH', base) if left else (1, 'Spell_FireForget_RH', f'{base}Right')
    gate = _ctda(_FN_HAS_EQUIPPED_SPELL, 1.0) if left else _ctda(_FN_GET_EQUIPPED_ITEM_TYPE, _ITEM_TYPE_STAFF, source)
    aroot = _idle(writer, f'{base}{hand}AttackRoot', dnam, '',
                  _ACTIONS[f'Action{hand}Attack'], 0,
                  bytes.fromhex('0000006F0000'))
    amagic = _idle(writer, f'{base}{hand}AttackMagic', dnam, '', aroot, 0,
                   bytes.fromhex('000000410000'), ctda=gate)
    ffroot = _idle(writer, f'{key}MagicFireForgetRoot', dnam, '', amagic, 0,
                   bytes.fromhex('000000460000'),
                   ctda=_ctda(_FN_GET_CURRENT_CASTING_TYPE, _CASTING_TYPE_FIRE_FORGET, source))
    _idle(writer, f'{key}MagicFireForget', dnam, event, ffroot, 0,
          bytes.fromhex('000000310000'))
    for suffix, data, always in (('Release', '000000460000', True),
                                 ('Ready', '000000370000', False),
                                 ('Interrupt', '000000360000', False)):
        root = _idle(writer, f'{base}{hand}{suffix}Root', dnam, '',
                     _ACTIONS[f'Action{hand}{suffix}'], 0,
                     bytes.fromhex('000000410000'))
        _idle(writer, f'{base}{hand}{suffix}', dnam, f'Spell_{suffix}', root, 0,
              bytes.fromhex(data), ctda=gate if always or not left else None)


#: Vanilla DraugrBowAttackRight's condition, verbatim: GetEquippedItemType(Left) == 7, a bow.
_BOW_EQUIPPED_CTDA = bytes.fromhex(
    '00988C000000E04055022B3200000000000000000000000000000000FFFFFFFF')
#: Vanilla DraugrRightAttackRelease's conditions, verbatim: GetAttackState == 1 OR GetWeaponAnimType == 7.
_BOW_RELEASE_CTDAS = [bytes.fromhex(
    '01A58B000000803F3E02991200000000000000000000000000000000FFFFFFFF'),
    bytes.fromhex(
    '00A58B000000E0406C00991200000000000000000000000000000000FFFFFFFF')]

#: A gun's attack leaf: GetEquippedItemType == 12, the crossbow FalloutRuntime answers for a gun (hand type 13).
_GUN_EQUIPPED_CTDA = _BOW_EQUIPPED_CTDA[:4] + bytes.fromhex('00004041') + _BOW_EQUIPPED_CTDA[8:]

#: (action, root suffix, staff leaf under that root, bow leaf, event, root DATA, leaf DATA, leaf CTDA).
_BOW_BRANCHES = (
    ('ActionRightAttack', 'RightAttackRoot', 'RightAttackMagic', 'BowAttack',
     'bowAttackStart', '000000100000', '000000110000', _BOW_EQUIPPED_CTDA),
    ('ActionRightRelease', 'RightReleaseRoot', 'RightRelease', 'BowRelease',
     'attackRelease', '000000000000', '000000630000', _BOW_RELEASE_CTDAS),
)

#: The gun leaf (suffix, event, DATA) under each root; the bow release leaf tests a bow's anim type, never a gun's.
_GUN_LEAVES = {'ActionRightAttack': ('GunAttack', 'TES4GunFire', '000000110000'),
               'ActionRightRelease': ('GunRelease', 'attackRelease', '000000630000')}


def _build_bow_idles(writer, base: str, dnam: str, cast: bool, bow: bool = True, gun: bool = False) -> None:
    """The ranged action tree, routed as vanilla's draugr routes the bow.

      ActionRightAttack  -> root -> leaf ENAM bowAttackStart (bow equipped), then a gun leaf ENAM TES4GunFire
      ActionRightRelease -> root -> leaf ENAM attackRelease, then a gun leaf ENAM attackRelease

    A graph has one root per action, so a caster's staff tree (`cast`) takes
    these leaves as later siblings of its own.
    See: docs/commentary/asset_convert_falloutnv.md#creature-guns
    """
    for action, root_sfx, staff_sfx, leaf_sfx, evt, root_data, leaf_data, ctda in _BOW_BRANCHES:
        if cast:
            root = writer.derive_formid('CREA_IDLE', f'{base}{root_sfx}')
            previous = writer.derive_formid('CREA_IDLE', f'{base}{staff_sfx}')
        else:
            root = _idle(writer, f'{base}{root_sfx}', dnam, '',
                         _ACTIONS[action], 0, bytes.fromhex(root_data))
            previous = 0
        if bow or action == 'ActionRightRelease':
            previous = _idle(writer, f'{base}{leaf_sfx}', dnam, evt, root, previous,
                             bytes.fromhex(leaf_data), ctda=ctda)
        if gun:
            g_sfx, g_evt, g_data = _GUN_LEAVES[action]
            _idle(writer, f'{base}{g_sfx}', dnam, g_evt, root, previous, bytes.fromhex(g_data), ctda=_GUN_EQUIPPED_CTDA)


#: (action, cast root, cast leaf under it, guard leaf, event, leaf DATA, GetWantBlocking value vanilla tests).
_BLOCK_BRANCHES = (
    ('ActionLeftAttack', 'LeftAttackRoot', 'LeftAttackMagic', 'LeftAttackBlock', 'blockStart', '000000000000', 0.0),
    ('ActionLeftRelease', 'LeftReleaseRoot', 'LeftRelease', 'LeftReleaseBlock', 'blockStop', '000000740000', 1.0),
)


def _build_block_idles(writer, base: str, dnam: str, cast_left: bool) -> None:
    """The block action tree, copied from the vanilla frost atronach (an unarmed blocker).

      ActionBlockAnticipate -> root -> leaf ENAM blockStart
      ActionBlockHit        -> root -> leaf ENAM blockHitStart
      ActionLeftAttack      -> root -> leaf ENAM blockStart
      ActionLeftRelease     -> root -> leaf ENAM blockStop

    A graph has one root per action, so a left-hand cast tree's roots
    (`cast_left`) take the last two leaves after its own, as DraugrRace's do.
    See: docs/commentary/asset_convert_creature.md#cast-idle-tree
    """
    aroot = _idle(writer, f'{base}AnticipateBlockRoot', dnam, '',
                  _ACTIONS['ActionBlockAnticipate'], 0,
                  bytes.fromhex('0000003F0000'))
    _idle(writer, f'{base}AnticipateBlock', dnam, 'blockStart', aroot, 0,
          bytes.fromhex('000000200000'))
    hroot = _idle(writer, f'{base}BlockHitRoot', dnam, '',
                  _ACTIONS['ActionBlockHit'], 0,
                  bytes.fromhex('000000000000'))
    _idle(writer, f'{base}BlockHit', dnam, 'blockHitStart', hroot, 0,
          bytes.fromhex('000000690000'))
    for action, root_sfx, magic_sfx, leaf_sfx, evt, data, wants in _BLOCK_BRANCHES:
        if cast_left:
            root = writer.derive_formid('CREA_IDLE', f'{base}{root_sfx}')
            previous = writer.derive_formid('CREA_IDLE', f'{base}{magic_sfx}')
        else:
            root = _idle(writer, f'{base}{leaf_sfx}Root', dnam, '',
                         _ACTIONS[action], 0, bytes.fromhex('0000003A0000'))
            previous = 0
        _idle(writer, f'{base}{leaf_sfx}', dnam, evt, root, previous,
              bytes.fromhex(data), ctda=_ctda(_FN_GET_WANT_BLOCKING, wants))


#: {'<folder>:<gesture>': IDLE FormID} of the gestures this run's projects hold.
GESTURES = {}
#: ANAM parent and DATA of an idle a response plays, verbatim from vanilla Dragon_PerchRoar.
_GESTURE_DATA = bytes.fromhex('000001750000')


def _build_gestures(writer, folder: str, dnam: str, states: list) -> None:
    """One IDLE per gesture state, for the responses that name it.

    See: docs/commentary/asset_convert_creature.md#gestures
    """
    for name in states:
        GESTURES[f'{folder}:{name}'.lower()] = _idle(writer, f'TES4{folder}{name}', dnam, f'{name}Start', 0, 0, _GESTURE_DATA)


def _build_aware_idle(writer, base: str, dnam: str, proj: dict) -> None:
    """The way into the graph's AwareVocal state (CSDT Aware slot), laid out as vanilla WolfIdleWarn.

    ActionIdleWarn fires during an aggro warning: the engine's equivalent of Oblivion's 'Aware' sound. The Idle slot has
    no record, as `_ACTIONS` says of ActionIdle.
    """
    for v in proj.get('vocal_events') or []:
        if v.get('event') == 'awareVocalStart':
            _idle(writer, f'{base}IdleWarn', dnam, 'awareVocalStart',
                  _ACTIONS['ActionIdleWarn'], 0, _VOCAL_WARN_DATA)


def build_creature_idles(writer, folder: str, proj: dict) -> None:
    """The per-project action-routing IDLE set (once per creature folder)."""
    # The engine picks a creature's IDLE root (several unchained roots hang
    # under each AACT) by matching DNAM against the actor's root behavior
    # path, which it resolves from the loaded project — so this must be the
    # path the project really ships (CK: "resolve root behavior name").
    dnam = proj['behavior_hkx']
    base = f'TES4{folder}'

    # A creature whose skeleton yielded no ragdoll (ghost/wraith/spectre:
    # hkx_ragdoll extracts nothing) gets no ragdoll wrapper states in its
    # graph, so the ragdoll events below would fire into nothing.  Vanilla
    # strips exactly these for the witchlight -- ENAM omitted, so the IDLE
    # resolves and sends no event.
    has_ragdoll = bool(proj.get('has_ragdoll'))
    states = {name for name in proj.get('clips') or [] if name.startswith(('Equip_', 'Unequip_'))}
    armed = {name for name in states if not name.endswith('_H2H')}
    for suffix, event, action, data_hex in _LEAVES:
        if not has_ragdoll and suffix in _RAGDOLL_ONLY_LEAVES:
            event = ''
        if armed and suffix in {leaf[0] for leaf in _STANCE_LEAVES}:
            event = ''
        _idle(writer, f'{base}{suffix}', dnam, event, _ACTIONS[action], 0,
              bytes.fromhex(data_hex))

    # Swim: root under ActionSwimStateChange with two children — swimStart
    # gated on IsSwimming, swimStop as the fallback (vanilla dog pattern;
    # children are evaluated following the previous-sibling chain).
    root = _idle(writer, f'{base}SwimRoot', dnam, '',
                 _ACTIONS['ActionSwimStateChange'], 0, _SWIM_DATA)
    start = _idle(writer, f'{base}SwimStart', dnam, 'swimStart', root, 0,
                  _SWIM_DATA, ctda=_SWIM_CTDA)
    _idle(writer, f'{base}SwimStop', dnam, 'swimStop', root, start,
          _SWIM_DATA)

    # Death: vanilla dog tree — ActionDeathWait root, DeathAnimation child
    # (conditioned) with Ragdoll as the fall-through sibling.  The generated
    # graph routes DeathAnimation into AnimateToRagdoll (whose enter raises
    # AddRagdollToWorld — the ONLY raiser) and Ragdoll straight into Fully
    # Ragdoll (fired when the engine already ragdolled the actor);
    # without this tree `kill` leaves the actor idling upright forever.
    # A RAGDOLL-LESS creature still needs a death IDLE -- it just sends a
    # different event.  Skyrim's own ragdoll-less-but-animated creature is
    # the DRAGON PRIEST (it dissolves to a pile like our ghosts), and it
    # ships DragonPriestDeathWaitRoot (parent ActionDeathWait, no ENAM) ->
    # DragonPriestDeathWait (ENAM `deathStart`) -- the same AACT slot,
    # sending the event our generated graph's Death state is entered on,
    # instead of the DeathAnimation/Ragdoll pair that would fire into
    # ragdoll wrapper states a ragdoll-less graph does not have.
    #
    # The witchlight, which has NO death animation at all, ships no death
    # IDLE -- that is why it looked like the tree should be dropped
    # entirely.  Doing so left our ghosts with no death event and their
    # authored death animation never played.
    droot = _idle(writer, f'{base}DeathWaitRoot', dnam, '',
                  _ACTIONS['ActionDeathWait'], 0, _DEATH_ROOT_DATA)
    if has_ragdoll:
        danim = _idle(writer, f'{base}DeathWait', dnam, 'DeathAnimation',
                      droot, 0, _DEATH_ANIM_DATA, ctda=_DEATH_ANIM_CTDAS)
        _idle(writer, f'{base}DeathWaitRagdoll', dnam, 'Ragdoll', droot,
              danim, _DEATH_RAGDOLL_DATA)
    else:
        _idle(writer, f'{base}DeathWait', dnam, 'deathStart', droot, 0,
              _DEATH_ANIM_DATA)

    if armed:
        _build_stance_idles(writer, base, dnam, states)
    has_cast = bool(proj.get('has_cast'))
    has_block = bool(proj.get('has_block'))
    if has_cast:
        _build_cast_idles(writer, base, dnam, 'Left')
        _build_cast_idles(writer, base, dnam, 'Right')
    _build_force_equip_idles(writer, base, dnam, has_cast, states)
    if has_block:
        _build_block_idles(writer, base, dnam, has_cast)
    if proj.get('has_bow') or proj.get('has_gun'):
        _build_bow_idles(writer, base, dnam, has_cast, bool(proj.get('has_bow')), bool(proj.get('has_gun')))
    _build_aware_idle(writer, base, dnam, proj)
    _build_gestures(writer, folder, dnam, [name for name in proj.get('clips') or [] if name.startswith('Gesture')])
