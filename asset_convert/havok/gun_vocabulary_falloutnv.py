"""The FO3/FNV gun vocabulary shared by the clip, graph and record stages.

A leaf module on purpose: the import side (equipment_falloutnv) and the
asset side (gun_anim_falloutnv, gun_graph_falloutnv) both key their indices
on these tables, and the asset side imports the import package.
See: docs/commentary/asset_convert_falloutnv.md#gun-animations
"""

#: FO3/FNV WEAP DNAM anim type -> clip class; melee is not a gun. 10 grenade, 11 land mine, 12 mine drop, 13 thrown.
ANIM_TYPE_CLASS = {3: '1hp', 4: '1hp', 5: '2hr', 6: '2ha', 7: '2hr',
                   8: '2hh', 9: '2hl', 10: '1gt', 11: '1lm', 12: '1md', 13: '1gt'}

#: Gun class -> its Skyrim sheath node, hip or back. See: docs/commentary/asset_convert_falloutnv.md#weapon-prn
HOLSTER_NODE = {'1hp': 'WeaponMace', '1gt': 'WeaponMace', '1lm': 'WeaponMace', '1md': 'WeaponMace',
                '2hr': 'WeaponBow', '2ha': 'WeaponBow', '2hl': 'WeaponBow', '2hh': 'WeaponBow'}

#: The FO3/FNV anim type of a hand-to-hand weapon (power fist, brass knuckles): worn on the fist.
HAND_TO_HAND_TYPE = 0
#: The clip prefix of that anim type (`h2haim`, `h2hequip`).
HAND_TO_HAND_CLASS = 'h2h'
#: The anim types whose weapon is itself the round: each throw spends one of it.
THROWN_TYPES = frozenset({10, 11, 12, 13})

#: Morrowind's WPDT type of a thrown weapon (MarksmanThrown), and the hand type FalloutRuntime gives it (guns: 13).
MORROWIND_THROWN_TYPE, MORROWIND_THROWN_HAND_TYPE = 11, 14

#: The prefix FNV gives weapon nodes its actor clips animate (##Clip, ##Slide).
PART_PREFIX = '##'
#: Which game's gun set wins when two installed ones ship one (the highest); a DLC's is raised over its masters'.
GUN_SET_PRECEDENCE = {'falloutnv': 2, 'fallout3': -1000000}
#: Appended to a first-person clip's part sequence and event; FalloutRuntime's parts.cpp spells it too.
FIRST_PERSON_PART_SUFFIX = '_1st'
#: A gun in each hand, by the gun that fires: right, left, both; the clips are made from PAIR_SOURCE_CLASS's.
PAIR_RIGHT, PAIR_LEFT, PAIR_BOTH = PAIR_CLASSES = ('2gr', '2gl', '2gb')
#: The class whose guns can be held in pairs; gun_pair.cpp spells its index too.
PAIR_SOURCE_CLASS = '1hp'
#: The classes of one gun, all a creature ever holds.
SINGLE_CLASSES = ('1hp', '2hr', '2ha', '2hh', '2hl', '1gt', '1lm', '1md')
#: The classes in graph order: iGunClass is an index into this tuple.
GUN_CLASSES = (*SINGLE_CLASSES, *PAIR_CLASSES)
#: The hand type FalloutRuntime writes for a gun (vanilla stops at 12, crossbow).
GUN_HAND_TYPE = 13
#: A creature graph's equip stance for that hand type (its `<class>equip` / `<class>unequip` clips).
GUN_STANCE = 'Gun'
#: The variable FalloutRuntime writes on every graph of a gun holder: an index into GUN_CLASSES.
GUN_CLASS_VAR = 'iGunClass'
#: The attack-button press FalloutRuntime sends; the engine's attack actions never reach a gun.
FIRE_EVENT = 'TES4GunFire'
#: The clip trigger FalloutRuntime fires the gun on (an engine event name, one per round).
SHOT_EVENT = 'arrowRelease'
#: The graph event that releases a held press in FalloutRuntime (fire.cpp), so the next press fires.
ATTACK_END_EVENT = 'TES4GunAttackEnd'
#: The engine's bow draw a creature's press walks (attack states 8 -> 10), as vanilla's Falmer bow chain raises it.
DRAW_EVENTS = ('BowDraw', 'arrowAttach', 'bowDrawn')
#: The AI's release, which FalloutRuntime sends a creature graph held drawn; the shot then announces BowRelease (11).
RELEASE_EVENT, RELEASED_EVENT = 'attackRelease', 'BowRelease'
#: Raised when a shot ends: bow next attack, then no attack (UseWeapon counts the shot on either).
SHOT_EXIT_EVENTS = ('bowReset', 'attackStop')
#: 1 while a creature stands in its gun's aim stance: a gun in hand, in combat.
STANCE_VAR = 'iGunStance'
#: Declared by a graph that holds a shot drawn until RELEASE_EVENT; FalloutRuntime tests for it.
DRAW_HOLD_VAR = 'iGunDrawHold'
#: Events a creature graph with shot clips adds.
GUN_FIRE_EVENTS = (FIRE_EVENT, SHOT_EVENT, ATTACK_END_EVENT, *DRAW_EVENTS, RELEASE_EVENT, RELEASED_EVENT,
                   *SHOT_EXIT_EVENTS)

