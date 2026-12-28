"""
Render the runtime's menu movies to PNGs from their own tags, so a layout or a
menu style can be checked without the game.

It reads the subset the menu generators write -- DefineBitsLossless2, the
bitmap- and solid-rect DefineShape3, DefineSprite, PlaceObject2 and
DefineEditText -- and draws text in the look's face (`face`: MysticCards, or
a look's own glyphs such as Fallout's Monofonto). A STATE stands in for the plugin: per instance name, `text`,
`x`, `y`, `visible`, `width`, `height`, `color` and `alpha`, as the plugin sets them.

    python tools/generators/menu_preview.py --out DIR [--style morrowind|skyrim] [--icons morrowind|oblivion]

writes every menu in sample states (`scenes`).

See: docs/commentary/morrowind_runtime.md#menu-previews
"""

import argparse
import math
import os
import struct
import sys
import zlib
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageChops, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


from asset_convert.ui.menu_art import ICON_SETS, STYLES, effect_icons, menu_art
from asset_convert.ui.swf import TWIPS, BitReader
from asset_convert.ui import ttf_glyphs
from asset_convert.ui.text_faces import GlyphFace, TtfFace
from core.chargen_source import SETS, built_in_signs
from tools.generators import gen_morrowind_chargen_swf as cg
from tools.generators import gen_morrowind_menu_swf as dlg
from tools.generators import gen_sheet_swf as sh
from tools.generators import gen_morrowind_stats_swf as st
from tools.generators import sheet_doll as doll

#: The tags drawn; anything else (the font, the frame tags) is skipped.
TAG_BITS, TAG_SHAPE, TAG_SPRITE, TAG_PLACE, TAG_TEXT = 36, 32, 39, 26, 37

#: PlaceObject3, which also carries a filter list (read for its DropShadow, the outline round bar numbers).
TAG_PLACE_3 = 70

#: DefineEditText flags this reads: HasFont, HasTextColor (byte 1), HasLayout (byte 2).
HAS_FONT, HAS_COLOR, HAS_LAYOUT = 0x01, 0x04, 0x20

#: What the game shows behind a menu: a dark gray, so translucent panels read as such.
BACKDROP = (40, 44, 48, 255)


# ---------------------------------------------------------------------------
# Reading our own tags
# ---------------------------------------------------------------------------

def _rect(reader) -> tuple:
    """A RECT as `(x, y, w, h)` in pixels."""
    bits = reader.ub(5)
    x0, x1, y0, y1 = (reader.sb(bits) / TWIPS for _ in range(4))
    reader.align()
    return (x0, y0, x1 - x0, y1 - y0)


def _matrix(reader) -> tuple:
    """A MATRIX as `(scale_x, scale_y, x, y)`, rotation ignored."""
    sx = sy = 1.0
    if reader.ub(1):
        bits = reader.ub(5)
        sx, sy = reader.sb(bits) / 65536, reader.sb(bits) / 65536
    if reader.ub(1):
        bits = reader.ub(5)
        reader.sb(bits), reader.sb(bits)
    bits = reader.ub(5)
    x, y = reader.sb(bits) / TWIPS, reader.sb(bits) / TWIPS
    reader.align()
    return (sx, sy, x, y)


def _bitmap(data: bytes):
    """A DefineBitsLossless2's premultiplied ARGB as a straight RGBA image."""
    _cid, _fmt, w, h = struct.unpack_from('<HBHH', data)
    argb = np.frombuffer(zlib.decompress(data[7:]), np.uint8).reshape(h, w, 4).astype(np.float32)
    alpha = argb[..., :1]
    rgb = np.where(alpha > 0, argb[..., 1:] * 255.0 / np.maximum(alpha, 1), 0)
    return ('image', Image.fromarray(np.concatenate([rgb, alpha], 2).clip(0, 255)
                                     .astype(np.uint8), 'RGBA'))


def _shape(data: bytes) -> tuple:
    """A DefineShape3's fills: `('bitmap', id, x, y, sx, sy)` or `('solid', rgba, rect)`."""
    reader = BitReader(data, 2)
    bounds = _rect(reader)
    count, at = data[reader.offset], reader.offset + 1
    out = []
    for _ in range(count):
        if data[at] == 0x00:
            out.append(('solid', tuple(data[at + 1:at + 5]), bounds))
            at += 5
            continue
        bitmap = struct.unpack_from('<H', data, at + 1)[0]
        reader = BitReader(data, at + 3)
        sx, sy, x, y = _matrix(reader)
        out.append(('bitmap', bitmap, x, y, sx / TWIPS, sy / TWIPS))
        at = reader.offset
    return ('shape', out)


