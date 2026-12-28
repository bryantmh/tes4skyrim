"""Control codes in a source game's texts are spelled as Skyrim's keys."""

from tes5_import.control_tokens import expand_control_tokens


def test_an_instruction_and_a_bare_key():
    """`&X;` is an instruction, `&-X;` the key alone, whatever the code's case."""
    assert expand_control_tokens('To aim, &sUActnBlock;.') == 'To aim, click the right mouse button.'
    assert expand_control_tokens('&-sUActnJump;: Jump') == 'Space: Jump'
    assert expand_control_tokens('To run, &sUActnToggleRun;.') == 'To run, press Caps Lock.'


def test_a_named_button_and_an_unknown_code():
    """A button is its name; a code nobody names stays as written."""
    assert expand_control_tokens('&sXBLStick;: Move') == 'Left stick: Move'
    assert expand_control_tokens('Salt &sPepper; & more;') == 'Salt &sPepper; & more;'
