"""What each script command means to the comparison: a read of a fact, an effect on the world, or nothing.

Facts and effects carry the source command's name in lower case, the form they are about, and the rest as details. The
converter's own helpers (TES4Polyfill) are taken at their word here: each stands for the command it was written for.
See: docs/plans/converter_confidence.md#commands
"""
from script_convert.command_rows import ACTOR_VALUE_MAP_LOW
from tes5_import.record_types.magic_variants import ATTRIBUTE_NAMES, SKILL_NAMES
from tools.engine_compare.scripts import PLAYER


class NotModeled(Exception):
    """A game function no rule here covers."""


#: Oblivion's actor values by the number compiled scripts carry.
VALUES = ATTRIBUTE_NAMES | SKILL_NAMES | {
    8: 'Health', 9: 'Magicka', 10: 'Fatigue', 11: 'Encumbrance', 33: 'Aggression', 34: 'Confidence', 35: 'Energy',
    36: 'Responsibility', 37: 'Bounty', 38: 'Fame', 39: 'Infamy', 40: 'MagickaMultiplier', 45: 'Blindness',
    46: 'Chameleon', 47: 'Invisibility', 48: 'Paralysis', 49: 'Silence'}

#: Oblivion's animation groups by the number compiled scripts carry.
GROUPS = ('Idle', 'DynamicIdle', 'SpecialIdle', 'Forward', 'Backward', 'Left', 'Right', 'FastForward', 'FastBackward',
          'FastLeft', 'FastRight', 'DodgeForward', 'DodgeBack', 'DodgeLeft', 'DodgeRight', 'TurnLeft', 'TurnRight',
          'Equip', 'Unequip')

#: Source commands about the form in their first argument, not the object they are called on.
ABOUT_FIRST = frozenset((
    'getstage getstagedone setstage getquestrunning startquest stopquest getdeadcount').split())

#: How the names of source commands begin that only tell something.
READ_PREFIXES = ('get', 'is', 'has', 'same', 'menumode', 'scripteffectelapsed')

#: Source commands with no part in the comparison: looks, sounds, hints and engine upkeep.
QUIET = frozenset((
    'reset3dstate disablelinkedpathpoints enablelinkedpathpoints playmagicshadervisuals stopmagicshadervisuals '
    'playmagiceffectvisuals stopmagiceffectvisuals triggerhitshader playsound playsound3d look stoplook pickidle trapupdate '
    'purgecellbuffers setsceneiscomplex showdialogsubtitles setactoralpha setrigidbodymass evaluatepackage message '
    'addscriptpackage removescriptpackage addtopic setallreachable setallvisible setnoavoidance '
    'setignorefriendlyhits messagebox resetfalldamagetimer').split())

#: Reads that only one answer can be true of for the same form, and what Papyrus asks for instead.
ONE_OF = {'getisid': 'base', 'getincell': 'cell', 'getinworldspace': 'world', 'getiscurrentpackage': 'package'}

#: Reads that answer yes or no.
YES_NO = frozenset((
    'getdead getdisabled getquestrunning getstagedone getinfaction getinsamecell getincell getinworldspace getdestroyed '
    'getisid getisreference getiscurrentpackage getisalerted getcrimeknown getdetected getlineofsight getlocked '
    'getattacked getiscurrentweather getrestrained gettalkedtopc getequipped getiscreature getplayerinseworld '
    'getforcesneak').split())

#: Reads with one answer here: no button is pressed, and a magic effect's pass takes the time our own pass does.
KNOWN = {'getbuttonpressed': -1.0, 'scripteffectelapsedseconds': 0.25}

#: Reads that answer a form; `getself` and `getactionref` are always known, the others start as nothing.
FORMS = frozenset('getself getparentref getactionref getcontainer getcombattarget getcurrentaipackage'.split())


#: The globals that stand for a source command: the hour and the day by their forms, our own by their names.
_GLOBAL_READS = {0x38: 'getcurrenttime', 0x39: 'getdayofweek', ('unknown', 'tes4fame'): 'getpcfame', ('unknown', 'tes4infamy'): 'getpcinfamy',
                 ('unknown', 'tes4goldfenced'): 'getamountsoldstolen'}


def value_name(value) -> str:
    """The Skyrim name of an actor value, given by number or by name."""
    name = VALUES.get(int(value), str(value)) if isinstance(value, float) else str(value)
    return ACTOR_VALUE_MAP_LOW.get(name.lower(), name).lower()


def _fact(name: str):
    """A read of the same fact about the same form."""
    return lambda world, form, *details: world.fact(name, form, *details)


def _global(world, form) -> float:
    """A global's value; the hour and the player's renown are commands in the source."""
    return world.anywhere(_GLOBAL_READS[form]) if form in _GLOBAL_READS else world.variables.get((form, ''), 0.0)


