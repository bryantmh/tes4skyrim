"""What Redguard's texture pages show: wood, metal, cloth, earth. Its files name no material and its pages only have numbers.

redguard_materials.json lists the pages of each material, a bank ("16") or one picture of it ("16_9"), which goes before
its bank; a page it does not list is stone.
See: docs/commentary/tes4_export_redguard.md#surface-materials
"""
import json
import re
from pathlib import Path

from .record_types.morrowind_materials import CLOTH, DIRT, GLASS, GRASS, GRAVEL, METAL, ORGANIC, SAND, SKIN, STONE, WOOD, matt_formid

#: The table's words as the codes the Morrowind converter uses.
CODES = {'wood': WOOD, 'metal': METAL, 'cloth': CLOTH, 'organic': ORGANIC, 'bone': SKIN, 'glass': GLASS, 'dirt': DIRT,
         'sand': SAND, 'gravel': GRAVEL, 'grass': GRASS}
#: {bank or page: code}.
PAGES = {page: CODES[word] for word, pages in json.loads(Path(__file__).with_name('redguard_materials.json').read_text('utf-8')).items()
         for page in pages}
#: A page's file name: its bank and picture, and the twin a ground may have.
PAGE = re.compile(r'((\d+)_\d+)[a-z]*\.dds$', re.I)


def page_material(path: str):
    """The material code of a Redguard texture `path`; None when it is not one of its pages."""
    found = PAGE.fullmatch(path.replace('/', chr(92)).rsplit(chr(92), 1)[-1])
    return PAGES.get(found[1], PAGES.get(found[2], STONE)) if found else None


def ground_lines(bank: int, tile: int) -> list:
    """The export lines naming a ground's material, for footsteps and impacts."""
    material = page_material(f'{bank}_{tile}.dds')
    exact = matt_formid(material)
    return [f'HNAM.Material={max(material, 0)}'] + ([f'HNAM.MaterialFormID={exact:08X}'] if exact else [])