def _text(data: bytes) -> tuple:
    """A DefineEditText's rect, color, alignment and initial text."""
    reader = BitReader(data, 2)
    rect = _rect(reader)
    at = reader.offset
    flags1, flags2 = data[at], data[at + 1]
    at += 2
    rgb, align = (255, 255, 255), 0
    if flags1 & HAS_FONT:
        at += 4
    if flags1 & HAS_COLOR:
        rgb = tuple(data[at:at + 3])
        at += 4
    if flags2 & HAS_LAYOUT:
        align = data[at]
        at += 9
    at = data.index(b'\0', at) + 1
    initial = data[at:data.index(b'\0', at)].decode('latin1')
    return ('text', {'rect': rect, 'rgb': rgb, 'align': align, 'text': initial})


def _place(data: bytes, code: int = TAG_PLACE) -> dict:
    """A PlaceObject2's or PlaceObject3's depth, character, matrix and name, and the outline
    (`(rgba, blur, strength, dx, dy)`, else None) its DropShadow filter draws; `clip` is the last depth it masks."""
    three = code == TAG_PLACE_3
    flags, depth = data[0], struct.unpack_from('<H', data, 1 + three)[0]
    at, char = 3 + three, None
    if flags & 0x02:
        char = struct.unpack_from('<H', data, at)[0]
        at += 2
    matrix = (1.0, 1.0, 0.0, 0.0)
    if flags & 0x04:
        reader = BitReader(data, at)
        matrix = _matrix(reader)
        at = reader.offset
    name = data[at:data.index(b'\0', at)].decode('latin1') if flags & 0x20 else ''
    at += len(name) + 1 if flags & 0x20 else 0
    clip = struct.unpack_from('<H', data, at)[0] if flags & 0x40 else 0
    outline = _drop_shadow(data, at) if three and data[1] & 0x01 else None
    return {'depth': depth, 'char': char, 'matrix': matrix, 'name': name, 'outline': outline, 'clip': clip}


def _drop_shadow(data: bytes, at: int):
    """A filter list's first DropShadowFilter as `(rgba, blur, strength, dx, dy)`, or None."""
    if data[at] < 1 or data[at + 1] != 0:
        return None
    rgba = tuple(data[at + 2:at + 6])
    blur, _blur_y, angle, distance = (v / 65536 for v in struct.unpack_from('<iiii', data, at + 6))
    strength = struct.unpack_from('<h', data, at + 22)[0] / 256
    return (rgba, blur, strength, round(distance * math.cos(angle)), round(distance * math.sin(angle)))


def _sprite(data: bytes) -> tuple:
    """A DefineSprite's placements."""
    out, at = [], 4
    while at < len(data):
        head = struct.unpack_from('<H', data, at)[0]
        code, size, at = head >> 6, head & 0x3F, at + 2
        if size == 0x3F:
            size, at = struct.unpack_from('<I', data, at)[0], at + 4
        if code in (TAG_PLACE, TAG_PLACE_3):
            out.append(_place(data[at:at + size], code))
        at += size
    return ('sprite', out)


#: Each drawn tag's reader.
READERS = {TAG_BITS: _bitmap, TAG_SHAPE: _shape, TAG_TEXT: _text, TAG_SPRITE: _sprite}


def characters(tags: list) -> dict:
    """Every drawn character by id: `('image'|'shape'|'sprite'|'text', body)`."""
    return {struct.unpack_from('<H', tag.data)[0]: READERS[tag.code](tag.data)
            for tag in tags if tag.code in READERS}


def wrap(font, text: str, width: float) -> list:
    """`text` word-wrapped to `width` in `font`."""
    out = []
    for paragraph in text.split('\n'):
        line = ''
        for word in paragraph.split(' '):
            trial = f'{line} {word}'.strip()
            if line and font.getlength(trial) > width:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return out


def text_height(font, text: str, width: float) -> float:
    """What a field's `textHeight` reads for `text` wrapped to `width`."""
    return len(wrap(font, text, width - 2 * dlg.TEXT_GUTTER)) * sum(font.getmetrics()) \
        + 2 * dlg.TEXT_GUTTER


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

