"""The clothes of Redguard's people as the visual overhaul's items: their records, who wears them, and their meshes.

redguard_wardrobe.json names each garment (`items`: name, value, weight, TES4 biped `slots` or Skyrim's own as `biped`, its
`armor` rating if it is armor, and the Skyrim ground mesh it `falls_like`), what every person puts on (`worn_by`, by script or
the start of it), and the clothes only Clavicus Vile, a child, can wear (`made_for`, with what he wears without the overhaul).
Gloves are two items, a left and a right one.
See: docs/commentary/assets_redguard_visual_overhaul.md#clothes-as-items
"""
import json
from pathlib import Path

from asset_convert.character.first_person import FIRST_PERSON_PREFIX, first_person_copy, first_person_path
from asset_convert.character.gauntlet_files import Job, split_file
from asset_convert.character.ground_halves import body_template, convex_body, write_halves_apart
from asset_convert.character.worn_skin import add_skin, borrowed
from asset_convert.collision.cms_builder import GAME_UNITS_PER_HAVOK
from asset_convert.nif.render_shapes import nif_bytes, shapes_of
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes

from .gauntlet_pairs import fields, half_item, with_values
from .record_types.common import escape_value

WARDROBE = Path(__file__).with_name('redguard_wardrobe.json')
#: Where the worn meshes lie below `meshes`, and the list of the skin each leaves bare.
FOLDER, BARE = 'redguard/worn', 'skin.json'
#: The sexes' letters in a mesh's name, and the ends of the weight slider.
SEXES, WEIGHTS = ('m', 'f'), (0, 1)
#: The TES4 slots, upper body and hands, whose garments also hold or hide the forearm's skin (slots 34 and 60).
SLEEVED = 4 | 16
#: The TES4 slot of a pair of gloves, and by hand (left, right) the end of its item's key and the forearm slot it holds.
HANDS, SIDES = 16, (('left', 34), ('right', 60))


def load_wardrobe() -> dict:
    """redguard_wardrobe.json."""
    return json.loads(WARDROBE.read_text(encoding='utf-8'))


def is_pair(item: dict) -> bool:
    """Whether a garment is a pair of gloves, which is two items."""
    return item.get('slots') == HANDS


def export_wardrobe(plugin) -> dict:
    """A CLOT or ARMO record in the overhaul's `plugin` for every garment; {script or kind (upper): the FormIDs worn}."""
    table, made = load_wardrobe(), {}
    for key, item in table['items'].items():
        kind = 'ARMO' if 'armor' in item else 'CLOT'
        hands = [_hand(key, item, kind, side) for side in range(len(SIDES))] if is_pair(item) else [(key, _garment(key, key, item))]
        made[key] = [plugin.form_id(f'clothes:{name}') for name, _ in hands]
        plugin.out[kind] += [(fid, lines) for fid, (_, lines) in zip(made[key], hands)]
    return {script.upper(): [fid for key in worn for fid in made[key]] for script, worn in table['worn_by'].items()}


def _garment(name: str, mesh: str, item: dict) -> list:
    """A garment's lines, its EditorID ending in `name` and its files starting with `mesh`."""
    model = {part: escape_value(f'worn{chr(92)}{mesh}_{part}.nif') for part in (*SEXES, 'gnd')}
    own = ['Skyrim.WeightSlider=1'] + ([f'DATA.ArmorRating={item["armor"] * 100}'] if 'armor' in item else [])
    own += ['Skyrim.CoverSlots=34,60'] if item.get('slots', 0) & SLEEVED else []
    own += [f'Skyrim.BipedSlots={",".join(map(str, item["biped"]))}'] if 'biped' in item else []
    return [f'EditorID=RGClothes_{name}', f'FULL={escape_value(item["name"])}', f'BMDT.BipedFlags={item.get("slots", 0)}', 'BMDT.GeneralFlags=0',
            f'Male.BipedModel.MODL={model["m"]}', f'Female.BipedModel.MODL={model["f"]}', f'Male.WorldModel.MODL={model["gnd"]}',
            f'DATA.Value={item["value"]}', f'DATA.Weight={item["weight"]}', *own]


def _hand(key: str, item: dict, kind: str, side: int) -> tuple:
    """(the key, the lines) of one of a pair's gloves (`side` 0 left, 1 right)."""
    end, forearm = SIDES[side]
    lines = with_values(_garment(f'{key}_{end}', f'{key}_{end}', item), {'Skyrim.CoverSlots': forearm})
    return f'{key}_{end}', half_item(lines, fields(lines) | {'Signature': kind}, {}, side)


