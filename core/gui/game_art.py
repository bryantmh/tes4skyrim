"""The drawing on each game's card.

See: docs/commentary/core_gui.md#game-cards
"""

from functools import lru_cache
from pathlib import Path

import slint

#: Where the drawings are, shipped with the interface files.
ART_DIR = Path(__file__).resolve().parent / "ui" / "games"


@lru_cache(maxsize=None)
def drawing(art: str):
    """The drawing named `art` (`games.KNOWN`) as an image, empty for "": a game without one."""
    return slint.Image.load_from_path(str(ART_DIR / f"{art}.svg")) if art else slint.Image()