class Renderer:
    """Draws one movie's root display list onto a stage-sized image."""

    def __init__(self, movie, state: dict, font):
        """Reads `movie`'s characters and root placements once; `state` overrides them; text in `font`."""
        self.chars = characters(movie.tags)
        self.roots = sorted((_place(t.data, t.code) for t in movie.tags if t.code in (TAG_PLACE, TAG_PLACE_3)),
                            key=lambda p: p['depth'])
        self.state = state
        self.font = font
        self.sized = {}

    def render(self, state: dict = None):
        """The stage, every visible root instance drawn in depth order (with `state`, if given, from now on)."""
        self.state = self.state if state is None else state
        canvas = Image.new('RGBA', (dlg.STAGE_W, dlg.STAGE_H), BACKDROP)
        for place in self.roots:
            self._instance(canvas, place)
        return canvas

    def _instance(self, canvas, place: dict) -> None:
        """One placed instance, as its state leaves it."""
        state = self.state.get(place['name'], {})
        if not state.get('visible', True):
            return
        kind, body = self.chars.get(place['char'], (None, None))
        if kind == 'text':
            self._text(canvas, body, state, outline=place['outline'])
            return
        sx, sy, x, y = place['matrix']
        x, y = state.get('x', x), state.get('y', y)
        if 'width' in state or 'height' in state:
            w, h = self._size(place['char'])
            sx = state.get('width', w) / max(w, 1e-6)
            sy = state.get('height', h) / max(h, 1e-6)
        self._draw(canvas, place['char'], x, y, sx, sy)

    def _size(self, char: int) -> tuple:
        """A shape or sprite's natural size: its first fill's."""
        kind, body = self.chars[char]
        if kind == 'sprite':
            return self._size(body[0]['char'])
        fill = body[0]
        if fill[0] == 'solid':
            return fill[2][2], fill[2][3]
        image = self.chars[fill[1]][1]
        return image.width * fill[4], image.height * fill[5]

    def _draw(self, canvas, char: int, x: float, y: float, sx: float, sy: float) -> None:
        """A shape's fills, or a sprite's children (each as the state names
        it), at `x`, `y` scaled `sx`, `sy`."""
        kind, body = self.chars[char]
        if kind == 'sprite' and body and body[0]['clip']:
            self._masked(canvas, body, x, y, sx, sy)
            return
        if kind == 'sprite':
            for child in body:
                state = self.state.get(child['name'], {})
                if not state.get('visible', True):
                    continue
                csx, csy, cx, cy = child['matrix']
                if self.chars[child['char']][0] == 'text':
                    self._text(canvas, self.chars[child['char']][1], state, (x + cx, y + cy), child['outline'])
                    continue
                self._draw(canvas, child['char'], x + cx * sx, y + cy * sy, sx * csx, sy * csy)
            return
        for fill in body:
            self._fill(canvas, fill, x, y, sx, sy)

    def _masked(self, canvas, body: list, x: float, y: float, sx: float, sy: float) -> None:
        """A sprite whose first child is a rect masking the second (the radio's waveform)."""
        layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
        w, h = self._size(body[0]['char'])
        _csx, _csy, cx, cy = body[1]['matrix']
        self._draw(layer, body[1]['char'], x + cx * sx, y + cy * sy, sx, sy)
        box = (round(x), round(y), round(x + w * sx), round(y + h * sy))
        canvas.alpha_composite(layer.crop(box), box[:2])

    def _fill(self, canvas, fill: tuple, x: float, y: float, sx: float, sy: float) -> None:
        """One shape fill, scaled and placed."""
        if fill[0] == 'solid':
            fx, fy, w, h = fill[2]
            piece = Image.new('RGBA', (max(1, round(w * sx)), max(1, round(h * sy))), fill[1])
            canvas.alpha_composite(piece, (round(x + fx * sx), round(y + fy * sy)))
            return
        image = self.chars[fill[1]][1]
        size = (max(1, round(image.width * fill[4] * sx)),
                max(1, round(image.height * fill[5] * sy)))
        key = (fill[1], size)
        if key not in self.sized:
            self.sized[key] = image if size == image.size else image.resize(size, Image.LANCZOS)
        canvas.alpha_composite(self.sized[key], (round(x + fill[2] * sx), round(y + fill[3] * sy)))

    def _text(self, canvas, field: dict, state: dict, origin: tuple = (0, 0), outline=None) -> None:
        """A field's text, wrapped and aligned inside its rect, from `origin`; over its `outline` (`_place`'s)."""
        text = state.get('text', field['text'])
        if not text:
            return
        x, y, w, _h = field['rect']
        x, y = state.get('x', x + origin[0]), state.get('y', y + origin[1])
        rgb = state.get('color', field['rgb'])
        pitch = sum(self.font.getmetrics())
        inner = w - 2 * dlg.TEXT_GUTTER
        layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0)) if outline else canvas
        for i, line in enumerate(wrap(self.font, text, inner)):
            room = inner - self.font.getlength(line)
            dx = (0, room, room / 2)[field['align']]
            self.font.draw(layer, (x + dlg.TEXT_GUTTER + dx, y + dlg.TEXT_GUTTER + i * pitch),
                           line, (*rgb, state.get('alpha', 255)))
        if outline:
            canvas.alpha_composite(shadow_of(layer, *outline))
            canvas.alpha_composite(layer)


