"""Items Redguard never had, added to its shops: potions of leaping and slowfalling, a jump ring, and a mortar.

Leaping raises the jump (LegacyRuntime), for the places Cyrus climbed; slowfalling is Morrowind's. The mortar opens
Skyrim's alchemy menu from the inventory; its mesh is Skyrim's hand-held mortar and pestle, read from the player's
game, as one item.
See: docs/commentary/tes4_export_redguard.md#additions
"""

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes

from .record_types.common import escape_value
from .redguard_items import GOLD, GOLD_NAME, REAGENTS, SKYRIM_ITEMS
from .redguard_nif import nif_bytes, textured_shape

#: The import's jump effect; its magnitude is the jump height in percent of Skyrim's.
JUMP_EFFECT, JUMP_PERCENT = 'TESJumpHeight', 500
#: The import's slow fall, and its strength in Morrowind's Potion of Slowfalling (p_slowfall_s).
SLOW_FALL_EFFECT, SLOW_FALL_STRENGTH = 'TESSlowFall', 10
#: How long both potions last, and their value (Skyrim's lowest Fortify Carry Weight is 113).
POTION_SECONDS, POTION_VALUE = 30, 120
#: The potions: key, EditorID, name, the Redguard bottle each is drawn as, effect and strength.
POTIONS = (('added:jump potion', 'RGJumpPotion', 'Potion of Leaping', 'RGItem67StrengthPotion', JUMP_EFFECT, JUMP_PERCENT),
           ('added:slowfall potion', 'RGSlowfallPotion', 'Potion of Slowfalling', 'RGItem03PotionofIronskin',
            SLOW_FALL_EFFECT, SLOW_FALL_STRENGTH))
#: The ring's value (about 4,650 gold in a shop), and Skyrim's emerald ring it is drawn as: ground mesh and armature.
RING_VALUE, RING_GROUND, RING_WORN = 1500, 'Armor\\AmuletsandRings\\GoldRingEmeraldGO.nif', 'Skyrim:08E83D'
#: TES4 CLOT biped flags (right and left ring) and ENCH type (apparel).
RING_FLAGS, WORN_ENCHANTMENT = 0x40 | 0x80, 3
#: Skyrim's mortar and pestle, drawn in one space, and the textures both use: color, then normal and shine.
MORTAR_PARTS = ('mortar', 'pestle')
MORTAR_TEXTURES = {'mortar.dds': 'clutter/alchemyworkbench01.dds', 'mortar_n.dds': 'clutter/alchemyworkbench01_n.dds'}
#: TES4 APPA type (mortar and pestle), and the quality that leaves Skyrim's potion strength as it is.
MORTAR_TYPE, MORTAR_QUALITY, MORTAR_VALUE = 0, 50.0, 15
#: The record types a named item may be.
ITEM_KINDS = ('MISC', 'ALCH', 'APPA', 'ARMO', 'CLOT', 'INGR', 'WEAP')


def export_additions(run) -> None:
    """The potions, the jump ring and the mortar and pestle, with the mortar's mesh and textures."""
    models = {line_value(lines, 'EditorID'): line_value(lines, 'Model.MODL') for _, lines in run.out['ALCH']}
    for key, edid, name, bottle, effect, strength in POTIONS:
        run.out['ALCH'].append((run.form_id(key), [
            f'EditorID={edid}', f'FULL={name}', f'Model.MODL={models[bottle]}', 'DATA.Weight=0.5',
            f'ENIT.Value={POTION_VALUE}', 'ENIT.Flags=1', *runtime_effect(effect, strength, POTION_SECONDS)]))
    enchantment = run.form_id('added:jump enchantment')
    run.out['ENCH'].append((enchantment, ['EditorID=RGJumpRingEnchantment', 'FULL=Leaping', f'ENIT.Type={WORN_ENCHANTMENT}',
                                          'ENIT.Charge=0', 'ENIT.Cost=0', 'ENIT.Flags=0', *jump_effect(JUMP_PERCENT)]))
    run.out['CLOT'].append((run.form_id('added:jump ring'), [
        'EditorID=RGJumpRing', 'FULL=Ring of Leaping', f'ENAM={enchantment}', f'BMDT.BipedFlags={RING_FLAGS}',
        'BMDT.GeneralFlags=0', f'Skyrim.GroundModel={escape_value(RING_GROUND)}', f'Skyrim.Armature={RING_WORN}',
        f'DATA.Value={RING_VALUE}', 'DATA.Weight=0.25']))
    _show_skyrim_reagent(run, REAGENTS['shown'])
    run.out['APPA'].append((run.form_id('added:mortar'), [
        'EditorID=RGMortarAndPestle', 'FULL=Mortar and Pestle', f'Model.MODL={escape_value(_mortar_mesh(run))}',
        f'DATA.Type={MORTAR_TYPE}', f'DATA.Value={MORTAR_VALUE}', 'DATA.Weight=1.0', f'DATA.Quality={MORTAR_QUALITY}']))