def _effect(name: str, count=None):
    """An effect of the same kind on the same form, with its first `count` details."""
    return lambda world, form, *details: (name, form, details[:count])


def _helper(rule):
    """A rule for a global helper, whose first argument is the form."""
    return lambda world, form, *details: rule(world, *details)


def _the_one(name: str):
    """The form that one of the source's yes-or-no reads was answered yes for, else a stand-in that equals nothing."""
    return lambda world, form: world.the_one(name, form) or (ONE_OF[name], form)


def _value_read(name: str):
    """A read of an actor value, its name turned into Skyrim's."""
    return lambda world, form, value: world.fact(name, form, value_name(value))


def _value_change(name: str):
    """A change of an actor value, its name turned into Skyrim's."""
    return lambda world, form, value, amount: (name, form, (value_name(value), amount))


#: The number of Oblivion's Dialogue procedure.
_DIALOGUE = 4


def _talks(world, form) -> bool:
    """Whether the source read someone as talking: in Skyrim a scene, or a conversation with the player."""
    return world.fact('getcurrentaiprocedure', form) == _DIALOGUE


def _equip(world, form, item, *_) -> tuple:
    """Skyrim's EquipItem gives an item its actor does not carry; Oblivion's does nothing then."""
    given = any(effect[:2] == ('additem', form) and effect[2][0] == item for effect in world.effects)
    if not given and not world.fact('getitemcount', form, item):
        world.effects['additem', form, (item, 1)] += 1
    return 'equipitem', form, (item,)


def _cast(world, spell, caster, target=None) -> tuple:
    """A spell cast by someone; in Papyrus the call is the spell's."""
    return 'cast', caster, (spell, target or caster)


#: The state of a closed door, which every door here is in unless the source read otherwise.
CLOSED = 3

#: What a converted script's game functions read: {function: rule(world, form, arguments)}.
READS = {
    'getstage': _fact('getstage'), 'getcurrentstageid': _fact('getstage'), 'getstagedone': _fact('getstagedone'),
    'isstagedone': _fact('getstagedone'), 'isrunning': _fact('getquestrunning'),
    'getdistance': _fact('getdistance'), 'isdead': _fact('getdead'), 'isdisabled': _fact('getdisabled'),
    'getitemcount': _fact('getitemcount'), 'getlevel': _fact('getlevel'), 'isalarmed': _fact('isalarmed'),
    'isincombat': lambda world, form: world.fact('isincombat', form) or world.fact('getattacked', form),
    'getcurrentscene': lambda world, form: ('scene', form) if _talks(world, form) else None, 'isindialoguewithplayer': _talks,
    'gettargetactor': lambda world, form: form, 'getcasteractor': lambda world, form: world.caster,
    'getscale': _fact('getscale'),
    'issneaking': _fact('issneaking'), 'isweapondrawn': _fact('isweaponout'), 'getsitstate': _fact('getsitting'),
    'getfactionrank': _fact('getfactionrank'), 'isinfaction': lambda world, form, faction: world.fact(
        *(('gettalkedtopc', form) if faction == ('unknown', 'tes4talkedtopc') else ('getinfaction', form, faction))),
    'tes4_attributes.read': lambda world, form, held: world.fact(
        'getactorvalue', PLAYER, value_name(held[1].removeprefix('tes4player'))),
    'isequipped': _fact('getequipped'),
    'getlocklevel': lambda world, form: 0, 'islocked': _fact('getlocked'),
    'getopenstate': lambda world, form: world.fact('getopenstate', form) or CLOSED, 'haslos': _fact('getlineofsight'), 'isswimming': _fact('isswimming'),
    'isdetectedby': lambda world, form, other: bool(
        world.fact('getdetected', other, form) or world.fact('getdetectionlevel', other, form) >= 3),
    'getheadingangle': _fact('getheadingangle'), 'getdeadcount': _fact('getdeadcount'),
    'isinterior': _fact('isininterior'), 'isarrested': lambda world, form: world.anywhere('isplayerinjail'),
    'getanimationvariablebool': lambda world, form, name: name == 'TES4IsAnimPlaying' and world.fact('isanimplaying', form),
    'getlinkedref': lambda world, form, *_: world.fact('getparentref', form) or None,
    'getcombattarget': lambda world, form: world.fact('getcombattarget', form) or None,
    'getvalue': lambda world, form: _global(world, form), 'getvalueint': lambda world, form: int(_global(world, form)),
    'getcurrentpackage': _the_one('getiscurrentpackage'), 'getparentcell': lambda world, form: world.cell(form),
    'getworldspace': _the_one('getinworldspace'), 'getbaseobject': lambda world, form: world.base(form),
    'getactorbase': lambda world, form: world.base(form), 'getleveledactorbase': lambda world, form: world.base(form),
    'utility.getcurrentrealtime': lambda world, form: world.tick(),
    'utility.getcurrentgametime': lambda world, form: world.anywhere('getcurrenttime') / 24,
    'utility.randomint': lambda world, form, low=0, high=100: max(low, min(high, int(world.anywhere('getrandompercent')))),
    'tes4polyfill.getrandompercent': lambda world, form: int(world.anywhere('getrandompercent')),
    'tes4polyfill.isincell': _helper(_fact('getincell')), 'tes4polyfill.isinsamecell': _helper(_fact('getinsamecell')),
    'tes4polyfill.getlocked': _helper(_fact('getlocked')),
    'tes4polyfill.getdestroyed': lambda world, form, ref, *_: world.fact('getdestroyed', ref),
    'tes4polyfill.getdisabled': lambda world, form, ref, *_: world.fact('getdisabled', ref),
    'tes4polyfill.getdisposition': lambda world, form, ref, *_: world.fact('getdisposition', ref, PLAYER),
    'tes4polyfill.getitemcount': _helper(_fact('getitemcount')), 'tes4polyfill.owndistance': _helper(_fact('getdistance')),
    'tes4polyfill.sweptdistance': lambda world, form, ref, other, *_: world.fact('getdistance', ref, other),
    'tes4polyfill.getcurrenttime': lambda world, form: world.anywhere('getcurrenttime'),
    'tes4polyfill.getdayofweek': lambda world, form: world.anywhere('getdayofweek'),
    'tes4polyfill.gettes4actorvalue': _helper(_value_read('getactorvalue')),
    'getactorvalue': _value_read('getactorvalue'), 'getbaseactorvalue': _value_read('getbaseactorvalue'),
    'tes4polyfill.getpos': lambda world, form, ref, axis: world.fact('getpos', ref, axis.lower()),
    'getpositionx': lambda world, form: world.fact('getpos', form, 'x'),
    'getpositiony': lambda world, form: world.fact('getpos', form, 'y'),
    'getpositionz': lambda world, form: world.fact('getpos', form, 'z'),
    'tes4polyfill.worldseconds': lambda world, form, real, *_: real,
}

