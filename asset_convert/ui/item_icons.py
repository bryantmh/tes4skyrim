"""SkyUI icons and type names for converted items: keyword names, icon movies, the hook script.

The importer tags items with `type_keyword` / `icon_keyword`; icon movies hold
one labeled frame per picture; `script_movie` is what TESRuntime.dll loads into
SkyUI's item menus to read those keywords.

See: docs/commentary/asset_convert_ui_item_icons.md#skyui-item-icons
"""

import re

from PIL import Image

from asset_convert.ui import swf
from asset_convert.ui.avm1 import (UNDEFINED, Register, assemble, assign, call, get,
                                   local, ret, set_member, text)
from asset_convert.ui.ui_menus import premultiplied_argb

#: Side of every icon frame's square, in pixels.
ICON_PX = 128

TYPE_PREFIX = 'TESRT_Type_'
ICON_PREFIX = 'TESRT_Icon_'

#: Between an icon keyword's movie name and its frame name.
FRAME_SEPARATOR = '__'

#: Folder of the icon movies, relative to Interface/ (what the movie loads by).
ICON_MOVIE_DIR = 'TESRuntime/ItemIcons'

#: The hook script, relative to Interface/; TESRuntime.dll loads it by this path.
SCRIPT_MOVIE = 'TESRuntime/item_icons.swf'

#: The icon movie of our drawn Elder Scrolls symbols, shipped in the SKSE mod.
GLYPH_MOVIE = 'TESRuntime'

#: Type key -> the text SkyUI's type column shows: armor by body slot, as SkyUI's own "Hands" and "Feet".
TYPE_LABELS = {
    'Greaves': 'Legs', 'Pants': 'Legs', 'Skirt': 'Legs',
    'LeftPauldron': 'Left Shoulder', 'RightPauldron': 'Right Shoulder',
    'LeftGauntlet': 'Left Hand', 'RightGauntlet': 'Right Hand',
    'LeftBracer': 'Left Hand', 'RightBracer': 'Right Hand',
    'LeftGlove': 'Left Hand', 'RightGlove': 'Right Hand',
    'Pistol': 'Pistol', 'Rifle': 'Rifle', 'AutomaticRifle': 'Automatic Rifle', 'BigGun': 'Big Gun',
    'Launcher': 'Launcher', 'Thrown': 'Thrown', 'Mine': 'Mine', 'Ammo': 'Ammo',
}

#: The depth our icon sprite sits at in each frame.
_ICON_DEPTH = 1

#: Name of the row-owned clip the hook draws our icon in.
_ROW_CLIP = 'TESRT_Icon'

#: The row member holding a weapon's or armor's condition in percent (tes_runtime/legacy/condition_ui.cpp), and its column.
CONDITION_MEMBER = 'TESRT_condition'
CONDITION_LABEL = 'CND'
_CONDITION_COLUMN = 'TESRT_conditionColumn'

#: SkyUI's list views that show it: the weapons, the armor, and every item together.
_CONDITION_VIEWS = ('weaponView', 'armorView', 'defaultItemView')

#: Flash's Array.sortOn options, as SkyUI's own number columns combine them.
_ANY_CASE = 1
_DESCENDING_NUMERIC, _ASCENDING_NUMERIC = 2 | 16, 16

#: Where the hook keeps its functions and tables.
_MODULE = ('_global', 'TESRT_ItemIcons')


# ---------------------------------------------------------------------------
#  Names
# ---------------------------------------------------------------------------

def keyword_safe(name: str) -> str:
    """`name` with every run of non-alphanumerics as one `_`: legal in an EditorID and a frame label."""
    return re.sub(r'[^0-9A-Za-z]+', '_', name).strip('_')


def type_keyword(key: str) -> str:
    """The EditorID of type `key`'s keyword."""
    return TYPE_PREFIX + key


def icon_keyword(movie: str, frame: str) -> str:
    """The EditorID naming `frame` of icon movie `movie`."""
    return f'{ICON_PREFIX}{movie}{FRAME_SEPARATOR}{frame}'


def icon_movie_path(movie: str) -> str:
    """Where icon movie `movie` ships, relative to the Data folder."""
    return f'Interface/{ICON_MOVIE_DIR}/{movie}.swf'


# ---------------------------------------------------------------------------
#  Icon movies
# ---------------------------------------------------------------------------

