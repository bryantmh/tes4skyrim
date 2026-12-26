"""Minimal Havok hk_2010 packfile XML emitter + hkxcmd compile wrapper.

Emits the exact XML dialect produced/consumed by hkxcmd (`convert -v:XML`),
which the bundled Havok serializer compiles back to a Skyrim LE 32-bit binary
packfile (`convert -v:WIN32`). Round-trip verified byte-count-identical on
vanilla files. Used by the skeleton / character / project / behavior graph
generators for creature conversion.

Generation and validation happen in the WIN32 (32-bit LE) format because the
32-bit hkxcmd can only READ 32-bit packfiles.  Skyrim SE however only LOADS
64-bit (AMD64) havok files — every vanilla SSE hkx has pointer size 8, and a
32-bit project makes the engine silently fail the behavior-graph load,
rendering the actor invisible (collision capsule still works).  So the final
step for anything shipped to the output tree is `convert_hkx_to_amd64()`
(hkxcmd `-v:AMD64`, verified byte-identical to Bethesda's own shipped SSE
dogproject.hkx when run on the LE original).
"""

import os
import shutil
import subprocess
import tempfile

from core.subprocess_flags import POPEN_FLAGS, windows_cmd, to_wine_path
from core.tool_paths import ansi, tool_temp
from asset_convert import paths

HKXCMD = str(paths.HKXCMD)

# class signatures as emitted by hkxcmd for hk_2010.2.0-r1 (grow as needed)
SIGNATURES = {
    'hkRootLevelContainer': '0x2772c11e',
    'hkaAnimationContainer': '0x8dc20333',
    'hkaSkeleton': '0x366e8220',
    'hkaSkeletonMapper': '0x12df42a5',
    'hkMemoryResourceContainer': '0x4762f92a',
    'hkbProjectData': '0x13a39ba7',
    'hkbProjectStringData': '0x76ad60a',
    'hkaSplineCompressedAnimation': '0x792ee0bb',
    'hkaAnimationBinding': '0x66eac971',
    # Animated-object behaviour graphs (asset_convert/havok/hkx_animobject.py);
    # signatures read off vanilla BlackPoolSecretDoor Behavior00.hkx.
    'hkbBehaviorGraph': '0xb1218f86',
    'hkbBehaviorGraphData': '0x95aca5d',
    'hkbBehaviorGraphStringData': '0xc713064e',
    'hkbVariableValueSet': '0x27812d8d',
    'hkbStateMachine': '0x816c1dcb',
    'hkbStateMachineStateInfo': '0xed7f9d0',
    'hkbStateMachineTransitionInfoArray': '0xe397b11e',
    'hkbBlendingTransitionEffect': '0xfd8584fe',
    'BGSGamebryoSequenceGenerator': '0xc8df2d77',
    'hkbCharacterData': '0x300d6808',
    'hkbCharacterStringData': '0x655b42bc',
    'hkbMirroredSkeletonInfo': '0xc6c2da4f',
}


class HkObject:
    def __init__(self, ref: str, klass: str):
        self.ref = ref
        self.klass = klass
        self.params = []       # list of (name, rendered_body, kind)

    # ---- param helpers -------------------------------------------------
    def param(self, name: str, value):
        """Scalar param: string/number/bool/object-ref rendered inline."""
        if isinstance(value, bool):
            value = 'true' if value else 'false'
        self.params.append((name, str(value), 'inline'))
        return self

    def param_array(self, name: str, items, per_line: int = 16):
        """Numeric/ref array: numelements + whitespace-joined tokens."""
        toks = [str(i) for i in items]
        lines = [' '.join(toks[i:i + per_line]) for i in range(0, len(toks), per_line)]
        self.params.append((name, '\n'.join(lines), f'array:{len(toks)}'))
        return self

    def param_strings(self, name: str, items):
        """Array of hkcstring elements."""
        body = '\n'.join(f'<hkcstring>{esc(s)}</hkcstring>' for s in items)
        self.params.append((name, body, f'array:{len(items)}'))
        return self

    def param_structs(self, name: str, structs):
        """Array of anonymous nested hkobjects.

        structs: list of lists of (param_name, value) — values rendered inline.
        """
        parts = []
        for fields in structs:
            inner = '\n'.join(
                f'<hkparam name="{n}">{esc(_scalar(v))}</hkparam>'
                for n, v in fields)
            parts.append(f'<hkobject>\n{_indent(inner)}\n</hkobject>')
        self.params.append((name, '\n'.join(parts), f'array:{len(structs)}'))
        return self

    def param_raw(self, name: str, body: str, numelements=None):
        """Escape hatch: pre-rendered body."""
        kind = 'inline' if numelements is None else f'array:{numelements}'
        self.params.append((name, body, kind))
        return self

    # ---- render --------------------------------------------------------
    def render(self) -> str:
        sig = SIGNATURES.get(self.klass)
        sig_attr = f' signature="{sig}"' if sig else ''
        out = [f'\t<hkobject name="{self.ref}" class="{self.klass}"{sig_attr}>']
        for name, body, kind in self.params:
            if kind == 'inline':
                out.append(f'\t\t<hkparam name="{name}">{body}</hkparam>')
            else:
                n = kind.split(':', 1)[1]
                if body:
                    out.append(f'\t\t<hkparam name="{name}" numelements="{n}">')
                    out.append(_indent(body, 3))
                    out.append('\t\t</hkparam>')
                else:
                    out.append(f'\t\t<hkparam name="{name}" numelements="0"></hkparam>')
        out.append('\t</hkobject>')
        return '\n'.join(out)