#: What they change: {function: rule(world, form, arguments) giving the effect}.
EFFECTS = {
    'setstage': _effect('setstage'), 'setcurrentstageid': _effect('setstage'),
    'tes4polyfill.setstage': _helper(_effect('setstage')),
    'start': _effect('startquest', 0),
    'activate': _effect('activate', 1),
    'tes4polyfill.activatescripted': lambda world, form, ref, by, *_: ('activate', ref, (by,)),
    'tes4polyfill.setaggression': lambda world, form, ref, tier, raw, *_: ('setactorvalue', ref, ('aggression', raw)),
    'enable': _effect('enable', 0), 'enablenowait': _effect('enable', 0),
    'disable': _effect('disable', 0), 'disablenowait': _effect('disable', 0),
    'additem': _effect('additem', 2), 'removeitem': _effect('removeitem', 2), 'addspell': _effect('addspell', 1),
    'removespell': _effect('removespell', 1), 'equipitem': _equip, 'setscale': _effect('setscale', 1), 'cast': _cast,
    'say': _effect('say', 1), 'tes4polyfill.sayline': _helper(_effect('say', 1)),
    'tes4polyfill.equipowned': _helper(_effect('equipitem', 1)), 'unequipitem': _effect('unequipitem', 1),
    'moveto': _effect('movetomarker', 1), 'tes4polyfill.moveto': _helper(_effect('movetomarker', 1)),
    'kill': _effect('killactor', 0), 'killsilent': _effect('killactor', 0), 'resurrect': _effect('resurrectactor', 0),
    'startcombat': _effect('startcombat', 1), 'tes4polyfill.forcecombat': _helper(_effect('startcombat', 1)),
    'tes4polyfill.forcecombatapproach': _helper(_effect('startcombat', 1)),
    'stopcombat': _effect('stopcombat', 0), 'tes4polyfill.endcombat': _helper(_effect('stopcombat', 0)),
    'tes4polyfill.endcombatapproach': _helper(_effect('stopcombat', 0)),
    'setalert': lambda world, form, on=True: ('setalert', form, (bool(on),)),
    'playanimation': lambda world, form, group: ('playgroup', form, (group.lower(),)),
    'tes4polyfill.playgroup': lambda world, form, ref, group: ('playgroup', ref, (group.lower(),)),
    'tes4polyfill.setrank': _helper(_effect('setfactionrank', 2)),
    'tes4polyfill.setfactionrank': _helper(_effect('setfactionrank', 2)), 'setfactionrank': _effect('setfactionrank', 2),
    'removefromfaction': lambda world, form, faction: ('setfactionrank', form, (faction, -1)),
    'tes4polyfill.moddisposition': lambda world, form, ref, delta, *_: ('moddisposition', ref, (PLAYER, delta)),
    'tes4polyfill.settes4actorvalue': _helper(_value_change('setactorvalue')),
    'tes4polyfill.forcetes4actorvalue': _helper(_value_change('setactorvalue')),
    'tes4polyfill.modtes4actorvalue': _helper(_value_change('modactorvalue')),
    'setactorvalue': _value_change('setactorvalue'), 'forceactorvalue': _value_change('setactorvalue'),
    'modactorvalue': _value_change('modactorvalue'),
    'tes4polyfill.setdestroyed': lambda world, form, ref, kept, on=True: ('setdestroyed', ref, (bool(on),)),
    'setghost': lambda world, form, on=True: ('setghost', form, (bool(on),)),
    'enableai': lambda world, form, on=True: ('setactorsai', form, (bool(on),)),
    'lock': lambda world, form, on=True, *_: ('lock' if on else 'unlock', form, ()),
    'tes4polyfill.unlock': lambda world, form, ref: ('unlock', ref, ()),
    'tes4polyfill.lockatlevel': lambda world, form, ref, *_: ('lock', ref, ()),
}

