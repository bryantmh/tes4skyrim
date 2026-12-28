"""The conditions of quests a plugin edits, put on the masters' lines that carry them.

See: docs/commentary/tes5_import_override.md#an-edited-quests-conditions
"""

from ..base.master_export import records_of, values_of
from ..base.text_reader import get_formid
from ..dialogue.quest_conditions import conditions_by_quest, line_quest_pairs
from .line_edits import with_edits
from .nested import master_output_formid


class QuestGates:
    """Each quest's conditions as the masters left them (`before`) and as this plugin leaves them (`after`)."""

    def __init__(self, by_type: dict, master_export, script_vars: dict):
        """Convert both; `script_vars` is {script FormID: its variables by index}."""
        own = by_type.get('QUST', [])
        edited = {get_formid(rec, 'FormID') for rec in own}
        self.script_vars = script_vars
        self.before = conditions_by_quest(values_of(master_export, 'QUST'), script_vars)
        self.after = {fid: pairs for fid, pairs in self.before.items() if fid not in edited}
        self.after.update(conditions_by_quest(own, script_vars))

    def of(self, master_rec: dict, rec: dict) -> tuple:
        """What the quests of a master's line and of its edit `rec` put on the line."""
        return (line_quest_pairs(master_rec, self.before.get(get_formid(master_rec, 'QSTI.Quest'), [])),
                line_quest_pairs(rec, self.after.get(get_formid(rec, 'QSTI.Quest'), [])))

    def lines(self, ctx, written: set) -> list:
        """[(FormID, record, GRUP path)] of the masters' lines outside `written` whose quest's conditions this plugin edits."""
        found = []
        for key, rec in records_of(ctx.master_export, 'INFO'):
            before, after = self.of(rec, rec)
            fid = master_output_formid(key, ctx.master_manifest) if before != after else 0
            base = ctx.master_index.record(fid) if fid and fid not in written else b''
            if base:
                record = with_edits(base, rec, rec, {'Condition[]'}, self.script_vars, (before, after))
                found += [(fid, record, ctx.master_index.group_path(fid))] if record != base else []
        return found
