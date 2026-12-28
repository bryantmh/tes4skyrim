"""A menu window's chrome on the stage: its look's drawn frame, or Skyrim's own round it.

See: docs/commentary/morrowind_runtime.md#skyrim-frame
"""

from PIL import Image

from asset_convert.ui import skyrim_frame
from asset_convert.ui.swf import define_shape3_bitmap_rects, define_sprite, place_object2
from asset_convert.ui.ui_menus import picture_tag

#: Skyrim's frame round a window, a sprite of its pieces.
CHAR_FRAME = 1990


def skyrim_framed(art) -> bool:
    """Whether `art`'s windows stand in Skyrim's own frame."""
    return art.style == 'skyrim' and skyrim_frame.available()


def window_panel(art, width: int, height: int) -> Image.Image:
    """The image a window's boxes and buttons are drawn on: its frame, or clear where Skyrim's stands under it."""
    if skyrim_framed(art):
        return Image.new('RGBA', (width, height), (0, 0, 0, 0))
    return art.compose_frame(width, height, fill=art.background)


def frame_tags(rect: tuple, divider: float = None, over: list = (), crest: bool = False) -> list:
    """Skyrim's frame round window `rect` at depth 1, with character ids `over` above it; `crest`: its dragons too."""
    defined, placed = skyrim_frame.frame_tags(rect, divider, crest)
    placed += [place_object2(depth=len(placed) + 1 + i, character_id=char) for i, char in enumerate(over)]
    return defined + [define_sprite(CHAR_FRAME, placed), place_object2(depth=1, character_id=CHAR_FRAME, name='Window_mc')]


def chrome_tags(art, char_bmp: int, image: Image.Image, origin: tuple) -> list:
    """The composed chrome `image` at depth 1 with its corner at `origin`, in its frame."""
    w, h = image.size
    tags = [picture_tag(char_bmp, image),
            define_shape3_bitmap_rects(char_bmp + 1, [(char_bmp, origin[0], origin[1], w, h)])]
    if skyrim_framed(art):
        return tags + frame_tags((*origin[:2], w, h), over=[char_bmp + 1])
    return tags + [place_object2(depth=1, character_id=char_bmp + 1, name='Window_mc')]
