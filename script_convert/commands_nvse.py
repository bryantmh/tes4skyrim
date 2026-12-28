"""New Vegas script-extender functions that need more than a row (Tale of Two Wastelands' own scripts use them).

The rows are in `constants_falloutnv.FALLOUT_COMMAND_ROWS`; `NVSE_HANDLERS` joins the registry in `commands.py`.

See: docs/commentary/script_convert.md#nvse-functions
"""

import datetime

from script_convert.constants import is_generated_script_type
from tes5_import.record_types.equipment_falloutnv import FNV_BIPED_SLOT_MAP

#: The day each game's own GameYear, GameMonth, GameDay and GameDaysPassed globals count from, latest first.
_FIRST_DAYS = (datetime.date(2281, 10, 13), datetime.date(2277, 8, 17))

#: The attacker, by the event that hands it over.
_ATTACKER = {'event onhit(': 'akAggressor', 'event oneffectstart(': 'akCaster', 'event oneffectfinish(': 'akCaster'}


def hit_attacker(ctx, call):
    """`GetHitAttacker`: who struck the blow this block answers; None outside a hit, as with a reference of its own."""
    event = (ctx._current_event or '').lower()
    return 'None' if call.ref else next((name for start, name in _ATTACKER.items() if event.startswith(start)), 'None')


def game_days_passed(ctx, call):
    """`GetGameDaysPassed [<year> <month> <day>]`: days since the game began, or since that date.

    See: docs/commentary/script_convert.md#nvse-functions
    """
    ctx.sc.property_refs['GameDaysPassed'] = 'GlobalVariable'
    date = [call.source(n).strip() for n in range(min(len(call), 3))]
    if len(date) < 3 or not all(part.isdigit() for part in date):
        return 'GameDaysPassed.GetValue()'
    since = datetime.date(*map(int, date))
    first = next((day for day in _FIRST_DAYS if day <= since), _FIRST_DAYS[-1])
    return f'(GameDaysPassed.GetValue() - {(since - first).days})'


def is_reference(ctx, call):
    """`GetIsReference <ref>` on Self, for a ref of another script's type: Papyrus compares the two only as references."""
    target = ctx.arg_expr(0, call.extends, 'None')
    if ctx._resolve_objref_ref(call.ref, call.extends) != 'Self' or not is_generated_script_type(ctx.type_of(target)):
        return None
    return f'(Self as ObjectReference) == {target}'


#: The biped slot number GetEquippedObject reads the weapon by.
_WEAPON_SLOT = 5


def hit_weapon(ctx, call):
    """`GetHitWeapon`: the weapon of the blow this block answers; None outside a hit."""
    event = (ctx._current_event or '').lower()
    if event.startswith('event onhit('):
        return 'akSource'
    return 'akCaster.GetEquippedWeapon()' if event.startswith('event oneffect') else 'None'


def equipped_object(ctx, call):
    """`GetEquippedObject <slot>` of a Fallout wearable: what is worn on the slot its armor converts to.

    The weapon's slot, and every other game, are the row's. See: docs/commentary/script_convert.md#nvse-functions
    """
    slot = call.source(0).strip()
    if not ctx.fallout_source or not slot.isdigit() or int(slot) == _WEAPON_SLOT:
        return None
    if int(slot) not in FNV_BIPED_SLOT_MAP:
        return ctx.note(f'{call.written()} - no such slot', value='None')
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    who = '(Self as Actor)' if ref == 'Self' and call.extends != 'Actor' else ref
    return f'{who}.GetWornForm(0x{1 << FNV_BIPED_SLOT_MAP[int(slot)]:08X})'


#: List function -> the FormList native it is, given the list and the call's own argument.
_LIST_NATIVES = {'listgetcount': 'GetSize()', 'listgetnthform': 'GetAt({})', 'listgetformindex': 'Find({})',
                 'listaddform': 'AddForm({})'}


def form_list(ctx, call):
    """`ListGetCount`, `ListGetNthForm`, `ListGetFormIndex`, `ListAddForm`: the FormList native."""
    held = call.arg(0)
    if ctx.type_of(held) != 'FormList':
        held = f'({held} as FormList)'
    return f'{held}.{_LIST_NATIVES[call.name].format(call.arg(1, "0"))}'


def plugin_version(ctx, call):
    """`GetPluginVersion "<extender plugin>"` in a Fallout script: newer than any version it asks for.

    See: docs/commentary/script_convert.md#nvse-functions
    """
    return '9999' if ctx.fallout_source else None


def plugin_installed(ctx, call):
    """`IsPluginInstalled <extender plugin>` in a Fallout script: installed, as `plugin_version` answers."""
    return 'true' if ctx.fallout_source else None


#: Command name (lowercase) -> handler.
NVSE_HANDLERS = {'getisreference': is_reference, 'gethitattacker': hit_attacker, 'getgamedayspassed': game_days_passed,
                 'gethitweapon': hit_weapon, 'getequippedobject': equipped_object, 'getpluginversion': plugin_version,
                 'isplugininstalled': plugin_installed, **dict.fromkeys(_LIST_NATIVES, form_list)}
