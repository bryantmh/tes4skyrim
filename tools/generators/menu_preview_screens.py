"""
The GUI's interactive menu preview: each shared menu built once in a look, then
redrawn for whatever the pointer is over, lit and tooltipped as the runtime does
it: the hovered row, topic or button in `normalOver` (a pressed one keeps
its color), the sheet's highlight, and `StatTip` over an attribute. A click on
one of the sheet's tabs opens it.

See: docs/commentary/core_gui.md#menu-preview
"""

from typing import NamedTuple

from PIL import Image, ImageChops

from asset_convert.ui.menu_art import effect_icons
from tools.generators import gen_morrowind_chargen_swf as cg
from tools.generators import gen_morrowind_menu_swf as dlg
from tools.generators import gen_morrowind_stats_swf as st
from tools.generators import gen_sheet_swf as sh
from tools.generators import menu_preview as mp

#: Each attribute's tooltip text in English, as stat_tip.cpp `kDescription` holds it.
ATTRIBUTE_TEXT = (
    'Affects how much you can carry.', 'Affects your maximum amount of Magicka.',
    'Affects how quickly your Magicka returns.', 'Affects your maximum Stamina.',
    'Affects how quickly your Stamina returns.', 'Affects your Health gain per level.',
    'Affects your ability to deal with other characters and how much they like you.',
    'Affects your chance of a critical hit, and every other action in a small way.')

#: The skills each attribute governs, as `StatTip::FillAttribute` lists them with Morrowind's skills loaded.
ATTRIBUTE_SKILLS = ('One-handed, Two-handed', 'Alchemy, Conjuration', 'Alteration, Destruction, Restoration',
                    'Archery, Pickpocket, Lockpicking, Sneak', 'Light Armor', 'Block, Smithing, Heavy Armor',
                    'Speech, Illusion', '')

#: The screens `screen` builds, in order.
LABELS = ('Dialogue', 'Character sheet', 'Level up', 'Class', 'Birthsign')

#: Stage pixels kept round a screen's menu and every tooltip it can show.
MARGIN = 24


class Hover(NamedTuple):
    """What the pointer does over a field: lights it, shows `tip`, changes `state`; `box` is the area when not its own."""

    lit: bool = False
    tip: dict = None
    box: tuple = None
    state: tuple = ()


def attribute_tip(attribute: int) -> dict:
    """`StatTip::FillAttribute`'s lines for `attribute`."""
    skills = ATTRIBUTE_SKILLS[attribute]
    return {'icon': f'TipIcon{attribute}', 'name': mp.ATTRIBUTES[attribute][0],
            'text': ATTRIBUTE_TEXT[attribute] + (f'\n\nSkills: {skills}' if skills else '')}


def field_boxes(renderer) -> dict:
    """`{name: (x, y, w, h)}` of every text field showing text, where the renderer's state puts it."""
    out = {}
    for place in renderer.roots:
        kind, body = renderer.chars.get(place['char'], (None, None))
        own = renderer.state.get(place['name'], {})
        if kind == 'text':
            out[place['name']] = _box(body, own, (0, 0))
        elif kind == 'sprite':
            at = (own.get('x', place['matrix'][2]), own.get('y', place['matrix'][3]))
            out.update(_child_boxes(renderer, body, at))
    return {name: box for name, box in out.items() if box}


def _child_boxes(renderer, children: list, at: tuple) -> dict:
    """A sprite's text fields' boxes, the sprite placed at `at`."""
    out = {}
    for child in children:
        kind, body = renderer.chars.get(child['char'], (None, None))
        if kind == 'text':
            out[child['name']] = _box(body, renderer.state.get(child['name'], {}),
                                      (at[0] + child['matrix'][2], at[1] + child['matrix'][3]))
    return out


def _box(field: dict, state: dict, origin: tuple):
    """A field's rect on the stage, or None while it is hidden or empty."""
    if not state.get('visible', True) or not state.get('text', field['text']):
        return None
    x, y, w, h = field['rect']
    return (state.get('x', x + origin[0]), state.get('y', y + origin[1]), w, h)


