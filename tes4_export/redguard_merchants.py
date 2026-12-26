"""Redguard's shopkeepers as merchants who trade through Skyrim's barter menu.

A person the table gives `merchant` sells what their own buying menus can sell: `wares` follows those menus from the
main-menu item that opens them, so goods and prices are Redguard's. The goods go into a respawning chest under the
shopkeeper, with Skyrim's gold for that kind of shop. A `fence` buys what is stolen, and anything else. Beside them stand the items the table adds (`added`; `oblivion`:
only those made, which needs Oblivion converted; `overhaul`: only with the visual overhaul), all that a person without such
menus sells.
See: docs/commentary/tes4_export_redguard.md#merchants
"""

from dataclasses import dataclass

from .redguard_additions import form_named, line_value
from .redguard_items import GOLD_INDEX
from .redguard_routes import EQ, Atom, follow, menu_items
from .redguard_script import papyrus_lines

#: TES4 AIDT.Services bits by the name the people table gives them.
SERVICES = {'weapons': 0, 'armor': 1, 'clothing': 2, 'books': 3, 'ingredients': 4, 'lights': 7, 'apparatus': 8,
            'misc': 10, 'spells': 11, 'magic items': 12, 'potions': 13}
#: What a new character pays per point of value: Skyrim.esm's fBarterMax 3.3, less 1.3 (to fBarterMin 2) x Speech 15%.
BUYING_FACTOR = 3.3 - (3.3 - 2.0) * 0.15
#: How many sales of a ware Redguard sells without end a chest holds until it restocks.
RESTOCKED = 5
#: TES4 CONT DATA.Flags Respawns, and the record flag Persistent.
RESPAWNS, PERSISTENT = 0x02, 0x400
#: Units under the shopkeeper the chest stands, out of sight.
BELOW = 2000.0


@dataclass
class Ware:
    """One ware: its ITEM.INI index, how many a sale gives, its price, whether Cyrus may own only one, and the flags
    and log entries buying it sets."""
    item: int
    count: int
    price: int
    once: bool
    effects: list


def wares(talk, main: int, item) -> dict:
    """{ITEM.INI index: Ware} the menus behind main-menu `item` sell; {} when it is not a shop's."""
    found = {}
    _shop_menus(talk, main, item, {}, frozenset({main}), [], found)
    return found


def _shop_menus(talk, menu: int, item, known: dict, seen: frozenset, clauses: list, found: dict) -> None:
    """Add the sales reached by choosing `item` of `menu` with the variables `known`, through menus not yet `seen`."""
    state = {**known, item.selection_key: item.index}
    for route in follow(talk, item.after.clone(), state, item.conditions, menu):
        met = clauses + route.conditions
        sale = _sale(route.events, met)
        if sale:
            found.setdefault(sale.item, sale)
        end = route.events[-1]
        if sale or end[0] != 'menu' or end[1] in seen:
            continue
        after = {**state, **{e[1]: e[2] for e in route.events if e[0] == 'set'}}
        for nxt in menu_items(talk, end[1]):
            if all(any(a.key not in after or a.test(after[a.key]) for a in clause) for clause in nxt.conditions):
                _shop_menus(talk, end[1], nxt, after, seen | {end[1]}, met, found)


def _sale(events: list, clauses: list):
    """The Ware a route sells (an item given for gold taken), or None."""
    gives = [e for e in events if e[0] == 'give']
    paid = -sum(e[2] for e in gives if e[1] == GOLD_INDEX)
    sold = next((e for e in gives if e[1] != GOLD_INDEX and e[2] > 0), None)
    if sold is None or paid <= 0:
        return None
    effects = [e for e in events if e[0] == 'log' or (e[0] == 'set' and e[1].startswith('F'))]
    return Ware(sold[1], sold[2], paid, [Atom(f'FN:HaveItem:{sold[1]}', EQ, 0)] in clauses, effects)


def value_of(ware: Ware) -> int:
    """The item value at which Skyrim's barter menu asks a new character Redguard's price."""
    return max(1, round(ware.price / ware.count / BUYING_FACTOR))


