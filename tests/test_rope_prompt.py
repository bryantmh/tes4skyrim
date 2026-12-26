"""The rope key hints' movie holds what redguard_rope_prompt.cpp drives, laid out by the same numbers.

See: docs/commentary/tes4_export_redguard.md#rope-prompt
"""

import re
from pathlib import Path

from tools.generators import gen_rope_prompt_swf as rope_swf
from tools.generators import menu_preview

RUNTIME = Path(__file__).resolve().parent.parent / 'tes_runtime/legacy/redguard_rope_prompt.cpp'


def _constant(source: str, name: str) -> float:
    """The value of the runtime's `constexpr` number `name`."""
    return float(re.search(rf'constexpr \w+ {name} = ([\d.]+);', source).group(1))


def test_the_movie_holds_what_the_runtime_drives():
    """Every clip and field the runtime names exists, in as many hints as it fills."""
    source = RUNTIME.read_text(encoding='utf-8')
    movie = rope_swf.rope_prompt_movie()
    chars = menu_preview.characters(movie.tags)
    names = [sorted(p['name'] for p in body if p['name']) for kind, body in chars.values() if kind == 'sprite']
    driven = set(re.findall(r'"\.(Cap\w+|Key|Label)\.', source))
    assert driven == {'CapLeft', 'CapMiddle', 'CapRight', 'Key', 'Label'}
    assert ['CapLeft', 'CapMiddle', 'CapRight', 'Icon0', 'Icon1', 'Key', 'Label'] in names
    assert [f'Hint{i}' for i in range(int(_constant(source, 'kHints')))] in names
    assert f'"{Path(rope_swf.MOVIE).stem}"' in source


def test_the_icons_are_the_runtime_s_in_its_order():
    """Frame 2 + n of the icon clip is the runtime's n-th icon, and every key's icon is one of them."""
    source = RUNTIME.read_text(encoding='utf-8')
    listed = re.search(r'kIcons\[\] = \{(.*?)\};', source, re.S).group(1)
    assert tuple(re.findall(r'"([^"]+)"', listed)) == rope_swf.ICONS
    for table in ('kKeyIcons', 'kMouseIcons', 'kPadIcons'):
        rows = re.search(rf'{table}\[\] = \{{(.*?)\}};', source, re.S).group(1)
        assert set(re.findall(r'"([^"]+)"', rows)) <= set(rope_swf.ICONS)


def test_the_cap_and_row_use_the_runtime_numbers():
    """The cap's end pieces are as wide as the runtime places them, and the row fits on the stage."""
    source = RUNTIME.read_text(encoding='utf-8')
    assert rope_swf.CAP_END == _constant(source, 'kCapEnd')
    assert rope_swf.CAP_H == _constant(source, 'kCapLeast')
    assert rope_swf.CAP_OVERLAP * 2 == rope_swf.CAP_END
    assert rope_swf.ROW_Y + rope_swf.CAP_H < 720
