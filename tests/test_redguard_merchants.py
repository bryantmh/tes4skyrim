"""Redguard's shops as merchants: the wares their buying menus can reach, and prices as Skyrim item values."""

from tes4_export.redguard_merchants import BUYING_FACTOR, Ware, value_of, wares
from tes4_export.redguard_routes import EQ, Talk, menu_items
from tes4_export.redguard_soup import AssignStmt, CallStmt, Flag, FnValue, IfStmt, JumpStmt, Local, Num, Program

NAMES = ['NullFunction', 'RTX', 'RTXp', 'menuNew', 'menuAddItem', 'menuProc', 'menuSelection', 'PlayerLineUp',
         'AddLog', 'AddItem', 'HaveItem']
RTX, RTXP, MENU_NEW, MENU_ADD, MENU_PROC, MENU_SEL, LINE_UP, ADD_LOG, ADD_ITEM, HAVE_ITEM = range(1, 11)
GOLD, BOOK, RING = 2, 36, 5
#: Statement addresses of the main menu, the list of wares and the "Buy" menu.
MAIN, LIST, BUY = 0, 100, 200


def _menu(at: int, entries: list, chosen: list) -> list:
    """A menu at address `at` of menuAddItem statements, then what each choice does."""
    return [CallStmt(at, MENU_NEW, ()), *entries, CallStmt(at + 20, MENU_PROC, ()),
            AssignStmt(at + 24, Local(0), [(FnValue(MENU_SEL, ()), 0)]),
            *[IfStmt(at + 30 + 10 * i, [(Local(0), EQ, Num(i), 0)], body) for i, body in enumerate(chosen)]]


def _sale(at: int, ware: int, item: int, price: int, extra: list) -> IfStmt:
    """The code selling `item` when variable 1 holds `ware`."""
    return IfStmt(at, [(Local(1), EQ, Num(ware), 0)], [CallStmt(at + 1, ADD_ITEM, (Num(item), Num(1))),
                                                       CallStmt(at + 2, ADD_ITEM, (Num(GOLD), Num(-price))), *extra,
                                                       JumpStmt(at + 5, 'goto', MAIN)])


def _shop() -> Talk:
    """A shop listing one book (while Cyrus has none); its code can also sell a ring no menu item picks."""
    body = _menu(MAIN, [CallStmt(4, MENU_ADD, (Num(11), Num(0), Num(0))), CallStmt(8, MENU_ADD, (Num(12), Num(0), Num(1)))],
                 [[CallStmt(31, RTXP, (Num(1),)), CallStmt(32, RTX, (Num(2),)), JumpStmt(33, 'goto', LIST)],
                  [CallStmt(41, RTX, (Num(3),)), JumpStmt(42, 'goto', MAIN)]])
    body += _menu(LIST, [IfStmt(104, [(FnValue(HAVE_ITEM, (Num(BOOK),)), EQ, Num(0), 0)],
                                [CallStmt(105, MENU_ADD, (Num(21), Num(0), Num(0)))])],
                  [[AssignStmt(131, Local(1), [(Num(1), 0)]), JumpStmt(132, 'goto', BUY)]])
    body += _menu(BUY, [CallStmt(204, MENU_ADD, (Num(31), Num(0), Num(0)))],
                  [[_sale(240, 1, BOOK, 40, [AssignStmt(243, Flag(45), [(Num(1), 0)]), CallStmt(244, ADD_LOG, (Num(9),))]),
                    _sale(250, 5, RING, 500, []), JumpStmt(260, 'goto', MAIN)]])
    return Talk(NAMES, 'KEEPER', Program('KEEPER', body, [], [0, 0], 0), frozenset({GOLD, BOOK, RING}))


def test_wares_are_what_the_menus_can_reach():
    """The book is sold once, with its flag and log entry; the ring, which no menu item picks, is not for sale."""
    talk = _shop()
    buy, chat = menu_items(talk, MAIN)
    assert wares(talk, MAIN, buy) == {BOOK: Ware(BOOK, 1, 40, True, [('set', 'F45', 1), ('log', 9)])}
    assert wares(talk, MAIN, chat) == {}


def test_a_new_character_pays_about_redguards_price():
    """An item's value times Skyrim's factor at Speech 15 is within a point of value of Redguard's price each."""
    for price, count in ((500, 1), (54, 1), (30, 1), (15, 3), (10, 1), (1, 1)):
        value = value_of(Ware(BOOK, count, price, False, []))
        assert value >= 1 and abs(value * BUYING_FACTOR - price / count) <= BUYING_FACTOR