def shadow_of(layer, rgba: tuple, blur: float, strength: float, dx: int, dy: int):
    """Scaleform's DropShadowFilter of `layer`: alpha box-blurred `blur` px each way, times `strength`, moved."""
    alpha = layer.getchannel('A').filter(ImageFilter.BoxBlur(blur))
    alpha = alpha.point(lambda v: min(255, round(v * strength * rgba[3] / 255)))
    shadow = Image.new('RGBA', layer.size, rgba[:3] + (0,))
    shadow.putalpha(ImageChops.offset(alpha, dx, dy))
    return shadow


def face(art):
    """The face `art`'s look draws text in: its own glyphs (Fallout's Monofonto), else MysticCards."""
    own = getattr(art, 'font', None)
    return GlyphFace(own, dlg.FONT_PX) if own else TtfFace(ttf_glyphs.MYSTIC_CARDS, dlg.FONT_PX)


def render(movie, state: dict, font):
    """`movie` drawn with `state` applied; the 1 px FontMetrics field, which Flash clips away, is left out."""
    return Renderer(movie, {**hidden(dlg.FONT_METRICS), **state}, font).render()


# ---------------------------------------------------------------------------
# Sample states
# ---------------------------------------------------------------------------

def hidden(*names) -> dict:
    """`visible: False` for each name."""
    return {name: {'visible': False} for name in names}


def caption(origin: tuple, rect: tuple, title: str, font) -> dict:
    """The cover and caps parted round the title as the plugin parts them."""
    x, _y, w, _h = rect
    gap = font.getlength(title) + 2 * dlg.CAPTION_PAD
    left = origin[0] + x + (w - gap) / 2
    return {'Cover': {'x': left, 'width': gap}, 'CapLeft': {'x': left - 2},
            'CapRight': {'x': left + gap}}


def tip_hidden() -> dict:
    """Every tooltip piece hidden, as the plugin leaves them when nothing is hovered."""
    names = ['TipTop', 'TipMid', 'TipBottom', 'TipName', 'TipText', 'TipLabel',
             'TipProgress', 'TipBar', 'TipBarCover']
    names += [f'TipIcon{i}' for i in range(st.ATTRIBUTES)]
    return hidden(*names)


def tip_shown(tip: dict, at: tuple, font) -> dict:
    """One tooltip laid out as `StatTip::Place` lays it.

    `tip`: `icon`, `name` and `text`.
    """
    text_h, (left, top, _w, _h) = tip_box(tip, at, font)
    state = tip_hidden()
    state.update({
        'TipTop': {'x': left, 'y': top},
        'TipMid': {'x': left, 'y': top + st.TIP_TOP, 'height': text_h},
        'TipBottom': {'x': left, 'y': top + st.TIP_TOP + text_h},
        tip['icon']: {'x': left + st.TIP_PAD, 'y': top + st.TIP_PAD},
        'TipName': {'x': left + st.tip_name_x(), 'y': top + dlg.text_top(st.TIP_PAD, st.TIP_ICON),
                    'text': tip['name']},
        'TipText': {'x': left + st.TIP_PAD, 'y': top + st.TIP_TOP, 'text': tip['text']}})
    return state


def tip_box(tip: dict, at: tuple, font) -> tuple:
    """`(text height, (left, top, w, h))` of `tip` for a pointer at `at`, as
    `StatTip::Place` puts it: 32 px below, shifted left by the pointer's share of the stage, kept on
    it, and 8 px above the pointer where it would run off the bottom."""
    text_h = text_height(font, tip['text'], st.TIP_W - 2 * st.TIP_PAD)
    h = st.TIP_TOP + text_h + st.TIP_PAD
    left = min(at[0] - at[0] / dlg.STAGE_W * st.TIP_W, dlg.STAGE_W - st.TIP_W)
    top = at[1] + 32 if at[1] + 32 + h <= dlg.STAGE_H else at[1] - h - 8
    return text_h, (left, top, st.TIP_W, h)