class Screen:
    """One menu in one look: parsed once, drawn with whatever the pointer is over."""

    def __init__(self, renderer, state: dict, art, hovers: dict):
        """The renderer's movie in `state`; `hovers`: `{field name: Hover}`."""
        self.renderer, self.font = renderer, renderer.font
        self.base = renderer.state = {**mp.hidden(dlg.FONT_METRICS), **state}
        self.over, self.pressed = art.colors['normal_over'], art.colors['normal_pressed']
        boxes = field_boxes(self.renderer)
        self.targets = [(name, hover.box or boxes[name], hover) for name, hover in hovers.items() if name in boxes]
        self.still = self.renderer.render(self.base)
        self.crop = self._crop()
        self.still = self.still.crop(self.crop)

    def _crop(self) -> tuple:
        """The menu's box, grown to hold every tooltip it can show, plus MARGIN."""
        menu = ImageChops.difference(self.still.convert('RGB'),
                                     Image.new('RGB', self.still.size, mp.BACKDROP[:3])).getbbox()
        left, top, right, bottom = menu or (0, 0, dlg.STAGE_W, dlg.STAGE_H)
        for _name, (x, y, w, h), hover in self.targets:
            for corner in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)) if hover.tip else ():
                tx, ty, tw, th = mp.tip_box(hover.tip, corner, self.font)[1]
                left, top = min(left, tx), min(top, ty)
                right, bottom = max(right, tx + tw), max(bottom, ty + th)
        return (max(0, int(left) - MARGIN), max(0, int(top) - MARGIN),
                min(dlg.STAGE_W, int(right) + MARGIN), min(dlg.STAGE_H, int(bottom) + MARGIN))

    def hit(self, point):
        """The target under `point` (stage pixels): `(name, box, Hover)`, or None."""
        if point is None:
            return None
        px, py = point
        return next((t for t in self.targets
                     if t[1][0] <= px < t[1][0] + t[1][2] and t[1][1] <= py < t[1][1] + t[1][3]), None)

    def key(self, point) -> tuple:
        """What a frame for `point` depends on: the target, and the pointer while a tip follows it."""
        target = self.hit(point)
        if target is None:
            return ()
        return (target[0], tuple(round(v) for v in point) if target[2].tip else None)

    def frame(self, point=None):
        """The cropped menu as it looks with the pointer at `point` (stage pixels; None: away)."""
        target = self.hit(point)
        if target is None:
            return self.still
        name, _area, hover = target
        state = {**self.base, **dict(hover.state)}
        if hover.lit and state.get(name, {}).get('color') != self.pressed:
            state[name] = {**state.get(name, {}), 'color': self.over}
        if hover.tip:
            state.update(mp.tip_shown(hover.tip, point, self.font))
        return self.renderer.render(state).crop(self.crop)

    def press(self, _point) -> bool:
        """A click at `_point`: whether it changed the picture."""
        return False


class SheetScreen:
    """The character sheet: a Screen for each tab, the one clicked last showing."""

    def __init__(self, art, font):
        """Every tab's page over one parsed movie."""
        renderer = mp.Renderer(sh.sheet_movie(art), {}, font)
        self.pages = [Screen(renderer, mp.sheet_state(art, mp.tip_hidden(), topic), art, sheet_hovers(topic))
                      for topic in mp.sheet_topics()]
        self.at = 0

    @property
    def crop(self) -> tuple:
        """The shown page's crop; every page's is the same."""
        return self.pages[self.at].crop

    def key(self, point) -> tuple:
        """What a frame for `point` depends on: the tab, and `Screen.key`."""
        return (self.at, *self.pages[self.at].key(point))

    def frame(self, point=None):
        """The shown page with the pointer at `point`."""
        return self.pages[self.at].frame(point)

    def press(self, point) -> bool:
        """A click at `point` opens the tab there; whether that changed the picture."""
        target, before = self.pages[self.at].hit(point), self.at
        if target and target[0].startswith('TabName'):
            self.at = int(target[0][len('TabName'):])
        return self.at != before


def lit(*names) -> dict:
    """Each name as a field that lights under the pointer."""
    return {name: Hover(lit=True) for name in names}


def list_hovers(count: int) -> dict:
    """A chargen list: its `count` rows and its OK light."""
    return lit(*[f'Row{i}' for i in range(count)], 'OkCaption')


def highlight(left: float, top: float, width: float, height: float) -> tuple:
    """The sheet's highlight over a row, as `DrawHighlight` places it."""
    return (('Highlight', {'x': left, 'y': top, 'width': width, 'height': height}),)


def sheet_hovers(topic: str) -> dict:
    """The sheet on its `topic` page: attributes and the lines that do something light up; the tabs take a click."""
    out = {f'TabName{i}': Hover() for i in range(len(mp.sheet_topics()))}
    for a in range(len(mp.ATTRIBUTES)):
        row = (*st.on_stage(sh.attribute_row(a), sh.SHEET),)
        out[f'AttrName{a}'] = Hover(tip=attribute_tip(a), box=row, state=highlight(*row))
    left, (x, _y, w, h) = mp.page_left(topic), sh.page_row(0)
    for i, line in enumerate(mp.SHEET_PAGES[topic]):
        row = (left, mp.row_top(i), sh.SHEET[0] + x + w - left, sh.LINE_DY if line.look == 'heading' else h)
        if line.click:
            out[f'RowName{i}'] = Hover(box=row, state=highlight(*row))
    return out


def screen(art, export_root: str, index: int, signs: str):
    """LABELS' screen `index` in `art`'s look; the birthsign menu shows set `signs`' Lady."""
    font, label = mp.face(art), LABELS[index]
    if label == 'Character sheet':
        return SheetScreen(art, font)
    if label == 'Dialogue':
        movie, state = dlg.dialogue_window(art), mp.dialogue_state(font)
        hovers = lit(*[f'Topic{i}' for i in range(len([t for t in mp.TOPICS if t]))], 'Bye')
    elif label == 'Level up':
        movie, state = st.levelup_dialog(art), mp.levelup_state(font)
        hovers = {f'AttrName{a}': Hover(True, attribute_tip(a)) for a in range(len(mp.ATTRIBUTES))} | lit('OkCaption')
    elif label == 'Class':
        movie, state, hovers = cg.class_window(art), mp.class_state(art, False), list_hovers(len(mp.CLASS_ROWS))
    else:
        lines, icons = mp.lady(signs)
        movie, state = cg.birth_window(art, effect_icons(export_root, icons)), mp.birth_state(art, lines)
        hovers = list_hovers(len(mp.SIGN_ROWS))
    return Screen(mp.Renderer(movie, {}, font), state, art, hovers)
