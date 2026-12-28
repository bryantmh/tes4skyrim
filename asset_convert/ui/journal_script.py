"""The journal's script movie: a clicked objective shows the text its stage had.

LegacyRuntime.dll loads it into any open journal (`SCRIPT_MOVIE`), so no UI mod's
file is touched. It wraps the page class the journal defines, whichever it is:

- `QuestsPage`, vanilla's and SkyUI's, whose objective list already reports clicks
  (`onObjectiveListSelect`);
- `QuestJournal`, Quest Journal Overhaul's, whose objective rows take no clicks
  until this gives them an `onPress`.

Either way a click asks the runtime for `GetObjectiveLog(formID, instance, row)`
and shows what it returns; a second click puts the current text back. The runtime
puts its functions at `_root.TESRT_Runtime`; "" (the setting is off, or no text is
known) leaves the journal behaving as its own.

See: docs/commentary/tes_runtime_journal.md#journal-stage-text
"""

from asset_convert.ui import swf
from asset_convert.ui.avm1 import UNDEFINED, Register, assemble
from asset_convert.ui.avm1 import assign as _assign
from asset_convert.ui.avm1 import call as _call
from asset_convert.ui.avm1 import get as _get
from asset_convert.ui.avm1 import local as _local
from asset_convert.ui.avm1 import ret as _return
from asset_convert.ui.avm1 import set_member as _set
from asset_convert.ui.avm1 import text as _text

#: The script, relative to Interface/; LegacyRuntime.dll loads it by this path (journal_objectives.cpp kScriptMovie).
SCRIPT_MOVIE = 'TESRuntime/journal.swf'

#: Where the runtime puts its functions (ids.h kJournalFunctionsPath).
RUNTIME = ('_root', 'TESRT_Runtime')


# ---------------------------------------------------------------------------
#  Instruction helpers
# ---------------------------------------------------------------------------

def _objective_log(form_id: list, instance: list, row: list) -> list:
    """`_root.TESRT_Runtime.GetObjectiveLog(form, instance, row)`."""
    return _call(RUNTIME, 'GetObjectiveLog',
                 [form_id + ['ToNumber'], instance + ['ToNumber'], row])


def _trace(*values: list) -> list:
    """`_root.TESRT_Runtime.JournalTrace(...)`, one runtime log line."""
    return _call(RUNTIME, 'JournalTrace', list(values)) + ['Pop']


def _fetch_unless_shown(shown: list, row: list) -> list:
    """`var text = ""`, then fetch `row` of quest `q` unless `shown` -- what
    identifies the clicked row -- is the row already on screen."""
    return (_local('text', [('push', '')])
            + _get('this', 'TESRT_Shown') + shown
            + ['StrictEquals', ('if', 'fetched')]
            + _assign('text', _objective_log(_get('q', 'formID'),
                                             _get('q', 'instance'), row))
            + [('label', 'fetched')])


# ---------------------------------------------------------------------------
#  Vanilla and SkyUI: QuestsPage
# ---------------------------------------------------------------------------

def _row_of_selected_objective() -> list:
    """`var i` = the clicked objective's index in the quest's objectives."""
    return (_local('i', [('push', 0)])
            + [('label', 'loop')]
            + _get('i') + _get('q', 'objectives', 'length')
            + ['Less2', 'Not', ('if', 'found')]
            + _get('q', 'objectives') + _get('i') + ['GetMember']
            + _get('o') + ['StrictEquals', ('if', 'found')]
            + _assign('i', _get('i') + ['Increment'])
            + [('jump', 'loop'), ('label', 'found')])


def _quests_page_select() -> list:
    """onObjectiveListSelect: show the clicked row's text, or put it back.

    A second click on the shown row restores the quest's current text. With no
    text for the row the original handler runs, which is the Miscellaneous
    view's set-active toggle.
    """
    return (_local('q', _get('this', 'TitleList', 'selectedEntry'))
            + _local('o', _get('this', 'ObjectiveList', 'selectedEntry'))
            + _row_of_selected_objective()
            + _trace(_text('QuestsPage click'), _get('i'),
                     _get('q', 'formID'), _get('q', 'instance'))
            + _fetch_unless_shown(_get('o'), _get('i'))
            + _get('text') + ['Not', ('if', 'restore')]
            + _local('d', _get('q', 'description'))
            + _set(('q',), 'description', _get('text'))
            + _call(('this',), 'TESRT_SetDescription', []) + ['Pop']
            + _set(('q',), 'description', _get('d'))
            + _set(('this',), 'TESRT_Shown', _get('o'))
            + _return()
            + [('label', 'restore')]
            + _get('this', 'TESRT_Shown') + [('push', UNDEFINED),
                                             'StrictEquals', ('if', 'original')]
            + _call(('this',), 'SetDescriptionText', []) + ['Pop']
            + [('label', 'original')]
            + _call(('this',), 'TESRT_Select', []) + ['Pop'])


def _quests_page_set_description() -> list:
    """SetDescriptionText: the original, and nothing is shown from a row."""
    return (_set(('this',), 'TESRT_Shown', [('push', UNDEFINED)])
            + _call(('this',), 'TESRT_SetDescription', []) + ['Pop'])