#: wbReloadAnimEnum order: ReloadA..ReloadS, then W, X, Y, Z.
RELOAD_LETTERS = 'abcdefghijklmnopqrswxyz'

#: DNAM.AttackAnim -> clip action (xEdit wbDefinitionsFNV and FO3 attack enums, disjoint past 86); 255 = DEFAULT.
ATTACK_ANIMS = {
    97: 'placemine', 103: 'placemine2', 109: 'attackthrow', 115: 'attackthrow2',
    121: 'attackthrow3', 127: 'attackthrow4', 133: 'attackthrow5',
    26: 'attackleft', 32: 'attackright', 38: 'attack3', 44: 'attack4',
    50: 'attack5', 56: 'attack6', 62: 'attack7', 68: 'attack8',
    74: 'attackloop', 80: 'attackspin', 86: 'attackspin2', 102: 'placemine',
    108: 'placemine2', 114: 'attackthrow', 120: 'attackthrow2',
    126: 'attackthrow3', 132: 'attackthrow4', 138: 'attackthrow5',
    144: 'attack9', 150: 'attackthrow6', 156: 'attackthrow7',
    162: 'attackthrow8',
}

#: Attack actions in graph order: iGunAttack is an index into this tuple.
ATTACK_ACTIONS = ('attackleft', 'attackright', 'attack3', 'attack4',
                  'attack5', 'attack6', 'attack7', 'attack8', 'attack9',
                  'attackloop', 'attackspin', 'attackspin2', 'attackthrow',
                  'attackthrow2', 'attackthrow3', 'attackthrow4', 'attackthrow5',
                  'attackthrow6', 'attackthrow7', 'attackthrow8', 'placemine',
                  'placemine2')
#: The attack action that fires once per loop pass (automatic weapons).
LOOP_ACTION = 'attackloop'
#: The attacks that spin up to a `Fire` key, then repeat from `Fire` to `Loop` while held.
SPIN_ACTIONS = ('attackspin', 'attackspin2')
#: A spin attack's part phases: the held loop (`Fire` to `Loop` key), the stop (the clip's first, resting frame).
SPIN_PART_PHASES = ('_loop', '_stop')


def aim_state(cls: str) -> str:
    """The clip generator name of gun class `cls`'s stance in a creature graph."""
    return f'GunAim_{cls}'


def aim_stem(cls: str) -> str:
    """The animation file stem of that stance."""
    return f'gunaim{cls}'


def spin_part_event(event: str, phase: str) -> str:
    """The part event of one spin phase: the clip's own with `phase` before any first-person suffix.

    See: docs/commentary/asset_convert_falloutnv.md#spin-attacks
    """
    if event.endswith(FIRST_PERSON_PART_SUFFIX):
        return event[:-len(FIRST_PERSON_PART_SUFFIX)] + phase + FIRST_PERSON_PART_SUFFIX
    return event + phase
