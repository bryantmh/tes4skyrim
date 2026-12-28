"""TES4 binds `||` tighter than `&&` and gives every comparison one tier (Oblivion.exe and FalloutNV.exe's
operator table); Papyrus binds `&&` tighter than `||`, so the emitter keeps the TES4 grouping in parentheses.

See: docs/commentary/script_convert.md#18-operator-precedence-encoded-twice
"""

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.tes4.parser import parse


def _cond(expr: str):
    """The parsed condition of `if <expr>` in a one-line GameMode block."""
    tree = parse(f"scn T\nshort a\nshort b\nshort c\nbegin GameMode\nif {expr}\nendif\nend\n")
    return tree.blocks[0].body[0].cond


def _convert(body: str) -> str:
    """Convert a GameMode block holding `body` as a standalone quest script."""
    src = f"scn T\nshort a\nshort b\nshort c\nshort s\nbegin GameMode\n{body}\nend\n"
    return ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Quest', 'T')


def test_or_binds_tighter_than_and():
    """Nehrim MQ04ScriptFestung: `( state == 18 ) && ( m < 200 ) || ( f < 200 )` is state 18 AND either Kim near."""
    cond = _cond('( a == 18 ) && ( b < 200 ) || ( c < 200 )')
    assert cond.op == '&&'
    assert cond.right.op == '||'


def test_comparisons_share_one_tier_left_to_right():
    """`a == b < c` is `(a == b) < c`: one tier, popped left to right."""
    cond = _cond('a == b < c')
    assert cond.op == '<'
    assert cond.left.op == '=='


def test_papyrus_keeps_the_tes4_grouping():
    """The emitted Papyrus parenthesises the `||` under the `&&`, since Papyrus binds `&&` tighter."""
    out = _convert('if ( a == 18 ) && ( b < 200 ) || ( c < 200 )\n  set s to 1\nendif')
    line = next(text for text in out.splitlines() if '200' in text)
    assert line.strip() == 'If a == 18 && (b < 200 || c < 200)', line
