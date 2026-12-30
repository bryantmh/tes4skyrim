"""Redguard's art by name: models per scene, palettes, texture banks, image colors.

One `RedguardLibrary` per run caches what it parses, so every reader asks it
instead of re-reading archives. A scene's model name resolves as Redguard does:
the scene's own .ROB segment (embedded, or naming a loose .3DC), else a loose
.3D/.3DC file. The art is the software renderer's (3dart) where the copy has it,
else the 3dfx renderer's (fxart), all a GOG install holds.

See: docs/commentary/tes4_export_redguard.md#library
"""

import numpy as np

from .redguard_formats import (ROB_EXTERNAL, load_palette, load_rob, load_texbsi,
                               load_texture_bank, load_world, load_world_ini)
from .redguard_model import load_model, map_like
from .redguard_scene import load_scene
from .redguard_script import flag_table, function_names, load_rtx
from .redguard_soup import load_programs
from .redguard_treble import line_wav

#: The software renderer's art, and the 3dfx renderer's: models of v4.0 and v5.0, TEXBSI texture banks.
ART, FX_ART = '3dart', 'fxart'


def art_folder(files) -> str | None:
    """The folder a copy of the game keeps its models and palettes in; None when it has neither."""
    held = {name.split('/')[0] for name in files.names() if name.endswith('.rob')}
    return next((folder for folder in (ART, FX_ART) if folder in held), None)


class RedguardLibrary:
    """Cached access to Redguard's parsed files over a `RedguardFiles` source."""

    def __init__(self, files, treble=None):
        """Wrap `files` (see redguard_media.open_redguard); `treble` restores the recordings (redguard_treble.Treble)."""
        self.files, self._treble = files, treble
        self.art = art_folder(files) or ART
        self._robs, self._models, self._palettes, self._banks, self._scenes = {}, {}, {}, {}, {}
        self.world_ini = load_world_ini(files.read('WORLD.INI').decode('latin1'))
        self._scripts, self._rtx, self._rtx_bytes, self._functions = {}, None, None, None

    def rob(self, scene: str) -> tuple:
        """(segments by upper name, archive bytes) of the art's <scene>.ROB; ({}, b'') when absent."""
        key = scene.upper()
        if key not in self._robs:
            path = f'{self.art}/{key}.ROB'
            data = self.files.read(path) if self.files.exists(path) else b''
            self._robs[key] = ({s.name.upper(): s for s in load_rob(data)}, data)
        return self._robs[key]

    def model(self, scene: str, name: str):
        """The Model `name` as `scene` draws it, or None when no source holds one."""
        key = (scene.upper(), name.upper())
        if key not in self._models:
            self._models[key] = self._find_model(*key)
        return self._models[key]

    def _find_model(self, scene: str, name: str):
        """The model as drawn; one with frames takes its texture coordinates from the 3dfx copy.

        See: docs/commentary/tes4_export_redguard.md#animated-uvs
        """
        model = self._art_model(scene, name)
        if self.art == ART and model is not None and model.frames and self.files.exists(f'{FX_ART}/{name}.3DC'):
            map_like(model, load_model(self.files.read(f'{FX_ART}/{name}.3DC')))
        return model

    def _art_model(self, scene: str, name: str):
        """Resolve a model through the scene's ROB, then loose files."""
        segments, data = self.rob(scene)
        segment = segments.get(name)
        if segment is not None and segment.kind != ROB_EXTERNAL:
            return load_model(data, segment.offset)
        for ext in ('.3DC', '.3D'):
            path = f'{self.art}/{name}{ext}'
            if self.files.exists(path):
                return load_model(self.files.read(path))
        return None

    def palette(self, name: str) -> list:
        """The 256 (r, g, b) of the art's <name>.COL."""
        key = name.upper()
        if key not in self._palettes:
            self._palettes[key] = load_palette(self.files.read(f'{self.art}/{key}.COL'))
        return self._palettes[key]

    def bank(self, bank_id: int) -> dict:
        """{image: BankImage} of 3dart/TEXTURE.<id>, else of fxart/TEXBSI.<id>; {} when neither exists."""
        if bank_id not in self._banks:
            readers = {f'{ART}/TEXTURE.{bank_id:03d}': load_texture_bank, f'{FX_ART}/TEXBSI.{bank_id:03d}': load_texbsi}
            self._banks[bank_id] = next((load(self.files.read(path)) for path, load in readers.items()
                                         if self.files.exists(path)), {})
        return self._banks[bank_id]

    def image_rgba(self, bank_id: int, image: int, palette: str):
        """(width, height, RGBA bytes) of a bank image through a palette (index 0 clear); None if absent."""
        img = self.bank(bank_id).get(image)
        if img is None:
            return None
        colors = np.array([(*color, 255) for color in self.palette(palette)], np.uint8)
        colors[0] = 0
        return img.width, img.height, colors[np.frombuffer(bytes(img.pixels), np.uint8)].tobytes()

    def scene(self, name: str):
        """The parsed maps/<name>.RGM."""
        key = name.upper()
        if key not in self._scenes:
            self._scenes[key] = load_scene(self.files.read(f'maps/{key}.RGM'))
        return self._scenes[key]

    def world(self, name: str):
        """The parsed maps/<name>.WLD, or None when absent."""
        path = f'maps/{name.upper()}.WLD'
        return load_world(self.files.read(path)) if self.files.exists(path) else None

    def scene_palette(self, scene: str) -> str:
        """The palette WORLD.INI names for a scene's first map id."""
        entries = sorted((m for m in self.world_ini.maps.values() if m.scene == scene.upper()),
                         key=lambda m: m.map_id)
        return entries[0].palette if entries else 'REDGUARD'

    def scripts(self, scene: str) -> tuple:
        """({actor upper: redguard_soup.Program}, [redguard_soup.Call]) of the scene's actor scripts."""
        key = scene.upper()
        if key not in self._scripts:
            self._scripts[key] = load_programs(self.files.read(f'maps/{key}.RGM'), self.scene(key).sections)
        return self._scripts[key]

    def calls(self, scene: str) -> list:
        """Every call the scene's actor scripts make (redguard_soup.Call)."""
        return self.scripts(scene)[1]

    def soup_def(self) -> str:
        """soup386/SOUP386.DEF's text."""
        return self.files.read('soup386/soup386.def').decode('latin1')

    def function_id(self, name: str) -> int:
        """A SOUP function's id by name, -1 when SOUP386.DEF has none."""
        if self._functions is None:
            self._functions = function_names(self.soup_def())
        return self._functions.index(name) if name in self._functions else -1

    def flags(self) -> list:
        """SOUP386.DEF's flags: [(name, starting value)] by index."""
        return flag_table(self.soup_def())

    def rtx_entries(self) -> dict:
        """{tag: redguard_script.RtxEntry} of ENGLISH.RTX."""
        if self._rtx is None:
            self._rtx = load_rtx(self.rtx_bytes())
        return self._rtx

    def rtx_bytes(self) -> bytes:
        """ENGLISH.RTX's bytes (the recordings' PCM), read once."""
        if self._rtx_bytes is None:
            self._rtx_bytes = self.files.read('english.rtx')
        return self._rtx_bytes

    def recording(self, tag: str) -> bytes:
        """A line's recording as a .wav, its treble restored when the library has it; b'' when it was never recorded."""
        return line_wav(self.rtx_bytes(), tag, self.rtx_entries()[tag], self._treble)

    def rtx(self) -> dict:
        """{tag: text} of ENGLISH.RTX."""
        return {tag: e.text for tag, e in self.rtx_entries().items()}