def _show_skyrim_reagent(run, shown: dict) -> None:
    """Draw the placed ones of a reagent that is Skyrim's own item with Skyrim's mesh, set down where the bottle stood."""
    bases = {fid: lines for fid, lines in run.out['ACTI'] if line_value(lines, 'FULL') == shown['name']}
    for lines in bases.values():
        lines.append(f'Skyrim.GroundModel={escape_value(shown["model"])}')
    for _, lines in run.out['REFR']:
        if line_value(lines, 'NAME') in bases:
            down = 0 if float(line_value(lines, 'RotX')) else shown['half']
            lines[:] = [f'PosZ={float(ln[5:]) - down}' if ln.startswith('PosZ=') else
                        f'{ln[:5]}0.0' if ln.startswith(('RotX=', 'RotY=')) else ln for ln in lines]


def jump_effect(percent: int) -> list:
    """The one effect of what makes its owner jump `percent` as high for as long as it is held."""
    return runtime_effect(JUMP_EFFECT, percent, 0)


def runtime_effect(effect: str, strength: int, seconds: int) -> list:
    """The one effect of an item that has the runtime do `effect` for `seconds`, 0 for as long as it is held."""
    return ['EffectCount=1', f'Effect[0].EFID={effect}', f'Effect[0].Magnitude={strength}', 'Effect[0].Area=0',
            f'Effect[0].Duration={seconds}', 'Effect[0].Type=Self', 'Effect[0].ActorValue=-1']


def _mortar_mesh(run) -> str:
    """Skyrim's mortar with its pestle standing in it as one NIF, its textures beside it; the mesh's path."""
    folder = run.textures.root / 'items'
    folder.mkdir(parents=True, exist_ok=True)
    for name, source in MORTAR_TEXTURES.items():
        (folder / name).write_bytes(get_asset_bytes(f'textures/{source}'))
    return run.write_mesh('items\\rgmortar.nif', nif_bytes([_part(part) for part in MORTAR_PARTS]))


def _part(part: str):
    """One hand-held Skyrim mesh's geometry as a shape in its own space."""
    nif = read_nif(get_asset_bytes(f'meshes/animobjects/animobject{part}.nif'))
    data = next(block for root in nif.roots for block in root.tree()
                if isinstance(block, NifFormat.NiTriShapeData))
    points, normals = ([(v.x, v.y, v.z) for v in vectors] for vectors in (data.vertices, data.normals))
    uvs = [(uv.u, uv.v) for uv in data.uv_sets[0]]
    return textured_shape(f'RG{part.title()}', 'items\\mortar.dds', False, points, normals, uvs,
                          [(t.v_1, t.v_2, t.v_3) for t in data.triangles])


def form_named(run, item: str) -> str:
    """The FormID of an item by EditorID: Skyrim's, gold, else one of this export's records."""
    if item == GOLD_NAME:
        return GOLD
    if item in SKYRIM_ITEMS:
        return f'Skyrim:{SKYRIM_ITEMS[item]}'
    return next(fid for kind in ITEM_KINDS for fid, lines in run.out[kind] if line_value(lines, 'EditorID') == item)


def line_value(lines: list, key: str) -> str:
    """The value of the first `key=` line, '' when absent."""
    return next((ln.split('=', 1)[1] for ln in lines if ln.startswith(key + '=')), '')