def export_merchants(run, people, dialogue) -> None:
    """Each shop's services on its keeper, its chest under them, and its wares' values and purchase effects."""
    trades = {actor: person['merchant'] for actor, person in people.table['people'].items() if 'merchant' in person}
    for actor, trade in sorted(trades.items()):
        stock = dialogue.shops.get(actor, {})
        lines = _lines_of(run, 'NPC_', people.made[actor])
        lines.append('Vendor.Fence=1' if trade.get('fence') else
                     f'AIDT.Services={sum(1 << SERVICES[s] for s in trade["services"])}')
        _place_chest(run, people, actor, stock, trade)
        for ware in stock.values():
            _price(run, people.items[ware.item][0], ware)
            _purchase_effects(run, dialogue, people.items[ware.item][0], ware)
    for item, mark in dialogue.log.item_marks.items():
        _on_taking(run, dialogue, people.items[int(item)][0], [], [dialogue.log.mark(mark)])
    print(f'[Redguard.esm] Merchants: { {a: len(s) for a, s in sorted(dialogue.shops.items())} }')


def _lines_of(run, kind: str, fid: str) -> list:
    """The keys of record `fid` among the `kind` records already made."""
    return next(lines for made, lines in run.out[kind] if made == fid)


def _place_chest(run, people, actor: str, stock: dict, trade: dict) -> None:
    """The shop's respawning chest, holding its wares, the table's `added` items and Skyrim's `gold` lists, linked from
    the keeper's reference."""
    keeper = next(lines for _, lines in run.out['ACHR'] if f'NAME={people.made[actor]}' in lines)
    held = [(people.items[w.item][0], w.count if w.once else w.count * RESTOCKED) for w in stock.values()]
    held += [(form_named(run, item), n) for item, n in trade.get('added', {}).items()]
    held += [(run.oblivion[item], n) for item, n in trade.get('oblivion', {}).items() if run.oblivion]
    held += [(f'Skyrim:{gold}', 1) for gold in trade['gold']]
    base, chest = run.form_id(f'cont:merchant:{actor}'), run.form_id(f'refr:merchant:{actor}')
    garments = {line_value(lines, 'EditorID'): fid for kind in ('ARMO', 'CLOT') for fid, lines in run.overhaul.out[kind]}
    if 'overhaul' in trade:
        run.overhaul.stock[base] = {garments[item]: n for item, n in trade['overhaul'].items()}
    contents = [ln for i, (fid, n) in enumerate(held) for ln in (f'Item[{i}].FormID={fid}', f'Item[{i}].Count={n}')]
    run.out['CONT'].append((base, [f'EditorID=RGMerchant{actor}Chest', f'ItemCount={len(held)}', *contents,
                                   f'DATA.Flags={RESPAWNS}', 'DATA.Weight=0.0']))
    at = dict(ln.split('=', 1) for ln in keeper if ln.startswith(('ParentCELL=', 'Pos')))
    run.out['REFR'].append((chest, [f'RecordFlags={PERSISTENT}', f'NAME={base}', f'ParentCELL={at["ParentCELL"]}',
                                    f'PosX={at["PosX"]}', f'PosY={at["PosY"]}', f'PosZ={float(at["PosZ"]) - BELOW}',
                                    'RotX=0.0', 'RotY=0.0', 'RotZ=0.0']))
    keeper.append(f'XMRC.MerchantContainer={chest}')


def _price(run, fid: str, ware: Ware) -> None:
    """Give the ware's record its value."""
    for kind, key in (('ALCH', 'ENIT.Value='), ('BOOK', 'DATA.Value='), ('INGR', 'DATA.Value='), ('MISC', 'DATA.Value=')):
        for made, lines in run.out[kind]:
            if made == fid:
                lines[:] = [f'{key}{value_of(ware)}' if ln.startswith(key) else ln for ln in lines]


def _purchase_effects(run, dialogue, fid: str, ware: Ware) -> None:
    """What buying the ware sets besides gold: flags and Cyrus's log."""
    flags = [(dialogue.global_for(e[1], []), e[2]) for e in ware.effects if e[0] == 'set']
    entries = [entry for entry in (dialogue.log_entry(e[1]) for e in ware.effects if e[0] == 'log') if entry]
    if flags or entries:
        _on_taking(run, dialogue, fid, flags, entries)


def _on_taking(run, dialogue, fid: str, flags: list, entries: list) -> None:
    """A script on item `fid` that sets `flags` [(global, value)] and log `entries` when Cyrus gets it."""
    quests = dialogue.log.form_ids()
    props = [('Flags', 'objects', ','.join(run.form_id(f'glob:{g}') for g, _ in flags)),
             ('Values', 'ints', ','.join(str(v) for _, v in flags)), ('LogQuests', 'objects', ','.join(quests[q] for q, _ in entries)),
             ('LogStages', 'ints', ','.join(str(stage) for _, stage in entries))]
    kind = next(k for k in ('ALCH', 'BOOK', 'INGR', 'MISC') if any(made == fid for made, _ in run.out[k]))
    _lines_of(run, kind, fid).extend(papyrus_lines('TMRgBought', props))
