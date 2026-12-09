"""
The GUI's interactive menu preview: each shared menu built once in a look, then
redrawn for whatever the pointer is over, lit and tooltipped as the runtime does
it: the hovered row, tab, topic or button in `normalOver` (a pressed one keeps
its color), and `StatTip` over an attribute or a skill.

See: docs/commentary/core_gui.md#menu-preview
"""

from PIL import Image, ImageChops

from asset_convert.ui.menu_art import effect_icons
from tools.generators import gen_morrowind_chargen_swf as cg
from tools.generators import gen_morrowind_menu_swf as dlg
from tools.generators import gen_morrowind_stats_swf as st
from tools.generators import menu_preview as mp

#: Each attribute's tooltip text in English, as stat_tip.cpp `kDescription` holds it.
ATTRIBUTE_TEXT = (
    'Affects how much you can carry.', 'Affects your maximum amount of Magicka.',
    'Affects how quickly your Magicka returns.', 'Affects your maximum Stamina.',
    'Affects how quickly your Stamina returns.', 'Affects your Health gain per level.',
    'Affects your ability to deal with other characters and how much they like you.',
    'Affects your chance of a critical hit, and every other action in a small way.')

#: The screens `screens` builds, in order.
LABELS = ('Dialogue', 'Character sheet', 'Level up', 'Class', 'Birthsign')

#: Stage pixels kept round a screen's menu and every tooltip it can show.
MARGIN = 24


def attribute_tip(attribute: int) -> dict:
    """`StatTip::FillAttribute`'s lines for `attribute`."""
    return {'icon': f'TipIcon{attribute}', 'name': mp.ATTRIBUTES[attribute][0], 'attr': '',
            'text': ATTRIBUTE_TEXT[attribute], 'progress': None}


def skill_tip(av: int, skills: dict) -> dict:
    """`StatTip::FillSkill`'s lines for actor value `av`, with a sample progress.

    See: docs/commentary/core_gui.md#menu-preview
    """
    name, text = skills[av]
    return {'icon': f'TipSkill{av}', 'name': name, 'attr': '', 'text': text, 'progress': av * 37 % 100}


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

    def __init__(self, movie, state: dict, font, art, hovers: dict):
        """`hovers`: `{field name: (lit, tip)}`; a lit field turns `normalOver`, a tip shows `StatTip`."""
        self.renderer = mp.Renderer(movie, {**mp.hidden(dlg.FONT_METRICS), **state}, font)
        self.base, self.font = self.renderer.state, font
        self.over, self.pressed = art.colors['normal_over'], art.colors['normal_pressed']
        boxes = field_boxes(self.renderer)
        self.targets = [(name, boxes[name], hover) for name, hover in hovers.items() if name in boxes]
        self.still = self.renderer.render(self.base)
        self.crop = self._crop()
        self.still = self.still.crop(self.crop)

    def _crop(self) -> tuple:
        """The menu's box, grown to hold every tooltip it can show, plus MARGIN."""
        menu = ImageChops.difference(self.still.convert('RGB'),
                                     Image.new('RGB', self.still.size, mp.BACKDROP[:3])).getbbox()
        left, top, right, bottom = menu or (0, 0, dlg.STAGE_W, dlg.STAGE_H)
        for _name, (x, y, w, h), (_lit, tip) in self.targets:
            for corner in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)) if tip else ():
                tx, ty, tw, th = mp.tip_box(tip, corner, self.font)[2]
                left, top = min(left, tx), min(top, ty)
                right, bottom = max(right, tx + tw), max(bottom, ty + th)
        return (max(0, int(left) - MARGIN), max(0, int(top) - MARGIN),
                min(dlg.STAGE_W, int(right) + MARGIN), min(dlg.STAGE_H, int(bottom) + MARGIN))

    def hit(self, point):
        """The target under `point` (stage pixels): `(name, box, (lit, tip))`, or None."""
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
        return (target[0], tuple(round(v) for v in point) if target[2][1] else None)

    def frame(self, point=None):
        """The cropped menu as it looks with the pointer at `point` (stage pixels; None: away)."""
        target = self.hit(point)
        if target is None:
            return self.still
        name, _box_, (lights, tip) = target
        state = dict(self.base)
        if lights and state.get(name, {}).get('color') != self.pressed:
            state[name] = {**state.get(name, {}), 'color': self.over}
        if tip:
            state.update(mp.tip_shown(tip, point, self.font))
        return self.renderer.render(state).crop(self.crop)


def lit(*names) -> dict:
    """Each name as a field that lights under the pointer."""
    return {name: (True, None) for name in names}


def list_hovers(count: int) -> dict:
    """A chargen list: its `count` rows and its OK light."""
    return lit(*[f'Row{i}' for i in range(count)], 'OkCaption')


def stats_hovers(skills: dict) -> dict:
    """The stats sheet: its tabs light; attributes and visible skill rows show their tooltips."""
    hovers = lit('Tab0', 'Tab1')
    hovers.update({f'AttrName{a}': (False, attribute_tip(a)) for a in range(len(mp.ATTRIBUTES))})
    by_name = {name: av for av, (name, _text) in skills.items()}
    rows = mp.skill_rows(skills)[:st.skill_view()[3] // st.ROW_H]
    hovers.update({f'SkillName{row}': (False, skill_tip(by_name[name], skills))
                   for row, (name, value) in enumerate(rows) if value is not None})
    return hovers


def screens(art, export_root: str) -> list:
    """A Screen for each of LABELS, in `art`'s look."""
    font, skills = mp.face(art), mp.skyrim_skills()
    levelup = {f'AttrName{a}': (True, attribute_tip(a)) for a in range(len(mp.ATTRIBUTES))}
    birth = cg.birth_window(art, effect_icons(export_root, mp.LADY_ICONS))
    return [
        Screen(dlg.dialogue_window(art), mp.dialogue_state(font), font, art,
               lit(*[f'Topic{i}' for i in range(len([t for t in mp.TOPICS if t]))], 'Bye')),
        Screen(st.stats_window(art), mp.stats_state(art, mp.tip_hidden(), skills, font), font, art,
               stats_hovers(skills)),
        Screen(st.levelup_dialog(art), mp.levelup_state(font), font, art, {**levelup, **lit('OkCaption')}),
        Screen(cg.class_window(art), mp.class_state(art, False), font, art, list_hovers(len(mp.CLASS_ROWS))),
        Screen(birth, mp.birth_state(art), font, art, list_hovers(len(mp.SIGN_ROWS))),
    ]
