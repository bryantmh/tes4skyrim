"""tes_runtime/legacy/build.bat compiles from any folder: no command passes cmd's line limit."""
import re
from pathlib import Path

import pytest

from tools.release import build_runtime

#: The longest command line cmd runs; it skips a longer one.
CMD_LIMIT = 8191


def expanded_commands(root: str) -> list:
    """build.bat's commands as cmd expands them for a project that lies at `root`."""
    names = {'~dp0': root + '\\tes_runtime\\legacy\\'}
    text = (build_runtime.LEGACY / 'build.bat').read_text(encoding='utf-8')
    commands = []
    for line in re.sub(r'\^\n', '', text).splitlines():
        line = line.replace('%~dp0', names['~dp0'])
        line = re.sub(r'%(\w+)%', lambda m: names.get(m.group(1), m.group(0)), line)
        found = re.match(r'set (\w+)=(.*)', line)
        if found:
            names[found.group(1)] = found.group(2)
        commands.append(line)
    return commands


@pytest.mark.parametrize('length', [40, 150])
def test_no_command_passes_the_cmd_limit(length):
    """A project folder of 150 characters still builds every part."""
    longest = max(expanded_commands('C:\\' + 'x' * (length - 3)), key=len)
    assert len(longest) < CMD_LIMIT, longest[:120]


def test_every_source_named_exists():
    """The incremental build reads the same steps, and each names files that are there."""
    text = (build_runtime.LEGACY / 'build.bat').read_text(encoding='utf-8').split('\n:tests')[0]
    named = {Path(name.replace('\\', '/')).name for name in re.findall(r'[^\s"]+\.cpp', text) if '*' not in name}
    found = {Path(source).name for _, _, sources, _ in build_runtime.compile_steps() for source in sources}
    assert named <= found, sorted(named - found)