#: Calls that have no part in the comparison, and what each answers.
SILENT = dict.fromkeys((
    'registerforsingleupdate unregisterforupdate registerforsingleupdategametime blockactivation debug.trace sendmodevent '
    'utility.wait utility.waitmenumode debug.notification evaluatepackage setactive removeaddedform addform '
    'registerformodevent tes4stagepending tes4stageran tes4hold tes4release tes4_wake tes4_standaside '
    'tes4polyfill.stageset tes4polyfill.pickagain tes4polyfill.evaluatepackage tes4polyfill.addscriptpackage '
    'tes4polyfill.removescriptpackage tes4polyfill.addtopic tes4polyfill.playsound3d tes4polyfill.playidle '
    'tes4polyfill.evaluatenow tes4polyfill.pickagainunlessnear tes4polyfill.disarmscriptpackages '
    'tes4polyfill.reevaluateafterend tes4polyfill.shownotification setlookat clearlookat debug.sendanimationevent play '
    'playandwait push setangle debug.messagebox').split())
SILENT |= dict.fromkeys('isattached is3dloaded tes4polyfill.safegamemodegate'.split(), True) | {
    'game.getplayer': PLAYER, 'tes4polyfill.sayline': 0.0, 'hasform': False, 'tes4polyfill.iscurrentfurnitureref': False}

#: How many details of a source effect are compared, for those that say more than ours has to.
KEPT = {'enable': 0, 'disable': 0, 'additem': 2, 'removeitem': 2, 'equipitem': 1, 'unequipitem': 1,
        'say': 1, 'movetomarker': 1, 'killactor': 0, 'resurrectactor': 0, 'startcombat': 1, 'lock': 0, 'unlock': 0}

#: What SetScale holds a size to (TESScriptFunctions.cpp, SetScaleFunction).
_SMALLEST, _LARGEST = 0.5, 2.0

#: Source effects compared with every detail.
WHOLE = frozenset((
    'setstage startquest stopquest addspell removespell stopcombat setalert setfactionrank moddisposition setactorvalue '
    'forceactorvalue modactorvalue setghost setdestroyed setactorsai').split())


def source_effect(name: str, form: int, details: tuple) -> tuple:
    """The effect a source command has, in the words the converted rules use."""
    if name == 'playgroup':
        if int(details[0]) >= len(GROUPS):
            raise NotModeled('source playgroup of a group past ' + GROUPS[-1])
        return name, form, (GROUPS[int(details[0])].lower(),)
    if name == 'activate':
        return name, form, (details[0] or None,)
    if name == 'setscale':
        return name, form, (min(max(details[0], _SMALLEST), _LARGEST),)
    if name == 'sayto':
        return 'say', form, details[1:2]
    if name == 'cast' and not details[0]:
        raise NotModeled('source cast of a stand-in')
    if name == 'cast':
        return name, form, (details[0], details[1] if len(details) > 1 else form)
    if name in KEPT:
        return name, form, details[:KEPT[name]]
    if name not in WHOLE:
        raise NotModeled('source ' + name)
    if name.endswith('actorvalue'):
        return name.replace('force', 'set'), form, (value_name(details[0]), *details[1:])
    if name in ('setghost', 'setdestroyed', 'setalert', 'setactorsai'):
        return name, form, (bool(details and details[0]),)
    return name, form, details
