"""`GetGameLoaded` and `GetGameRestarted`: once per script and loaded game, whether a save was loaded since it last asked.

See: docs/commentary/script_convert.md#a-loaded-game
"""

#: The global TES4_GameLoads counts the loaded games in, from 1.
LOADS_GLOBAL = 'TES4GamesLoaded'

#: Each command's helper function and the variable holding the count it last saw.
_HELPERS = {'getgameloaded': ('TES4_GameLoaded', 'TES4_LoadsSeen'),
            'getgamerestarted': ('TES4_GameRestarted', 'TES4_RestartsSeen')}


def game_loaded(ctx, call):
    """The call of the script's own helper; declines outside Fallout, whose plugins have the counter."""
    if not ctx.fallout_source:
        return None
    ctx.sc.property_refs[LOADS_GLOBAL] = 'GlobalVariable'
    ctx.sc.load_tests.add(call.name)
    return f'{_HELPERS[call.name][0]}()'


def load_helpers(sc, extends: str) -> list:
    """The helper functions the script called.

    The first ask answers 1, as after the game starts, except in an effect: the extender answers once for a script,
    and an effect that begins later in the game is one more run of the same script.
    """
    out = []
    for name in sorted(sc.load_tests):
        function, seen = _HELPERS[name]
        first = ['  If last == 0', '    Return 0', '  EndIf'] if extends == 'ActiveMagicEffect' else []
        out += ['', f'Int {seen} = 0', '', f'Int Function {function}()', f'  Int last = {seen}',
                f'  {seen} = {LOADS_GLOBAL}.GetValueInt()', *first, f'  Return (last != {seen}) as Int', 'EndFunction']
    return out


#: TES4 command name -> handler, merged into `commands.REGISTRY`.
LOAD_HANDLERS = {name: game_loaded for name in _HELPERS}
