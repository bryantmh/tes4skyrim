"""Redguard's script menus (menuNew/menuAddItem/menuProc outside the conversations) as message boxes.

Ported from TamrielMerge's MenuPages and UseMenu (RgScripts.cs), permission granted. A menu is a page of nine buttons
per nine items, each item's button shown when menuAddItem added it (its RGMenuShow global set), and on a page with
more after it a tenth, "More...", shown by RGMenuShow9; TMRgSoup.S_menuProc goes through the pages. A script that
compares the selected item with several asks "Use which item?" first: a button per item the player has, and Nothing.
See: docs/commentary/tes4_export_redguard.md#script-menus
"""

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import ctda
from .redguard_dialogue import GET_GLOBAL_VALUE, GET_ITEM_COUNT, OPERATORS
from .redguard_items import form_number, item_name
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
        self.pages, self.use_menus = {}, {}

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

    def use_menu(self, item_ids: list) -> str:
        """"Use which item?" for the items a script takes."""
        key = tuple(item_ids)
        if key not in self.use_menus:
            buttons = []
            for n in item_ids[:PAGE]:
                fields = self.items.get(n, {})
                have = self.dialogue.items.get(n)
                condition = ([(ctda(GET_ITEM_COUNT, form_number(have[0]), 0, GREATER), '')]
                             if have and n != NOT_OFFERED else [])
                buttons.append((item_name(self.dialogue.rtx, n, fields) if fields else f'Item {n}', condition))
            buttons.append(('Nothing', []))
            self.use_menus[key] = self._message(f'RGUseMenu{len(self.use_menus)}', 'Use which item?', buttons)
        return self.use_menus[key]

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
