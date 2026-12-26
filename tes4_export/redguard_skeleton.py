"""The clothes of Redguard's skeleton fighters, made at the Meshes step from the player's own Skyrim.

Redguard's skeletons wear a crimson tabard with leather straps, and boots. Skyrim dresses half a skeleton in just such a
torn tabard, in the Stormcloaks' blue and black with soot: it is cleaned and dyed here, and a pair of boots is moved from a
man's legs to a skeleton's.
See: docs/commentary/assets_redguard_visual_overhaul.md#skeleton-clothes
"""
import numpy as np

from asset_convert.character.prn_skin import upgrade_skin_instances
from asset_convert.nif.render_shapes import diffuse_of, lighting_of, nif_bytes, points_of, set_points, shapes_of
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes

from .redguard_swaps import dds, picture, tinted

BONES = 'meshes/actors/draugr/character assets/'
#: The half skeleton in its tabard, the tabard's shape, the whole skeleton, and the boots.
DRESSED, TABARD, BARE = f'{BONES}skeletonnecrostormcloakskin.nif', b'StormCloakSLEEVES', f'{BONES}draugrskeleton.nif'
BOOTS = 'meshes/clothes/merchantclothes/bootsm_1.nif'
#: The mean color of the dyed cloth, and how much bluer than red a texel is when it is wholly cloth.
CRIMSON, CLOTH = (104, 24, 27), 12.0
#: How much larger the boots are made about each bone, for the bones of the feet to stay inside.
ROOMY = 1.1
#: The biped slot everything is worn on, beside the skeleton's own on the head's slot.
BODY = 32


def skeleton_clothes(files: dict, textures: str) -> bytes:
    """The tabard and the boots as one mesh worn over Skyrim's skeleton; the dyed cloth goes into `files`."""
    data = read_nif(get_asset_bytes(DRESSED))
    root = data.roots[0]
    tabard = next(shape for shape in drawn(data) if shape.name == TABARD)
    files[f'{textures}/tabard.dds'] = dds(dyed(picture(get_asset_bytes(diffuse_of(tabard)))))
    lighting_of(tabard).texture_set.textures[0] = f'{textures}/tabard.dds'.replace('/', chr(92)).encode()
    tabard.data.has_vertex_colors = False
    lighting_of(tabard).shader_flags_2.slsf_2_vertex_colors = 0
    boots, legs = drawn(read_nif(get_asset_bytes(BOOTS))), bindings(drawn(read_nif(get_asset_bytes(BARE))))
    for boot in boots:
        refitted(boot, legs)
    root.set_children([child for child in root.children if not isinstance(child, NifFormat.NiTriShape)] + [tabard, *boots])
    for boot in boots:
        rehung(boot, root)
    upgrade_skin_instances(data)
    for shape in (tabard, *boots):
        for part in shape.skin_instance.partitions:
            part.body_part = BODY
    return nif_bytes(data)


def dyed(image):
    """The picture of the tabard with its blue cloth crimson and its leather untouched."""
    cloth = np.clip((image[..., 2] - image[..., 0] + 2) / CLOTH, 0, 1)[..., None]
    out = image.copy()
    out[..., :3] = image[..., :3] * (1 - cloth) + tinted(image, CRIMSON, 0.0)[..., :3] * cloth
    return out


def drawn(data) -> list:
    """The skins drawn in a NIF, their points and their bones' bindings both measured from the file's root."""
    shapes = shapes_of(data)
    for shape in shapes:
        held = shape.skin_instance.data
        turn, shift = np.array(held.skin_transform.rotation.as_list()), np.array(held.skin_transform.translation.as_list())
        for bone, (own, at) in zip(held.bone_list, bindings([shape]).values()):
            bind_to(bone.skin_transform, turn @ own, shift @ own + at)
        bind_to(held.skin_transform, np.eye(3), np.zeros(3))
    return shapes


def bind_to(transform, turn, shift) -> None:
    """Set a skin's `transform` to the matrix `turn` (of points as rows) and `shift`."""
    for row, values in zip(('m_11 m_12 m_13', 'm_21 m_22 m_23', 'm_31 m_32 m_33'), turn.tolist()):
        for name, value in zip(row.split(), values):
            setattr(transform.rotation, name, value)
    transform.translation.x, transform.translation.y, transform.translation.z = shift.tolist()


def bindings(shapes) -> dict:
    """{bone name: (matrix, shift)} that carry points of the skins `shapes` (as rows) into each bone's space."""
    out = {}
    for shape in shapes:
        for bone, held in zip(shape.skin_instance.bones, shape.skin_instance.data.bone_list):
            moved = held.skin_transform
            out.setdefault(bone.name, (np.array(moved.rotation.as_list()), np.array(moved.translation.as_list())))
    return out


def refitted(shape, onto: dict) -> None:
    """Move a skinned `shape` from the bones it was made on to where the same bones lie in the bindings `onto` (one is spelled its own way)."""
    for bone in shape.skin_instance.bones:
        bone.name = next(name for name in onto if name.split(b'[')[0] == bone.name.split(b'[')[0])
    points, own, skin = points_of(shape), bindings([shape]), shape.skin_instance
    moved = np.zeros_like(points)
    for bone, held in zip(skin.bones, skin.data.bone_list):
        (turn, shift), (new_turn, new_shift) = own[bone.name], onto[bone.name]
        index = [weight.index for weight in held.vertex_weights]
        share = np.array([[weight.weight] for weight in held.vertex_weights])
        moved[index] += share * (((points[index] @ turn + shift) * ROOMY - new_shift) @ new_turn.T)
        bind_to(held.skin_transform, new_turn, new_shift)
    set_points(shape, moved)


def rehung(shape, root) -> None:
    """Hang a skinned `shape` of another file on the bones of `root`, bringing along those it lacks."""
    nodes = {block.name: block for block in root.tree() if isinstance(block, NifFormat.NiNode)}
    skin = shape.skin_instance
    skin.skeleton_root = root
    for k, bone in enumerate(skin.bones):
        if bone.name not in nodes:
            bone.set_children([])
            root.add_child(bone)
            nodes[bone.name] = bone
        skin.bones[k] = nodes[bone.name]