def write_wardrobe(folder: Path) -> list:
    """Finish every garment's meshes in the overhaul's `folder`: the skin beside it, its fall, its first-person copies, and
    a pair of gloves' halves; the paths added.

    See: docs/commentary/assets_redguard_visual_overhaul.md#worn-skin
    """
    place, made = Path(folder) / 'meshes' / FOLDER, []
    listed = place / BARE
    bare = json.loads(listed.read_text('utf-8')) if listed.is_file() else {}
    for key, item in load_wardrobe()['items'].items():
        if key not in bare:
            continue
        ground = place / f'{key}_gnd.nif'
        ground.write_bytes(_laid(ground, item))
        for sex in SEXES:
            for weight in WEIGHTS:
                path = place / f'{key}_{sex}_{weight}.nif'
                path.write_bytes(_with_skin(path.read_bytes(), bare[key][sex], sex, weight))
        names = [key]
        if is_pair(item):
            names = [f'{key}_{end}' for end, _ in SIDES]
            made += _split_pair(place, key, names)
        made += [_first_person(place / f'{name}_{sex}_{weight}.nif') for name in names for sex in SEXES for weight in WEIGHTS]
    write_made_for(place, bare)
    print(f'  Clothes: {len(bare)} garments in {place}')
    return [path.relative_to(folder).as_posix().lower() for path in made]


def _first_person(path: Path) -> Path:
    """Write the first-person copy of the worn mesh at `path`; where it is."""
    copy = Path(first_person_path(str(path)))
    copy.write_bytes(nif_bytes(first_person_copy(path.read_bytes())))
    return copy


def _split_pair(place: Path, key: str, names: list) -> list:
    """Write the worn and the ground meshes of a pair of gloves' halves `names` (left, right); their paths.

    See: docs/commentary/assets_redguard_visual_overhaul.md#gloves-apart
    """
    out = [place / f'{name}_gnd.nif' for name in names]
    if not write_halves_apart((place / f'{key}_gnd.nif').read_bytes(), out, GAME_UNITS_PER_HAVOK):
        raise ValueError(f'{key} does not lie apart on the ground')
    jobs = [Job(f'{key}_{sex}', {f'_{weight}': place / f'{key}_{sex}_{weight}.nif' for weight in WEIGHTS}, None,
                tuple(f'{name}_{sex}' for name in names), str(place)) for sex in SEXES]
    for job in jobs:
        if not split_file(job)[1]:
            raise ValueError(f'{job.key} does not come apart into two hands')
        out += [place / f'{half}{weight}.nif' for half in job.halves for weight in job.sources]
    return out


def _halves() -> tuple:
    """What the file names of the gloves' halves start with."""
    return tuple(f'{key}_{end}_' for key, item in load_wardrobe()['items'].items() if is_pair(item) for end, _ in SIDES)


def as_packed(name: str, raw: bytes):
    """A worn mesh `name` as the pack users download may hold it: without Skyrim's skin and falling body; None for one
    the conversion makes: a first-person copy, or half of a pair."""
    if Path(name).name.startswith((FIRST_PERSON_PREFIX.lower(), *_halves())):
        return None
    data = read_nif(raw)
    root, own = data.roots[0], [shape for shape in shapes_of(data) if not borrowed(shape)]
    if root.collision_object is None and len(own) == len(shapes_of(data)):
        return raw
    root.collision_object = None
    root.set_children([child for child in root.children if child not in shapes_of(data) or child in own])
    return nif_bytes(data)


def write_made_for(place: Path, bare) -> None:
    """Finish the clothes that are no items in `place`: ours with the skin they leave `bare`, or where that is None Skyrim's."""
    wanted = {key: mesh for key, mesh in load_wardrobe()['made_for'].items() if bare is None or key in bare}
    for key, stand_in in wanted.items():
        path = place / f'{key}_c_0.nif'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(skyrim_mesh(stand_in) if bare is None else _with_skin(path.read_bytes(), bare[key]['c'], 'c', 0))


def skyrim_mesh(path: str) -> bytes:
    """A mesh of the player's Skyrim by its path below `meshes`, in the form ours are written in."""
    return nif_bytes(read_nif(get_asset_bytes(f'meshes/{path}'.replace(chr(92), '/').lower())))


def _with_skin(raw: bytes, shown: list, sex: str, weight: int) -> bytes:
    """A garment's worn mesh with the skin it leaves bare; as it is when that is done already."""
    data = read_nif(raw)
    if any(borrowed(shape) for shape in shapes_of(data)):
        return raw
    data = read_nif(raw)
    add_skin(data, shown, sex, weight)
    return nif_bytes(data)


def _laid(path: Path, item: dict) -> bytes:
    """A garment's ground model with a body of its own shape that falls and is picked up as Skyrim's own of its kind does."""
    raw = path.read_bytes()
    data = read_nif(raw)
    if data.roots[0].collision_object is not None:
        return raw
    holder = read_nif(skyrim_mesh(item['falls_like']))
    root, falling = holder.roots[0], body_template(holder)
    root.set_children(shapes_of(data))
    root.collision_object = convex_body(falling, root, GAME_UNITS_PER_HAVOK)
    return nif_bytes(holder)