#: The sheet's sample character.
ATTRIBUTES = (('Strength', 45), ('Intelligence', 52), ('Willpower', 38), ('Agility', 41),
              ('Speed', 50), ('Endurance', 44), ('Personality', 30), ('Luck', 40))
INFO = (('Level', 3), ('Class', 'Battlemage'), ('Birth Sign', 'The Lady'))


class Row(NamedTuple):
    """One line of a sample page, as `sheet_page.h` has a Line; `look` is heading, lit, faint or plain ("")."""

    name: str
    value: str = ''
    look: str = ''
    meter: float = -1.0
    #: Whether a click on it does something, so it lights under the pointer.
    click: bool = False


def heading(name: str, value: str = '-', click: bool = True) -> Row:
    """A heading, one that opens and closes unless `click` is off."""
    return Row(name, value, 'heading', click=click)


#: The sheet's topics, each with its sample lines.
SHEET_PAGES = {
    'Condition': (heading('Medicine', '', False), Row('Stimpak', '4', 'lit', click=True), Row("Doctor's Bag", '1', click=True),
                  heading('Radiation', 'Minor Radiation Poisoning', False), Row('Rads', '240', meter=0.24),
                  Row('Radiation Resistance', '12%'), Row('RadAway', '2', click=True), Row('Rad-X', '1', click=True)),
    'Standing': (heading('Reputation'), Row('Karma', '120'), Row('Fame', '3'), heading('Factions'),
                 Row('House Telvanni', 'Oathman'), Row('Fighters Guild', 'Apprentice'), heading('Bounty'), Row('Oblivion', '40')),
    'Records': (heading('Oblivion'), Row('Quests Completed', '14'), Row('Locks Picked', '32'), Row('Creatures Killed', '87'),
                heading('New Vegas'), Row('Quests Completed', '5'), Row('Locations Discovered', '21'), Row('Locks Picked', '9')),
    'Radio': (Row('Radio New Vegas', look='lit', click=True), Row('Mojave Music Radio', click=True),
              Row('Black Mountain Radio', look='faint'))}

#: The topics only a Fallout game fills.
FALLOUT_TOPICS = ('Condition', 'Radio')

#: Each limb's condition on the Condition page, in limb order: two hurt, one crippled.
LIMBS = (100, 80, 100, 45, 0, 100)

#: A faint line's opacity, `sheet_view.cpp`'s kFaint.
FAINT_ALPHA = 102


def sheet_topics() -> tuple:
    """The topics the sheet has a tab for: without a Fallout install, those no other game fills are left out."""
    return tuple(t for t in SHEET_PAGES if doll.vault_boy() or t not in FALLOUT_TOPICS)


def sheet_tabs(art, chosen: str) -> dict:
    """The sheet's tabs, centered over the page as `DrawTabs` centers them, `chosen` lit."""
    topics, step, wide = sheet_topics(), sh.TAB_STEP, sh.TAB[0]
    left = sh.SHEET[0] + sh.RIGHT[0] + (sh.RIGHT[2] - (len(topics) * step - (step - wide))) // 2
    state = hidden(*[f'{part}{i}' for part in ('TabBack', 'TabName') for i in range(len(topics), sh.TABS)])
    for i, name in enumerate(topics):
        state[f'TabBack{i}'] = {'x': left + i * step}
        state[f'TabName{i}'] = {'x': left + i * step, 'text': name,
                                'color': art.colors['header' if name == chosen else 'disabled']}
    return state


def page_left(topic: str) -> int:
    """Where the page's rows start on the stage: past the Vault Boy on his page, as `Indent` moves them."""
    return sh.SHEET[0] + sh.page_row(0)[0] + (doll.SIZE[0] if topic == 'Condition' and doll.vault_boy() else 0)


def row_top(row: int) -> int:
    """Page row `row`'s top on the stage."""
    return sh.SHEET[1] + sh.page_row(row)[1]