def quests_page_program() -> list:
    """Replace QuestsPage's objective click and description setter."""
    page = ('TESRT_QuestsPage',)
    return (_assign(page[0], _get('_global', 'QuestsPage', 'prototype'))
            + _set(page, 'TESRT_Select', _get(*page, 'onObjectiveListSelect'))
            + _set(page, 'TESRT_SetDescription',
                   _get(*page, 'SetDescriptionText'))
            + _set(page, 'onObjectiveListSelect',
                   [('function', (), _quests_page_select())])
            + _set(page, 'SetDescriptionText',
                   [('function', (), _quests_page_set_description())]))


# ---------------------------------------------------------------------------
#  Quest Journal Overhaul: QuestJournal
# ---------------------------------------------------------------------------

def _qjo_set_objectives() -> list:
    """SetObjectives(quest): the original, then a click handler on each row.

    QJO names each row clip `"objective" + index` into `quest.objectives`, so
    the index is the row the runtime is asked for.
    """
    return (_call(('this',), 'TESRT_SetObjectives', [_get('quest')]) + ['Pop']
            + _trace(_text('QuestJournal SetObjectives'),
                     _get('quest', 'formID'), _get('quest', 'instance'),
                     _get('quest', 'objectives', 'length'))
            + _set(('this',), 'TESRT_Quest', _get('quest'))
            + _set(('this',), 'TESRT_Shown', [('push', UNDEFINED)])
            + _local('list', _get('this', 'ObjectivesList_mc'))
            + _get('quest', 'objectives')
            + ['Enumerate2', ('label', 'next'), ('store', 0), ('push', None),
               'Equals2', ('if', 'done')]
            + _local('k', [('push', Register(0))])
            + _local('clip', _get('list') + [('push', 'objective')]
                     + _get('k') + ['Add2', 'GetMember'])
            + _set(('clip',), 'TESRT_Row', _get('k') + ['ToNumber'])
            + _set(('clip',), 'TESRT_Page', _get('this'))
            + _set(('clip',), 'onPress', _get('this', 'TESRT_Press'))
            + [('jump', 'next'), ('label', 'done')])


def _qjo_show_row() -> list:
    """TESRT_ShowRow(row): the row's text, or the quest's own on a second click."""
    description = ('this', 'QuestDescription', 'textField')
    return (_local('q', _get('this', 'TESRT_Quest'))
            + _trace(_text('QuestJournal click'), _get('row'),
                     _get('q', 'formID'), _get('q', 'instance'))
            + _fetch_unless_shown(_get('row'), _get('row'))
            + _get('text') + ['Not', ('if', 'restore')]
            + _set(description, 'text', _get('text'))
            + _set(('this',), 'TESRT_Shown', _get('row'))
            + _return()
            + [('label', 'restore')]
            + _set(description, 'text', _get('q', 'description'))
            + _set(('this',), 'TESRT_Shown', [('push', UNDEFINED)]))


def qjo_program() -> list:
    """Give QuestJournal's objective rows a click that shows their text."""
    page = ('TESRT_QuestJournal',)
    press = (_call(('this', 'TESRT_Page'), 'TESRT_ShowRow',
                   [_get('this', 'TESRT_Row')]) + ['Pop'])
    return (_assign(page[0], _get('_global', 'QuestJournal', 'prototype'))
            + _set(page, 'TESRT_SetObjectives', _get(*page, 'SetObjectives'))
            + _set(page, 'TESRT_Press', [('function', (), press)])
            + _set(page, 'TESRT_ShowRow', [('function', ('row',), _qjo_show_row())])
            + _set(page, 'SetObjectives',
                   [('function', ('quest',), _qjo_set_objectives())]))


# ---------------------------------------------------------------------------
#  The movie
# ---------------------------------------------------------------------------

def _redraw_shown_quest() -> list:
    """SetObjectives again on Quest Journal Overhaul's page: it drew its first quest before this script loaded."""
    return (_get('_root') + ['Enumerate2', ('label', 'page'), ('store', 0), ('push', None),
                             'Equals2', ('if', 'redrawn')]
            + _assign('p', _get('_root') + [('push', Register(0)), 'GetMember'])
            + _get('p', 'TESRT_ShowRow') + ['Not', ('if', 'page')]
            + _get('p', 'currentQuest') + ['Not', ('if', 'page')]
            + _call(('p',), 'SetObjectives', [_get('p', 'currentQuest')]) + ['Pop']
            + [('jump', 'page'), ('label', 'redrawn')])


def script_program() -> list:
    """Frame 1 of the script movie: wrap the page class this journal has, then stop."""
    return (_get('_global', 'QuestsPage') + ['Not', ('if', 'no_quests_page')]
            + quests_page_program()
            + [('label', 'no_quests_page')]
            + _get('_global', 'QuestJournal') + ['Not', ('if', 'no_quest_journal')]
            + qjo_program() + _redraw_shown_quest()
            + [('label', 'no_quest_journal'), 'Stop'])


def script_movie() -> bytes:
    """The script movie LegacyRuntime.dll loads into an open journal."""
    return swf.script_movie(assemble(script_program()))