def square_icon(image) -> Image.Image:
    """`image` as RGBA, cropped to what it draws, fitted and centered in an ICON_PX square."""
    image = image.convert('RGBA')
    drawn = image.getchannel('A').getbbox()
    if drawn:
        image = image.crop(drawn)
    scale = ICON_PX / max(image.size)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    canvas = Image.new('RGBA', (ICON_PX, ICON_PX))
    canvas.paste(image.resize(size, Image.LANCZOS),
                 ((ICON_PX - size[0]) // 2, (ICON_PX - size[1]) // 2))
    return canvas


def _frame_definitions(index: int, image) -> list:
    """Bitmap, shape and sprite tags of frame `index`; the sprite id is 3 * index + 3."""
    bitmap, shape, sprite = 3 * index + 1, 3 * index + 2, 3 * index + 3
    return [swf.define_bits_lossless2(bitmap, ICON_PX, ICON_PX, premultiplied_argb(square_icon(image))),
            swf.define_shape3_bitmap_rects(shape, [(bitmap, 0, 0, ICON_PX, ICON_PX)]),
            swf.define_sprite(sprite, [swf.place_object2(1, shape)])]


def _movie(tags: list, frames: int) -> bytes:
    """A compressed AS2 movie of `tags` on an ICON_PX stage."""
    size = ICON_PX * swf.TWIPS
    movie = swf.Swf(8, swf.pack_rect(0, size, 0, size), 30 << 8, frames,
                    tags + [swf.Tag(swf.TAG_END, b'')])
    return movie.serialize()


def icon_movie(frames: dict) -> bytes:
    """A movie stopped on an empty frame 1, then one frame per `{label: image}`, in label order."""
    labels = sorted(frames)
    tags = [t for i, label in enumerate(labels) for t in _frame_definitions(i, frames[label])]
    tags += [swf.do_action(assemble(['Stop'])), swf.Tag(swf.TAG_SHOW_FRAME, b'')]
    for i, label in enumerate(labels):
        tags += [swf.frame_label(label), swf.remove_object2(_ICON_DEPTH),
                 swf.place_object2(_ICON_DEPTH, 3 * i + 3, name='icon'),
                 swf.Tag(swf.TAG_SHOW_FRAME, b'')]
    return _movie(tags, len(labels) + 1)


# ---------------------------------------------------------------------------
#  The hook script
# ---------------------------------------------------------------------------

def _module(*path) -> list:
    """Push `_global.TESRT_ItemIcons` and down `path`."""
    return get(*_MODULE, *path)


def _object(pairs: dict) -> list:
    """Push a new object literal of `{name: str value}`."""
    code = []
    for name, value in pairs.items():
        code += [('push', name, value)]
    return code + [('push', len(pairs)), 'InitObject']


def _if_not(condition: list, label: str) -> list:
    """Jump to `label` unless `condition` is true."""
    return condition + ['Not', ('if', label)]


def _substr(target: str, *args: int) -> list:
    """Push `target.substr(*args)`."""
    return call((target,), 'substr', [[('push', a)] for a in args])


def _tag_body() -> list:
    """tag(entry): the type column's text from the type keyword, the icon from the icon keyword."""
    cut = len(TYPE_PREFIX)
    return (set_member(('entry',), 'TESRT_Movie', [('push', UNDEFINED)])
            + _if_not(get('entry', CONDITION_MEMBER) + [('push', UNDEFINED), 'StrictEquals'], 'kept')
            + set_member(('entry',), CONDITION_MEMBER, text('-'))
            + [('label', 'kept')]
            + local('kw', get('entry', 'keywords'))
            + _if_not(get('kw'), 'none')
            + local('icon', [('push', UNDEFINED)])
            + get('kw') + ['Enumerate2', ('label', 'next'), ('store', 0), ('push', None),
                           'Equals2', ('if', 'done')]
            + local('k', [('push', Register(0))])
            + local('head', _substr('k', 0, cut))
            + _if_not(get('head') + text(TYPE_PREFIX) + ['StrictEquals'], 'icon')
            + local('label', _module('labels') + _substr('k', cut) + ['GetMember'])
            + _if_not(get('label'), 'next')
            + set_member(('entry',), 'subTypeDisplay', get('label'))
            + [('label', 'icon')]
            + _if_not(get('head') + text(ICON_PREFIX) + ['StrictEquals'], 'next')
            + assign('icon', _substr('k', cut))
            + [('jump', 'next'), ('label', 'done')]
            + _if_not(get('icon'), 'none')
            + local('n', call(('icon',), 'indexOf', [text(FRAME_SEPARATOR)]))
            + set_member(('entry',), 'TESRT_Movie', text(ICON_MOVIE_DIR + '/')
                         + call(('icon',), 'substr', [[('push', 0)], get('n')])
                         + ['Add2'] + text('.swf') + ['Add2'])
            + set_member(('entry',), 'TESRT_Frame', call(('icon',), 'substr', [
                get('n') + [('push', len(FRAME_SEPARATOR)), 'Add2']]))
            + [('label', 'none')])


def _fit_clip() -> list:
    """Place `clip` over the bounds `b` of SkyUI's icon, as a centered square as wide as their longer side."""
    return (local('w', get('b', 'xMax') + get('b', 'xMin') + ['Subtract'])
            + local('h', get('b', 'yMax') + get('b', 'yMin') + ['Subtract'])
            + local('s', call(('Math',), 'max', [get('w'), get('h')]))
            + set_member(('clip',), '_x', get('b', 'xMin') + get('w') + get('s') + ['Subtract']
                         + [('push', 2), 'Divide', 'Add2'])
            + set_member(('clip',), '_y', get('b', 'yMin') + get('h') + get('s') + ['Subtract']
                         + [('push', 2), 'Divide', 'Add2'])
            + set_member(('clip',), '_xscale', get('s') + [('push', 100.0 / ICON_PX), 'Multiply'])
            + set_member(('clip',), '_yscale', get('clip', '_xscale')))


def _new_row_clip() -> list:
    """`clip` = the row's icon clip, made on first use with an `art` child to load into."""
    return (_if_not(get('clip') + [('push', UNDEFINED), 'StrictEquals'], 'made')
            + assign('clip', call(('row',), 'createEmptyMovieClip', [
                text(_ROW_CLIP), call(('row',), 'getNextHighestDepth', [])]))
            + call(('clip',), 'createEmptyMovieClip', [text('art'), [('push', 1)]]) + ['Pop']
            + set_member(('clip',), 'onLoadInit', _module('loaded'))
            + set_member(('clip',), 'row', get('row'))
            + [('label', 'made')])


def _show_body() -> list:
    """show(row, field, entry): our icon over SkyUI's for a tagged entry, else SkyUI's own."""
    return (local('clip', get('row', _ROW_CLIP))
            + local('movie', get('entry', 'TESRT_Movie'))
            + _if_not(get('movie'), 'plain')
            + local('b', call(('field',), 'getBounds', [get('row')]))
            + _if_not(get('b', 'yMax') + get('b', 'yMin') + ['Greater'], 'plain')
            + _new_row_clip() + _fit_clip()
            + set_member(('clip',), 'frame', get('entry', 'TESRT_Frame'))
            + set_member(('clip',), 'color', get('entry', 'iconColor'))
            + set_member(('field',), '_alpha', [('push', 0)])
            + set_member(('clip',), '_visible', [('push', True)])
            + _if_not(get('clip', 'movie') + get('movie') + ['StrictEquals', 'Not'], 'paint')
            + set_member(('clip',), 'movie', get('movie'))
            + local('loader', [('push', 0), ('push', 'MovieClipLoader'), 'NewObject'])
            + call(('loader',), 'addListener', [get('clip')]) + ['Pop']
            + call(('loader',), 'loadClip', [get('movie'), get('clip', 'art')]) + ['Pop']
            + ret()
            + [('label', 'paint')]
            + call(_MODULE, 'paint', [get('clip')]) + ['Pop'] + ret()
            + [('label', 'plain')]
            + set_member(('field',), '_alpha', [('push', 100)])
            + _if_not(get('clip'), 'end')
            + set_member(('clip',), '_visible', [('push', False)])
            + [('label', 'end')])


def _paint_body() -> list:
    """paint(clip): the clip's frame, tinted as SkyUI tints its own icons."""
    return (call(('clip', 'art'), 'gotoAndStop', [get('clip', 'frame')]) + ['Pop']
            + call(('clip', 'row'), 'changeIconColor', [get('clip', 'art'), get('clip', 'color')])
            + ['Pop'])


def _condition_state(options: int) -> list:
    """Push one sort state of the condition column: its label, its row member, and what it sorts by."""
    member = text('@' + CONDITION_MEMBER)
    label = text('text') + text(CONDITION_LABEL) + text('arrowDown') + [('push', options == _DESCENDING_NUMERIC),
                                                                       ('push', 2), 'InitObject']
    entry = text('text') + member + [('push', 1), 'InitObject']
    by = text('text') + text(CONDITION_MEMBER) + [('push', 2), 'InitArray']
    how = [('push', _ANY_CASE), ('push', options), ('push', 2), 'InitArray']
    return (text('label') + label + text('entry') + entry + text('sortAttributes') + by
            + text('sortOptions') + how + [('push', 4), 'InitObject'])


def _column_body() -> list:
    """column(layout): give an item list layout the condition column, left of the weight, in _CONDITION_VIEWS; once."""
    model = ('layout', '_columnData', 'damageColumn')
    code = _if_not(get(*model), 'end') + _if_not(get('layout', '_viewData', _CONDITION_VIEWS[0]), 'end')
    code += _if_not(get('layout', '_columnData', _CONDITION_COLUMN) + ['Not'], 'end')
    code += local('c', [('push', 0), 'InitObject'])
    for name in ('type', 'states', 'width', 'border'):
        code += set_member(('c',), name, get(*model, name))
    code += set_member(('c',), 'name', text('Condition'))
    code += set_member(('c',), 'state1', _condition_state(_DESCENDING_NUMERIC))
    code += set_member(('c',), 'state2', _condition_state(_ASCENDING_NUMERIC))
    code += set_member(('layout', '_columnData'), _CONDITION_COLUMN, get('c'))
    for view in _CONDITION_VIEWS:
        columns = ('layout', '_viewData', view, 'columns')
        at = call(columns, 'indexOf', [text('weightColumn')])
        code += call(columns, 'splice', [at, [('push', 0)], text(_CONDITION_COLUMN)]) + ['Pop']
    return code + [('label', 'end')]


def _wrap(prototype, method: str, params: tuple, after: list, before: tuple = ()) -> list:
    """Replace `<method>` of the class at `prototype` (a `_global` name or path) with: `before`, the original, then
    `after`; once."""
    path = (prototype,) if isinstance(prototype, str) else prototype
    proto = ('_global', *path, 'prototype')
    saved = 'TESRT_' + method
    original = call(('this',), saved, [get(p) for p in params]) + ['Pop']
    return (_if_not(get(*proto, saved) + [('push', UNDEFINED), 'StrictEquals'], f'{method}_done')
            + set_member(proto, saved, get(*proto, method))
            + set_member(proto, method, [('function', params, list(before) + original + after)])
            + [('label', f'{method}_done')])


def _tag_each() -> list:
    """Run tag() over `list.entryList`."""
    return (local('e', get('list', 'entryList')) + local('i', [('push', 0)])
            + [('label', 'loop')]
            + _if_not(get('i') + get('e', 'length') + ['Less2'], 'done')
            + call(_MODULE, 'tag', [get('e') + get('i') + ['GetMember']]) + ['Pop']
            + assign('i', get('i') + ['Increment'])
            + [('jump', 'loop'), ('label', 'done')])


def _refresh_open_lists() -> list:
    """InvalidateData on every item list already on screen, so it redraws through the hook."""
    return (get('_root') + ['Enumerate2', ('label', 'next'), ('store', 0), ('push', None),
                            'Equals2', ('if', 'done')]
            + assign('m', get('_root') + [('push', Register(0)), 'GetMember'])
            + _if_not(get('m', 'inventoryLists'), 'next')
            + _if_not(get('m', 'inventoryLists', 'itemList', 'layout'), 'draw')
            + call(('m', 'inventoryLists', 'itemList', 'layout'), 'refresh', []) + ['Pop', ('label', 'draw')]
            + call(('m', 'inventoryLists', 'itemList'), 'InvalidateData', []) + ['Pop']
            + [('jump', 'next'), ('label', 'done')])


def hook_program() -> list:
    """Frame 1 of the script movie: the module, both wraps, a redraw, then stop."""
    loaded = call(_MODULE, 'paint', [get('this')]) + ['Pop']
    column = call(_MODULE, 'column', [get('this')]) + ['Pop']
    return (set_member(('_global',), _MODULE[1], [('push', 0), 'InitObject'])
            + set_member(_MODULE, 'column', [('function', ('layout',), _column_body())])
            + set_member(_MODULE, 'labels', _object(TYPE_LABELS))
            + set_member(_MODULE, 'tag', [('function', ('entry',), _tag_body())])
            + set_member(_MODULE, 'show', [('function', ('row', 'field', 'entry'), _show_body())])
            + set_member(_MODULE, 'paint', [('function', ('clip',), _paint_body())])
            + set_member(_MODULE, 'loaded', [('function', ('art',), loaded)])
            + _wrap('InventoryIconSetter', 'processList', ('list',), _tag_each())
            + _wrap('InventoryListEntry', 'formatItemIcon', ('field', 'entry', 'state'),
                    call(_MODULE, 'show', [get('this'), get('field'), get('entry')]) + ['Pop'])
            + _wrap(('skyui', 'components', 'list', 'ListLayout'), 'changeFilterFlag', ('flag',), [], column)
            + _refresh_open_lists()
            + ['Stop'])


def script_movie() -> bytes:
    """The hook script movie TESRuntime.dll loads into SkyUI's item menus."""
    tags = [swf.do_action(assemble(hook_program())), swf.Tag(swf.TAG_SHOW_FRAME, b'')]
    return _movie(tags, 1)