def page_state(art, topic: str) -> dict:
    """`topic`'s page as `DrawPage` draws it, with nothing highlighted."""
    left, right, font = page_left(topic), sh.SHEET[0] + sh.page_row(0)[0] + sh.page_row(0)[2], face(art)
    state = hidden('Highlight', 'PageScroll', 'PageThumb', 'Mark', 'PageTrack', 'PageFill', 'WaveLine')
    state.update({} if topic == 'Radio' else hidden('WaveMeter', 'Wave'))
    for i, row in enumerate(SHEET_PAGES[topic]):
        lit, head = row.look == 'lit', row.look == 'heading'
        state[f'RowName{i}'] = {'text': row.name, 'color': art.colors['header' if head or lit else 'normal'],
                                'x': left + sh.TEXT_X + (sh.MARK + sh.TEXT_X // 2 if lit else 0),
                                'alpha': FAINT_ALPHA if row.look == 'faint' else 255}
        state[f'RowValue{i}'] = {'text': row.value}
        state[f'RowLine{i}'] = {'visible': head, 'x': left, 'width': right - left}
        if lit:
            state['Mark'] = {'x': left + sh.TEXT_X, 'y': row_top(i) + (sh.ROW_H - sh.MARK) / 2}
        if row.meter >= 0:
            at = {'x': left + 4 * sh.TEXT_X + font.getlength(row.name), 'y': row_top(i) + (sh.ROW_H - sh.METER_H) / 2}
            state.update(PageTrack=at, PageFill={**at, 'width': sh.PAGE_METER_W * row.meter})
    for i in range(len(SHEET_PAGES[topic]), sh.PAGE_ROWS):
        state[f'RowName{i}'] = state[f'RowValue{i}'] = {'text': ''}
        state[f'RowLine{i}'] = {'visible': False}
    return state


def limb_state(shown: bool) -> dict:
    """The Vault Boy with LIMBS as `DrawVaultBoy` draws him, or hidden."""
    state = hidden(*[f'Face{i}' for i in range(int(shown), len(doll.FACES))])
    at = [a + b for a, b in zip(sh.SHEET, sh.doll_at())]
    for i, ((x, _y, w, _h), left) in enumerate(zip(doll.bar_rects(at), LIMBS)):
        gone = (w - 4) * (100 - left) / 100
        whole, broken = {'visible': shown and left > 0}, {'visible': shown and left == 0}
        state.update({f'Whole{i}': whole, f'Bar{i}': whole, f'Broken{i}': broken,
                      f'Crippled{i}': {'text': 'CRIPPLED' if broken['visible'] else ''},
                      f'BarCover{i}': {'visible': whole['visible'] and gone > 0, 'x': x + w - 2 - gone, 'width': gone}})
    return state


def sheet_state(art, tip: dict, topic: str = 'Standing') -> dict:
    """The character sheet with a sample character on its `topic` page, and `tip` over it."""
    state = sheet_tabs(art, topic)
    for row, (name, value) in enumerate(INFO):
        state[f'InfoName{row}'], state[f'InfoValue{row}'] = {'text': name}, {'text': str(value)}
    for row, (name, value) in enumerate(ATTRIBUTES):
        state[f'AttrName{row}'], state[f'AttrValue{row}'] = {'text': name}, {'text': str(value)}
        state[f'AttrFill{row}'] = {'width': sh.METER_W * value / 100}
        state[f'AttrGain{row}'], state[f'AttrUp{row}'] = {'text': str(GAINS.get(row, ''))}, {'visible': row in GAINS}
    state.update(page_state(art, topic))
    state.update(limb_state(topic == 'Condition'))
    state.update(tip)
    return state


#: The level-up sample: each attribute's multiplier, and the two already chosen.
GAINS = {0: 3, 1: 2, 5: 2, 7: 1}
CHOSEN = (0, 5)


def levelup_state(font) -> dict:
    """The level-up dialog mid-step: two coins spent, multipliers shown."""
    origin = st.dialog_origin()
    state = {f'Class_{name}': {'visible': name == 'warrior'} for name in st.CLASSES}
    best = max(range(len(ATTRIBUTES)), key=lambda a: (GAINS.get(a, 1), -a))
    state.update({f'AttrPic{a}': {'visible': a == best} for a in range(len(ATTRIBUTES))})
    state['LevelText'] = {'text': 'You have ascended to Level 3.'}
    state['Description'] = {'text': 'Through discipline and training your skills have grown. '
                                    'Choose three attributes to raise.'}
    state['OkCaption'] = {'text': 'OK'}
    for attribute, (name, value) in enumerate(ATTRIBUTES):
        x, _y = st.grid_row(attribute)
        gain = GAINS.get(attribute, 1)
        state[f'Mult{attribute}'] = {'text': f'x{gain}' if gain > 1 else ''}
        state[f'AttrName{attribute}'] = {'text': name}
        state[f'AttrValue{attribute}'] = {
            'text': str(value + (gain if attribute in CHOSEN else 0)),
            'x': origin[0] + x + st.MULTIPLIER_W + font.getlength(name) + 4}
    for coin, attribute in enumerate(CHOSEN):
        x, y = st.grid_row(attribute)
        shift = st.MULTIPLIER_W if GAINS[attribute] > 1 else 0
        state[f'Coin{coin}'] = {'x': origin[0] + x + st.MULTIPLIER_W - 22 - shift,
                                'y': origin[1] + y + (st.GRID_ROW_H - st.COIN) / 2}
    state['Coin2'] = {'x': origin[0] + st.COIN_ROW[2] / 2 - st.COIN / 2,
                      'y': origin[1] + st.COIN_ROW[1]}
    state.update(tip_hidden())
    return state


#: The dialogue sample's history and topics.
HISTORY = ('Background\n\nI was born in the Imperial City. Like most of my kind, I joined the '
           'Legion as a young man, and served the Emperor in many lands.\n\nduties\n\nYou are a '
           'Blade now, a Novice of the order.')
TOPICS = ('Barter', 'Persuasion', '', 'Blades', 'background', 'duties', 'latest rumors',
          'little advice', 'little secret', 'my trade', 'Nerevarine', 'orders',
          'specific place')


def topic_rows(items: tuple) -> dict:
    """The topic list as `PushTopics` lays it out: each item ('' is the separator) in its own row height,
    the fields filled in order, the rule at the bottom of its separator, unused fields hidden."""
    top = dlg.window_origin()[1] + dlg.client_rect(dlg.TOPICS)[1] + dlg.LIST_INSET
    state, y, field = {}, 0, 0
    for item in items:
        if not item:
            state[dlg.SPRITE_TOPIC_LINE] = {'y': top + y + dlg.SEPARATOR_H - 2}
            y += dlg.SEPARATOR_H
            continue
        state[f'Topic{field}'] = {'text': item, 'y': top + y + dlg.ROW_PAD + dlg.text_top(0, dlg.ROW_H)}
        y, field = y + dlg.ROW_H + 2 * dlg.ROW_PAD, field + 1
    state.update(hidden(*[f'Topic{i}' for i in range(field, dlg.TOPIC_FIELDS)]))
    return state


def dialogue_state(font) -> dict:
    """The dialogue window mid-conversation, the persuasion modal hidden."""
    state = caption(dlg.window_origin(), dlg.CAPTION, 'Caius Cosades', font)
    state.update({'Name': {'text': 'Caius Cosades'}, 'History': {'text': HISTORY},
                  'Disposition': {'text': '62'}, 'Bye': {'text': 'Goodbye'}})
    state.update(topic_rows(TOPICS))
    state.update(hidden('Persuade', 'PersuadeTitle', 'PersuadeGold', 'PersuadeCancel',
                        *[f'PersuadeRow{i}' for i in range(dlg.MODAL_ROWS)]))
    return state


#: The class menu sample: a few classes, the chosen one, and a custom class's picks.
CLASS_ROWS = ('Acrobat', 'Agent', 'Archer', 'Assassin', 'Barbarian', 'Bard', 'Battlemage')
SIGN_ROWS = ('The Apprentice', 'The Atronach', 'The Lady', 'The Lord', 'The Lover',
             'The Mage', 'The Ritual')


def list_state(art, rows: tuple, chosen: int) -> dict:
    """A list's rows with `chosen` lit, as the plugin colors them."""
    state = {f'Row{i}': {'text': name} for i, name in enumerate(rows)}
    state[f'Row{chosen}']['color'] = art.colors['normal_pressed']
    return state


def class_state(art, custom: bool) -> dict:
    """The class menu on Battlemage, or on a custom class with two picks made."""
    state = list_state(art, CLASS_ROWS, 6)
    state.update({f'Class_{name}': {'visible': name == 'battlemage'} for name in st.CLASSES})
    state.update({'SpecHeader': {'text': 'Specialization:'}, 'SpecName': {'text': 'Magic'},
                  'FavHeader': {'text': 'Favorite Attributes:'},
                  'Fav0': {'text': 'Strength'}, 'Fav1': {'text': 'Intelligence'},
                  'OkCaption': {'text': 'OK'}})
    names = [name for name, _value in ATTRIBUTES]
    if custom:
        state.update({f'Pick{a}': {'text': name} for a, name in enumerate(names)})
        state.update({'Pick0': {'text': 'Strength', 'color': art.colors['normal_pressed']},
                      'Pick1': {'text': 'Intelligence', 'color': art.colors['normal_pressed']},
                      'PickHeader': {'text': 'Favorite Attributes:'},
                      'NameLabel': {'text': 'Name'}, 'NameText': {'text': 'SpellBlade_'},
                      'SpecName': {'text': 'Combat'}})
        state.update(hidden('Description'))
    else:
        state['Description'] = {'text': 'Wizard-warriors trained in both lethal spellcasting '
                                        'and heavily armored combat.'}
        state.update(hidden('PickHeader', 'NameLabel', 'NameText', 'NameBox',
                            *[f'Pick{a}' for a in range(len(names))]))
    return state


def lady(signs: str) -> tuple:
    """(The Lady's lines in sign set `signs`, `{icon key: install path}` of the icons they show)."""
    rows, icons = built_in_signs(signs)
    lines = next(row['display'] for row in rows if row['name'] == 'The Lady')
    return lines, {key: icons[key] for _kind, key, _text in lines if key}


def birth_state(art, lines: list) -> dict:
    """The birthsign menu on The Lady, whose `lines` (`lady`) are placed as the plugin places them."""
    state = list_state(art, SIGN_ROWS, 2)
    birth = cg.origin(cg.BIRTH_W, cg.BIRTH_H)
    state['Sign_lady'] = {'x': birth[0] + cg.BIRTH_IMAGE[0]}
    left = birth[0] + cg.birth_line(0)[0]
    for row, (kind, key, text) in enumerate(lines):
        color = art.colors['header'] if kind == 'h' else art.colors['normal']
        shift = cg.ICON_INDENT if kind == 'e' else 0
        state[f'Line{row}'] = {'text': text, 'color': color, 'x': left + shift}
        if key:
            state[f'Icon{row}_{key}'] = {'x': left + cg.ICON_LEFT}
    state['OkCaption'] = {'text': 'OK'}
    return state


def button_state(hover: bool, back: bool) -> dict:
    """The perks button in a 16:9 screen's corner, as perks_button.cpp places it."""
    y = dlg.STAGE_H - (st.PERKS_BAR_H + st.BUTTON_GLOW[3]) // 2
    return {'Button': {'x': st.BUTTON_MARGIN, 'y': y}, 'Glow': {'visible': hover},
            'Key': {'text': 'C'},
            'Label': {'text': 'BACK TO PERKS' if back else 'CHARACTER',
                      'color': (255, 255, 255) if hover else st.BUTTON_GRAY}}


def scenes(art, export_root: str) -> list:
    """`(file name, movie, state)` for every sample this writes; the birthsign
    menu's effect icon comes from whichever install holds it."""
    font = face(art)
    lines, icons = lady(next(iter(SETS)))
    sheet, classes = sh.sheet_movie(art), cg.class_window(art)
    attr_x, attr_y, _w, _h = st.on_stage(sh.attribute_row(1), sh.SHEET)
    attribute_tip = tip_shown({'icon': 'TipIcon1', 'name': 'Intelligence', 'text': 'Affects your maximum amount of Magicka.'},
                              (attr_x + 40, attr_y + sh.ATTR_H), font)
    return [('dialogue.png', dlg.dialogue_window(art), dialogue_state(font)),
            ('stats.png', sheet, sheet_state(art, tip_hidden())),
            ('stats_attribute_tip.png', sheet, sheet_state(art, attribute_tip)),
            ('levelup.png', st.levelup_dialog(art), levelup_state(font)),
            ('class.png', classes, class_state(art, False)),
            ('class_custom.png', classes, class_state(art, True)),
            ('birthsign.png', cg.birth_window(art, effect_icons(export_root, icons)),
             birth_state(art, lines)),
            ('perks_button.png', st.perks_button(art), button_state(False, False)),
            ('perks_button_back_hover.png', st.perks_button(art), button_state(True, True))]


def main() -> int:
    """CLI: render every scene in the chosen style into `--out`."""
    ap = argparse.ArgumentParser(description='Render the runtime menus to PNGs.')
    ap.add_argument('--out', required=True)
    ap.add_argument('--export-root', default='export')
    ap.add_argument('--style', choices=STYLES, default=None)
    ap.add_argument('--icons', choices=ICON_SETS, default=None)
    args = ap.parse_args()
    art = menu_art(args.export_root, args.style, args.icons)
    os.makedirs(args.out, exist_ok=True)
    font = face(art)
    for name, movie, state in scenes(art, args.export_root):
        path = os.path.join(args.out, name)
        render(movie, state, font).convert('RGB').save(path)
        print(f'wrote {path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