class HkxPackfile:
    """A hk_2010.2.0-r1 packfile under construction."""

    def __init__(self, first_id: int = 8):
        self._next = first_id
        self.objects = []

    def new_ref(self) -> str:
        ref = f'#{self._next:04d}'
        self._next += 1
        return ref

    def add(self, klass: str, ref: str = None) -> HkObject:
        obj = HkObject(ref or self.new_ref(), klass)
        self.objects.append(obj)
        return obj

    def render(self, toplevel: HkObject) -> str:
        body = '\n\n'.join(o.render() for o in self.objects)
        return (
            '<?xml version="1.0" encoding="ascii"?>\n'
            f'<hkpackfile classversion="8" contentsversion="hk_2010.2.0-r1" '
            f'toplevelobject="{toplevel.ref}">\n\n'
            '\t<hksection name="__data__">\n\n'
            f'{body}\n\n'
            '\t</hksection>\n\n'
            '</hkpackfile>\n'
        )

    def write_xml(self, path: str, toplevel: HkObject):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'w', encoding='ascii', errors='replace', newline='\n') as f:
            f.write(self.render(toplevel))


def _scalar(v) -> str:
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(v)


def esc(s: str) -> str:
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def _indent(text: str, tabs: int = 2) -> str:
    pad = '\t' * tabs
    return '\n'.join(pad + line for line in text.split('\n'))


def fmt_vec(*vals) -> str:
    """Havok tuple literal: (a b c ...)"""
    return '(' + ' '.join(f'{v:.6f}' for v in vals) + ')'


def fmt_qtransform_rot(q_xyzw) -> str:
    return fmt_vec(*q_xyzw)


# hkxcmd's own argv parser treats a leading '/' as a switch prefix, so an
# absolute POSIX path run under Wine is silently swallowed as an unknown flag
# (verified under Wine 11.0: the plain path dumps hkxcmd's usage text instead
# of running; the Wine 'Z:' + backslash form round-trips to the correct file,
# matching the documented native-Windows forward-slash crash, 0xC0000417).
# xWMAEncode has the identical bug (also verified), so this is the shared
# subprocess_flags helper, not an hkxcmd-only one -- kept under this name
# since asset_convert/havok/kf_writer.py and tools/creature/creature_hkx_diff.py import it.
to_hkxcmd_path = to_wine_path


#: The longest path hkxcmd is given; it overruns a fixed buffer from 256 characters.
HKXCMD_PATH = 240


def run_hkxcmd(options, *files) -> None:
    """Run hkxcmd with `options` on `files`, the last of which it writes; raises when it does not.

    Files with a path longer than HKXCMD_PATH, or with letters hkxcmd cannot read, go through a short folder. The output must end in .hkx or .xml.
    See: docs/commentary/asset_convert_creature.md#hkxcmd-paths
    """
    files = [os.path.abspath(f) for f in files]
    os.makedirs(os.path.dirname(files[-1]), exist_ok=True)
    if max(map(len, files)) <= HKXCMD_PATH and all(map(ansi, files)):
        _launch_hkxcmd(options, files, files)
        return
    with tempfile.TemporaryDirectory(prefix='hkx_', dir=tool_temp()) as folder:
        near = [os.path.join(folder, f'{i}{os.path.splitext(f)[1]}') for i, f in enumerate(files)]
        for far, short in zip(files[:-1], near):
            shutil.copyfile(far, short)
        _launch_hkxcmd(options, near, files)
        shutil.copyfile(near[-1], files[-1])


def _launch_hkxcmd(options, files, named) -> None:
    """One hkxcmd process on `files`; an error names the files as `named`."""
    done = subprocess.run(windows_cmd([HKXCMD, *options, *map(to_hkxcmd_path, files)]), capture_output=True, text=True,
                          **POPEN_FLAGS)
    if done.returncode != 0 or not os.path.isfile(files[-1]):
        raise RuntimeError(f'hkxcmd {" ".join([*options, *named])} failed ({done.returncode}):\n{done.stdout}\n{done.stderr}')


def compile_hkx(xml_path: str, hkx_path: str, fmt: str = 'WIN32') -> None:
    """Compile packfile XML → binary hkx via hkxcmd. Raises on failure."""
    run_hkxcmd(['convert', f'-v:{fmt}'], xml_path, hkx_path)


def decompile_hkx(hkx_path: str, xml_path: str) -> None:
    """Binary hkx → packfile XML via hkxcmd (validation aid)."""
    run_hkxcmd(['convert', '-v:XML'], hkx_path, xml_path)


def convert_hkx_to_amd64(hkx_path: str) -> None:
    """In-place WIN32 → AMD64 packfile conversion (the SSE format).

    Must be the LAST step: hkxcmd (32-bit Havok) cannot read the AMD64
    output back, so all round-trip validation has to happen on the WIN32
    file first.  No-op if the file is already 64-bit.
    """
    hkx_path = os.path.abspath(hkx_path)
    with open(hkx_path, 'rb') as f:
        head = f.read(0x14)
    if len(head) >= 0x11 and head[0x10] == 8:
        return  # already AMD64
    # Temp name must keep the .hkx extension — hkxcmd treats any other
    # extension as a directory name and writes <tmp>\<basename>.
    tmp = hkx_path[:-len('.hkx')] + '.amd64tmp.hkx'
    try:
        run_hkxcmd(['convert', '-v:AMD64'], hkx_path, tmp)
        os.replace(tmp, hkx_path)
    finally:
        if os.path.isfile(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
