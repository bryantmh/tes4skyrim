"""The converter's own globals and factions that keep a Fallout fact Skyrim has no function for, by EditorID.

See: docs/plans/converter_confidence.md#rewrites
"""
from tools.engine_compare.conditions import about_player

#: The functions reading an actor value.
_ACTOR_VALUES = {'GetActorValue', 'GetBaseActorValue', 'GetPermanentActorValue'}

#: S.P.E.C.I.A.L. by actor value -> the attribute it reads, a tenth of it; Perception reads Agility.
_SPECIAL = {5: 'Strength', 6: 'Agility', 7: 'Endurance', 8: 'Personality', 9: 'Intelligence', 10: 'Agility', 11: 'Luck'}

#: Skills Skyrim lacks, by actor value; Big Guns joined Guns.
_SKILLS = {33: 'Guns', 34: 'EnergyWeapons', 35: 'Explosives', 37: 'Medicine', 40: 'Science', 41: 'Guns'}

_KARMA, _RADS, _RAD_RESISTANCE = 23, 54, 55

#: What GetReputation and GetReputationThreshold answer for each second parameter.
_REPUTATION = {'GetReputation': ('Infamy', 'Fame'), 'GetReputationThreshold': ('Mixed', 'Good', 'Bad')}

#: The objective functions, and how each one's global begins.
_OBJECTIVES = {'GetObjectiveCompleted': 'TES4ObjDone', 'GetObjectiveDisplayed': 'TES4ObjShown'}

#: The functions kept by the name of the form they ask about, and how each one's record begins.
_NAMED = {'GetHasNote': 'TES4HasNote', 'GetIsRace': 'TES4RaceFaction_', 'GetRadiationLevel': 'TES4RadExposure'}

#: How the factions begin whose rank is a kept number, not a membership.
KEPT_RANKS = ('TES4Skill', 'TES4Attribute', 'TES4KarmaRank')


def _kept_value(test) -> tuple:
    """(EditorID, scale, offset) of a kept actor value, or ('', 1, 0)."""
    value, player = test.p0, about_player(test)
    if value in _SPECIAL:
        return ('TES4Player' if player else 'TES4Attribute') + _SPECIAL[value], 10, 0
    if value == _KARMA:
        return ('TES4Karma', 1, 0) if player else ('TES4KarmaRank', 1 / 20, 50)
    return {_RADS: 'TES4Rads', _RAD_RESISTANCE: 'TES4RadResist'}.get(
        value, f'TES4Skill{_SKILLS[value]}' if value in _SKILLS else ''), 1, 0


def kept_in(name: str, test, form: str) -> tuple:
    """(EditorID in lower case, scale, offset) of the record keeping what a Fallout test reads, '' for none.

    `name` is the function's, `form` the EditorID of its first parameter; the record holds value * scale + offset.
    """
    if name in _ACTOR_VALUES:
        edid, scale, offset = _kept_value(test)
        return edid.lower(), scale, offset
    answers = _REPUTATION.get(name, ())
    if test.p1 < len(answers):
        return f'TES4{form}{answers[test.p1]}'.lower(), 1, 0
    if name in _OBJECTIVES:
        return f'{_OBJECTIVES[name]}_{form}_{test.p1}'.lower(), 1, 0
    return (_NAMED[name] + form).lower() if name in _NAMED else '', 1, 0
