"""The language the player's Skyrim runs in, and the code page it reads plugin text in.

Skyrim.ini's `[General] sLanguage` names the language. A plugin's text is
read in that language's code page: Windows-1252 for English, UTF-8 for every
other language, as xEdit's Skyrim SE defaults have it.

See: docs/commentary/tes4_export_text_encoding.md#writing-skyrim-text
"""

import functools

from core.user_files import documents_dir, read_ini

#: The language an unset one reads as.
DEFAULT_LANGUAGE = 'english'


def language(profile: str = 'Skyrim Special Edition', ini_name: str = 'Skyrim.ini') -> str:
    """The `[General] sLanguage` of the ini in a game's `profile` folder under My Games, lowercased, else English."""
    ini = read_ini(documents_dir() / 'My Games' / profile / ini_name)
    return ini.get('general', {}).get('slanguage', '').lower() or DEFAULT_LANGUAGE


@functools.lru_cache(maxsize=None)
def text_codec() -> str:
    """The code page Skyrim reads plugin text in: cp1252 in English, else UTF-8."""
    return 'cp1252' if language() == DEFAULT_LANGUAGE else 'utf-8'
