"""Which of Cyrus's items he uses on a thing, asked in a message box.

Ported from TamrielMerge's UseMenu (RgScripts.cs), permission granted. Redguard's player selects an item before using a
thing; a script that compares the selected item with several asks "Use which item?" instead: a button per item the
player has, nine a page, and More... or Nothing. Every menu of Redguard's own is talk (redguard_dialogue).
See: docs/commentary/tes4_export_redguard.md#script-menus
"""

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import ctda
from .redguard_dialogue import GET_ITEM_COUNT, OPERATORS
from .redguard_items import form_number, item_names

PAGE = 9
#: The item "Use which item?" never offers (TamrielMerge's UseMenu: item 45).
NOT_OFFERED = 45
#: TES4 CTDA operator: greater than.
GREATER = OPERATORS[3]


class Menus:
    """The run's use menus, each made once."""

    def __init__(self, run, dialogue, items: dict):
        """`items` is ITEM.INI's table."""
        self.run, self.dialogue, self.asked = run, dialogue, {}
        self.names = item_names(dialogue.rtx, items)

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

    def _message(self, edid: str, text: str, buttons: list) -> str:
        """A message box of `buttons` [(text, conditions)]; its FormID."""
        fid = self.run.form_id(f'mesg:{edid}')
        lines = [f'EditorID={edid}', f'DESC={escape_value(text)}', 'DNAM=1']
        for i, (label, conditions) in enumerate(buttons):
            lines.append(f'Button[{i}].Text={escape_value(label)}')
            lines += [f'Button[{i}].Condition[{j}].Raw={raw}' for j, (raw, _) in enumerate(conditions)]
        self.run.out['MESG'].append((fid, lines))
        return fid
