"""Redguard's script menus (menuNew/menuAddItem/menuProc outside the conversations) as message boxes.

Ported from TamrielMerge's MenuPages and UseMenu (RgScripts.cs), permission granted. A menu is a page of nine buttons
per nine items, each item's button shown when menuAddItem added it (its RGMenuShow global set), and on a page with
more after it a tenth, "More...", shown by RGMenuShow9; TMRgSoup.S_menuProc goes through the pages. A script that
compares the selected item with several asks "Use which item?" first: a button per item the player has, nine a page,
and More... or Nothing.
See: docs/commentary/tes4_export_redguard.md#script-menus
"""

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import ctda
from .redguard_dialogue import GET_GLOBAL_VALUE, GET_ITEM_COUNT, OPERATORS
from .redguard_items import form_number, item_names
from .redguard_script import tag_string

PAGE = 9
#: The item "Use which item?" never offers (TamrielMerge's UseMenu: item 45).
NOT_OFFERED = 45
#: TES4 CTDA operator: greater than.
GREATER = OPERATORS[3]


class Menus:
    """The run's menu pages and use menus, each made once."""

    def __init__(self, run, dialogue, items: dict, shows: list):
        """`items` ITEM.INI's table; `shows` the ten RGMenuShow globals' FormIDs."""
        self.run, self.dialogue, self.items, self.shows = run, dialogue, items, shows
        self.pages, self.asked = {}, {}
        self.names = item_names(dialogue.rtx, items)

    def menu(self, tags: list) -> list:
        """The FormIDs of a menu's pages, in order."""
        out = []
        for first in range(0, max(1, len(tags)), PAGE):
            page, more = tags[first:first + PAGE], first + PAGE < len(tags)
            key = (tuple(page), more)
            if key not in self.pages:
                buttons = [(self.dialogue.text(t) or tag_string(t), self._shown(i)) for i, t in enumerate(page)]
                buttons += [('More...', self._shown(PAGE))] if more else []
                self.pages[key] = self._message(f'RGMenu{len(self.pages)}', '', buttons)
            out.append(self.pages[key])
        return out

    def use_menus(self, item_ids: list) -> list:
        """The pages of "Use which item?" for the items a script takes, in its order."""
        key = tuple(n for n in item_ids if n != NOT_OFFERED)
        if key not in self.asked:
            name = f'RGUseMenu{len(self.asked)}'
            starts = range(0, len(key), PAGE)
            self.asked[key] = [self._message(f'{name}{f"Page{at // PAGE}" if at else ""}', 'Use which item?',
                                             [self._offer(n) for n in key[at:at + PAGE]]
                                             + [('Nothing' if at == starts[-1] else 'More...', [])]) for at in starts]
        return self.asked[key]

    def _offer(self, index: int) -> tuple:
        """The button of an item: its name, shown while the player has it."""
        fid = self.dialogue.items[index][0]
        return self.names[index], [(ctda(GET_ITEM_COUNT, form_number(fid), 0, GREATER), '')]

    def _shown(self, slot: int) -> list:
        """A button's condition: its RGMenuShow global is 1."""
        return [(ctda(GET_GLOBAL_VALUE, int(self.shows[slot], 16), 1.0), '')]

    def _message(self, edid: str, text: str, buttons: list) -> str:
        """A message box of `buttons` [(text, conditions)]; its FormID."""
        fid = self.run.form_id(f'mesg:{edid}')
        lines = [f'EditorID={edid}', f'DESC={escape_value(text)}', 'DNAM=1']
        for i, (label, conditions) in enumerate(buttons):
            lines.append(f'Button[{i}].Text={escape_value(label)}')
            lines += [f'Button[{i}].Condition[{j}].Raw={raw}' for j, (raw, _) in enumerate(conditions)]
        self.run.out['MESG'].append((fid, lines))
        return fid
