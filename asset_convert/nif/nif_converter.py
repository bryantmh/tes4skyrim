"""PyFFI-based Oblivion → Skyrim NIF converter.

Replaces mesh_convert/nif_converter.py for the asset_convert pipeline.
Uses PyFFI to read/write NIF files and handles all conversions in-place.
Source files are NEVER modified; converted output is written to dst_path only.

Supported:
  - NiTriStrips → NiTriShape
  - NiTexturingProperty → BSLightingShaderProperty + BSShaderTextureSet
  - NiNode root → BSFadeNode
  - Root rotation baking into children (non-skinned)
  - Inline tangents from NiBinaryExtraData
  - NiControllerManager string palette resolution
  - Havok collision conversion (bhkNiTriStripsShape→bhkCompressedMeshShape via cms_builder)
  - NiParticleSystem removal

Skip reason codes (printed in skip list at end of batch_convert):
  VER   — NIF version is unsupported (too old, unrecognised)
  SKY   — Already Skyrim version, copied as-is
  RD    — Read failed (corrupt/truncated/unknown blocks)
  WR    — Write failed (version-incompatible blocks like NiGeomMorpherController)

`apply_patches()` must run before NifFormat is imported: it fixes
time.clock and the nif.xml conditions PyFFI reads at import time.
`landscape_normals` owns the shared stand-in normal map's path.
"""

import collections as _collections
import json as _json
import io as _io
import logging as _logging
import os
import re
import struct
from pathlib import Path

import numpy as np

from asset_convert import paths
from asset_convert.sources import output_files, source_files
from asset_convert.sources.skyrim_assets import has_asset
from asset_convert.nif.geometry_sanitize import sanitize_geometry_data
from asset_convert.nif.nif_materials_morrowind import carry_havok_material
from asset_convert.nif.nif_converter_morrowind import (
    animate_doors, animation_bone, attach_morrowind_collision, build_skin_partitions,
    disable_specular, is_marker_shape, is_morrowind, keyframe_moved, latch_root_flags,
    write_moved_twin,
    opaque_unblended_shapes,
    run_morrowind_fixups, source_root_flags, strip_collision_nodes,
    strip_spinning_doors)
from asset_convert.nif.trigger_volume import (LIVING_ONLY_EXTRA, write_actor_twin, write_idle_trap_twin,
                                              write_living_only_twin)
from asset_convert.nif.tex_paths import path_bytes, path_text, rewrite_tex_path, texture_rel_path
from asset_convert.nif.shaders import CREATURE_MESH, master_texture_roots, resolve_source_texture
from asset_convert.character.arrow_meshes import fit_arrow_to_draw, write_flight_mesh
from asset_convert.character.child_skin_falloutnv import wear_child_skin
from asset_convert.character.neck_fill import with_neck
from asset_convert.character.skin_replacement import (apply_armor_offset,
                                                     collect_skin_info,
                                                     splice_body_geometry,
                                                     strip_body_skin_geometry)
from asset_convert.character.head_gear import (is_ground_model,
                                               strip_gnd_skin)
from asset_convert.character.morrowind_fill import seat_over_body
from asset_convert.character.prn_skin import get_prn_bone
from asset_convert.character.skin_bone_cap import cap_skin_bones
from asset_convert.nif.nif_passes import (add_animobject_bged, add_end_poses, wrap_root_transform,
                                          add_bsx_flags,
                                          clamped_sequence_names,
                                          collect_sequence_names,
                                          graph_sound_text_keys,
                                          fade_above_rig_root,
                                          move_root_controller,
                                          wrap_geometry_root,
                                          fix_controller_flags,
                                          resolve_palette_strings,
                                          strip_empty_text_keys,
    zero_fallout_root_rotation)
from asset_convert.nif.morphs import (complete_object_palette, emulate_morphs,
                                      normalize_blend_interpolators)
from asset_convert.nif.sequences import (apply_rest_emissive,
                                         apply_rest_visibility,
                                         attach_seq_shader_controllers,
                                         autoplay_ambient_sequences,
                                         match_seq_shader_types,
                                         process_controller_manager)
from asset_convert.character.wearable_plan import (body_part_for_flags,
                                                   body_parts_for_flags,
                                                   mesh_is_female)
from asset_convert.character.wearable_plan_falloutnv import shield_flags
from asset_convert.havok.hkx_skeleton import BONE_RENAMES
from asset_convert.character import wearable_plan as wp
from asset_convert.collision.clutter_plan import latch_clutter_mass
from asset_convert.nif.door_anim_morrowind import latch_source_hinge
from asset_convert.collision.collision_original import latch_original
from asset_convert.nif.door_plan import latch_door_model
from asset_convert.nif.fixture_plan import latch_fixture_model
from asset_convert.nif.wearable_variants import output_root, write_weight_variants
from asset_convert.havok.hkx_animobject import (VANILLA_AUTOPLAY_BGED,
                                                generate_animobject_project)
from asset_convert.nif.addon_nodes_falloutnv import remap_addon_nodes
from asset_convert.nif.addon_roots_falloutnv import wrap_addon_root
from asset_convert.nif.gun_parts_falloutnv import add_gun_part_sequences
from asset_convert.nif.material_alpha_falloutnv import blend_faded_shapes
from asset_convert.nif.particles import (convert_particle_system,
                                        skyrimize_billboard,
                                        wrap_in_billboard)
from asset_convert.nif.nif_flags import NIF_FLAGS
from asset_convert.character.equipment_rig import (add_bow_bend_rig,
                                                   add_creature_equip_nodes,
                                                   add_inv_marker,
                                                   convert_prn,
                                                   convert_root_collision,
                                                   destripify_skin_partitions,
                                                   finalise_inv_markers,
                                                   hang_in_animations,
                                                   prepare_armor_root,
                                                   prepare_creature_rig,
                                                   prepare_worn_armor,
                                                   regen_creature_skins,
                                                   retarget_worn_armor,
                                                   rigid_skin_creature_parts)
from asset_convert.nif.geometry_shader import (process_geometry,
                                               sky_object_type_for)
from asset_convert.character.skyrim_overrides import (
    ARMOR_DEFAULT_BODY_PART,
    ARMOR_GEOMETRY_BODY_PARTS,
    ARMOR_GND_INV_MARKER_ROT_X,
    SBP_32_BODY,
    ARMOR_GND_INV_MARKER_ROT_Y,
    ARMOR_GND_INV_MARKER_ROT_Z,
    ARMOR_GND_INV_MARKER_ZOOM,
    ARMOR_PIECE_OFFSETS,
    ARMOR_PIECE_OFFSETS_PRN,
    OBLIVION_TO_SKYRIM_BONE_MAP,
    SHIELD_INV_MARKER_ROT_X,
    SHIELD_INV_MARKER_ROT_Y,
    SHIELD_INV_MARKER_ROT_Z,
    SHIELD_INV_MARKER_ZOOM,
    TORCH_INV_MARKER_ROT_X,
    TORCH_INV_MARKER_ROT_Y,
    TORCH_INV_MARKER_ROT_Z,
    TORCH_INV_MARKER_ZOOM,
    WEAPON_INV_MARKER_ROT_X,
    WEAPON_INV_MARKER_ROT_Y,
    WEAPON_INV_MARKER_ROT_Z,
    WEAPON_INV_MARKER_ZOOM,
)
from asset_convert.character.dismember_falloutnv import (authored_sections, forearm_pipboy_sleeves,
                                                         hide_dismember_caps, hide_pipboy_sleeves,
                                                         write_sections)
from asset_convert.nif.mesh_scan_emit import record_scan_entry
from asset_convert.collision.collision import (collision_owner,
                                               hoist_collision,
                                               mesh_has_held_body,
                                               remove_empty_collision_nodes)
from asset_convert.collision.collision_anim import node_moves_with_clip
from asset_convert.collision.collision_falloutnv import (
    is_fallout_source, latch_source, merge_static_parts)
from asset_convert.collision.collision_constraints import (enforce_ragdoll_tree,
                        scale_constraint_pivots, strip_marker_collision_bodies)
from asset_convert.nif.tri_reconstruct import (clear_match_groups, fix_missing_triangles,
                              UnreconstructibleGeometry)

from asset_convert.texture.texture_prune import texture_refs_in
from asset_convert.nif.nif_flames import convert_flame_nodes


# ---------------------------------------------------------------------------
# CONSTANTS — edit these to change conversion behaviour
# ---------------------------------------------------------------------------

OUTPUT_VERSION       = 0x14020007  # Skyrim SE NIF version
OUTPUT_USER_VERSION  = 12
OUTPUT_USER_VERSION_2 = 83


#: Convertible source versions; anything else is skipped, not copied.
_SUPPORTED_VERSIONS = {
    0x14000004,  # Gamebryo 20.0.0.4 - the primary Oblivion format
    0x14000005,  # Gamebryo 20.0.0.5
    0x14020007,  # Gamebryo 20.2.0.7 - FO3/FNV
    0x0a020000,  # Gamebryo 10.2.0.0
    0x0a01006a,  # Gamebryo 10.1.0.106
    0x0a010065,  # Gamebryo 10.1.0.101
    0x0a000100,  # NetImmerse 10.0.1.0
    0x0a000102,  # NetImmerse 10.0.1.2
    0x04000002,  # NetImmerse 4.0.0.2 - Morrowind
}

#: Already-Skyrim (version, user_version_2), copied out unchanged.
_SKYRIM_VERSIONS = {
    (0x14020007, 83),  # FO3/FNV share the version, differing only in uv2
}

#: Havok unit scale, Oblivion to Skyrim: bodies, mass centers, primitive dims.
_HAVOK_SCALE = 0.1

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# --- Furniture marker conversion ------------------------------------------
# The full algorithm and data-verified ref/heading/z relations live in
from asset_convert.nif.furniture_markers import (
    ENTRY_BEHIND as _ENTRY_BEHIND,
    ENTRY_FRONT as _ENTRY_FRONT,
    ENTRY_LEFT as _ENTRY_LEFT,
    ENTRY_RIGHT as _ENTRY_RIGHT,
    drop_superseded_markers,
    geometry_center_xy as _geometry_center_xy,
    marker_seats as _marker_seats,
    source_markers,
)
from asset_convert.nif.furniture_travel import latch_sit_travels, latched_sit_travels
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.nif_tangent_space import TANGENT_EXTRA_NAME


def _convert_furniture_markers(markers, root):
    """Convert source BSFurnitureMarker entry points into one Skyrim
    BSFurnitureMarkerNode of seats, z in re-origined coords (floor = 0).

    Returns (frn, origin_shift): the +z translation re-origining the model to
    the vanilla floor-origin convention, which the importer mirrors on the
    REFRs (see furniture_markers.py).  (None, 0.0) without positions.
    """
    seats, shift = _marker_seats(markers, lambda: _geometry_center_xy(root),
                                 latched_sit_travels())
    if not seats:
        return None, 0.0

    frn = NifFormat.BSFurnitureMarkerNode()
    frn.name = b'FRN'
    frn.num_positions = len(seats)
    frn.positions.update_size()
    for ci, seat in enumerate(seats):
        dst = frn.positions[ci]
        dst.offset.x = seat['x']
        dst.offset.y = seat['y']
        dst.offset.z = seat['z'] + shift
        dst.heading = seat['heading']
        dst.animation_type = seat['anim']
        ep = dst.entry_properties
        ep.front = 1 if seat['entry_flags'] & _ENTRY_FRONT else 0
        ep.behind = 1 if seat['entry_flags'] & _ENTRY_BEHIND else 0
        ep.right = 1 if seat['entry_flags'] & _ENTRY_RIGHT else 0
        ep.left = 1 if seat['entry_flags'] & _ENTRY_LEFT else 0
    return frn, shift


def _norm_tex_ref(raw):
    """Normalize a NIF texture path to a key relative to the textures root.

    'Textures\\tes4\\foo\\Bar.DDS' -> 'tes4/foo/bar.dds'.  Returns None for
    anything that isn't a texture (file_name also carries non-DDS paths).
    """
    if not raw:
        return None
    p = path_text(raw).strip().lower().replace('\\', '/').lstrip('/')
    if not p.endswith('.dds'):
        return None
    if p.startswith('textures/'):
        p = p[len('textures/'):]
    return p or None


def _harvest_textures(data, out):
    """Add every texture path the converted NIF references to the set *out*.

    Walks the finished blocks rather than the paths we rewrote, so it also picks
    up textures written by the particle/effect/flip-book branches and by any
    block we pass through untouched.
    """
    def add(raw):
        p = _norm_tex_ref(raw)
        if p:
            out.add(p)

    for root in data.roots:
        if root is None:
            continue
        for block in root.tree():
            tex_set = getattr(block, 'texture_set', None)
            if tex_set is not None:
                for t in tex_set.textures:
                    add(t)
            add(getattr(block, 'source_texture', None))
            add(getattr(block, 'greyscale_texture', None))
            add(getattr(block, 'file_name', None))


def _namespace_slot(raw, src_path, roots):
    """A texture slot's namespaced output path; a non-texture value, and a texture of Skyrim's own, unchanged.

    It is Skyrim's own when Skyrim's archives hold it and neither the mesh's tree nor `roots` do.
    """
    if not _norm_tex_ref(raw):
        return raw
    path = rewrite_tex_path(raw)
    own = resolve_source_texture(path, src_path, roots) is None and has_asset('textures/' + texture_rel_path(raw))
    return raw if own else path_bytes(path)


def _namespace_textures(data, src_path):
    """Point every texture slot of a parsed NIF at the namespaced path its texture ships under."""
    roots = master_texture_roots(os.path.dirname(src_path))
    blocks = {id(b): b for root in data.roots if root is not None for b in root.tree()}
    for block in blocks.values():
        if isinstance(block, NifFormat.BSShaderTextureSet):
            for i, raw in enumerate(block.textures):
                block.textures[i] = _namespace_slot(raw, src_path, roots)
        for attr in ('source_texture', 'greyscale_texture', 'file_name'):
            if getattr(block, attr, None):
                setattr(block, attr, _namespace_slot(getattr(block, attr), src_path, roots))


def _copy_skyrim_nif(src_path, dst_path, textures):
    """Ship an already-Skyrim NIF unchanged except its texture paths, which get the namespace.

    See: docs/commentary/asset_convert_texture.md#already-skyrim-meshes
    """
    os.makedirs(os.path.dirname(dst_path) or '.', exist_ok=True)
    raw = source_files.read_bytes(src_path)
    if not texture_refs_in(raw):
        source_files.copy_to(src_path, dst_path)
        return
    data = NifFormat.Data()
    data.read(_io.BytesIO(raw))
    _namespace_textures(data, str(src_path))
    _harvest_textures(data, textures)
    with open(dst_path, 'wb') as f:
        data.write(f)


def _has_skin(data):
    """Return True if any block in the NIF is a NiSkinInstance."""
    for root in data.roots:
        if root is None:
            continue
        for block in root.tree():
            if isinstance(block, NifFormat.NiSkinInstance):
                return True
    return False


# ---------------------------------------------------------------------------
# Node-level conversion
# ---------------------------------------------------------------------------

def _prune_orphan_roots(data):
    """Drop entries from data.roots that are not scene-graph roots.

    Many Nehrim meshes were authored by tools that leave dangling blocks —
    NiTriShapeData, NiTriStripsData, NiBinaryExtraData, bhkCollisionObject,
    NiTexturingProperty — in the block list with nothing referencing them.
    PyFFI reports every unreferenced block as a root, so data.roots comes back
    as [NiNode, NiTriShapeData, ...].  Every pass here assumes a root is a
    scene node and reads root.controller / root.children, which raises
    AttributeError on those orphans (the castle\\*_far.nif and
    artilleryduell\\flamecannonballnew.nif failures).

    The orphans are unreachable from the real root, so they are dead weight:
    dropping them both fixes the crash and shrinks the output.  Keeps every
    NiAVObject root, and keeps a non-NiAVObject root only if it is the sole
    root (nothing to fall back to — let the later passes deal with it).

    Returns the number of roots removed.
    """
    roots = [r for r in data.roots if r is not None]
    if len(roots) < 2:
        return 0

    keep = [r for r in roots if isinstance(r, NifFormat.NiAVObject)]
    if not keep:
        return 0

    # An orphan is only safe to drop if nothing we keep still references it.
    reachable = set()
    for r in keep:
        for block in r.tree():
            reachable.add(id(block))
    keep_ids = set(id(r) for r in keep)
    keep += [r for r in roots
             if id(r) not in keep_ids and id(r) in reachable]

    removed = len(roots) - len(keep)
    if removed <= 0:
        return 0

    data.roots = keep
    return removed


#: PyFFI defaults endian_type to 0 (BIG); Skyrim NIFs are little-endian.
ENDIAN_LITTLE = 1


#: Node-name prefixes Oblivion uses for geometry that must not ship.
_STRIPPED_NODE_PREFIXES = (b'SecretBigger', b'Secret Bigger', b'EditorMarker')


def _is_stripped_node(node):
    """Whether this node is editor-only or a load-distance hack.

    SecretBigger* are tiny triangles parked far below the origin to inflate
    the bounding sphere; EditorMarker* are hidden in Oblivion by a flag our
    conversion overwrites, and Morrowind's MRK-marked shapes by the engine.
    All render as stray geometry in Skyrim.
    See: docs/commentary/asset_convert_nif.md#nodes-stripped-by-name
    """
    name = getattr(node, 'name', b'') or b''
    if not name:
        return False
    return (any(name.startswith(p) for p in _STRIPPED_NODE_PREFIXES)
            or is_marker_shape(node, source_root_flags()))


def _walk_geometry(node, fix_textures, stats):
    """Convert one shape, or None when it has no usable topology.

    A shape two parents share converts once; later visits reuse that result,
    since a second pass would read the already-stripped properties.
    See: docs/commentary/asset_convert_nif.md#shared-shapes-convert-once
    """
    done = stats.setdefault('_converted_shapes', {})
    if id(node) not in done:
        done[id(node)] = _convert_shape(node, fix_textures, stats)
    return done[id(node)]


def _convert_shape(node, fix_textures, stats):
    """Run `process_geometry` on one shape, or None when it has no topology."""
    try:
        ts = process_geometry(node, fix_textures, stats,
                              sky_type=(stats or {}).get('_sky_type'),
                              norm_tex_ref=_norm_tex_ref)
    except UnreconstructibleGeometry as e:
        name = (node.name.decode('latin-1', 'replace')
                if isinstance(node.name, bytes) else str(node.name))
        print(f"  [warn] dropping triangle-less shape '{name}': {e}")
        stats['shapes_dropped'] = stats.get('shapes_dropped', 0) + 1
        return None
    if (isinstance(node, NifFormat.NiTriStrips)
            and not isinstance(ts, NifFormat.NiTriStrips)):
        stats['strips_fixed'] += 1
    stats['properties_converted'] += 1
    if ts is not node:
        stats.setdefault('_block_map', {})[id(node)] = ts
    return ts


def _string_palette(node):
    """The first NiStringPalette in the subtree, or None."""
    for block in node.tree():
        if isinstance(block, NifFormat.NiStringPalette):
            return block.palette
    return None


def _compact_children(node):
    """Drop the None slots stripped nodes left behind, and repeated links to one child.

    pyffi writes a None ref as -1, but a non-zero num_children with null slots
    can confuse Skyrim. A child linked twice is converted and drawn twice.
    See: docs/commentary/asset_convert_nif.md#a-child-linked-twice
    """
    keep = list({id(c): c for c in node.children if c is not None}.values())
    if len(keep) >= node.num_children:
        return
    node.num_children = len(keep)
    node.children.update_size()
    for i, child in enumerate(keep):
        node.children[i] = child


def _walk_ninode(node, fix_textures, stats):
    """Convert a NiNode in place and recurse into its children."""
    node.flags = NIF_FLAGS | getattr(node, '_mw_frame_hidden', 0)
    if getattr(node, 'num_effects', 0) > 0:
        node.num_effects = 0
        node.effects.update_size()

    if isinstance(getattr(node, 'controller', None),
                  NifFormat.NiControllerManager):
        process_controller_manager(node, _string_palette(node))

    _compact_children(node)
    for i in range(len(node.children)):
        result = walk_node(node, node.children[i], fix_textures, stats)
        if isinstance(result, NifFormat.NiBillboardNode):
            result = skyrimize_billboard(result)
        node.children[i] = result
    _compact_children(node)


def _walk_particle_meshes(node, fix_textures, stats):
    """Convert the meshes a particle system draws: its update modifier holds them, not the scene tree.

    See: docs/commentary/asset_convert_nif.md#mesh-particles
    """
    for modifier in node.modifiers:
        if isinstance(modifier, NifFormat.NiPSysMeshUpdateModifier):
            for i, mesh in enumerate(modifier.meshes):
                modifier.meshes[i] = walk_node(node, mesh, fix_textures, stats)


def walk_node(parent, node, fix_textures, stats):
    """Convert a node and its children; the node that takes the parent's slot.

    None means the node is dropped: an editor marker, a load-distance hack, a
    dynamic effect, or a shape with no reconstructible topology.
    See: docs/commentary/asset_convert_nif.md#nodes-stripped-by-name
    """
    if node is None or _is_stripped_node(node):
        return None

    if isinstance(node, NifFormat.NiParticleSystem):
        convert_particle_system(node, fix_textures)
        _walk_particle_meshes(node, fix_textures, stats)
        node.flags = NIF_FLAGS | (int(node.flags) & 1)
        return node

    if isinstance(node, NifFormat.NiDynamicEffect):
        stats['dynamic_effects_stripped'] = \
            stats.get('dynamic_effects_stripped', 0) + 1
        return None

    if isinstance(node, (NifFormat.NiTriStrips, NifFormat.NiTriShape)):
        return _walk_geometry(node, fix_textures, stats)

    if isinstance(node, NifFormat.NiNode):
        _walk_ninode(node, fix_textures, stats)
    return node


def _run_animation_passes(root, stats):
    """The sequence passes that must follow the geometry walk, in order.

    Order is the contract: morph emulation clones CONVERTED shapes, so it
    follows the walk and precedes rest visibility and sequence-name
    collection; the autoplay split precedes collect_sequence_names so the
    behaviour graph is built from the final names; shader controllers attach
    after the type match, and the rest emissive follows every entry the morph
    bake added; blend normalizing and the palette fill go last.
    See: docs/commentary/asset_convert_nif.md#post-walk-animation-passes
    """
    match_seq_shader_types(root)
    emulate_morphs(root, stats)
    autoplay_ambient_sequences(root, stats)
    apply_rest_visibility(root, stats)
    attach_seq_shader_controllers(root, stats)
    apply_rest_emissive(root, stats)
    normalize_blend_interpolators(root, stats)
    complete_object_palette(root, stats)


def _demote_billboard_root(root, bb_mode):
    """A plain NiNode carrying the billboard root's children and transform.

    The rotation is IDENTITY, not the billboard's: a NiBillboardNode discards
    its own rotation at runtime, so copying it onto the replacement revives a
    value the engine never used and skews the whole subtree.  Direct geometry
    children are re-wrapped in child billboards so the quads still face the
    camera.
    See: docs/commentary/asset_convert_nif.md#billboard-roots
    """
    plain = NifFormat.NiNode()
    plain.name = root.name
    plain.flags = NIF_FLAGS
    plain.translation = root.translation
    plain.rotation.set_identity()
    plain.scale = root.scale
    plain.num_children = root.num_children
    plain.children.update_size()
    for j, c in enumerate(root.children):
        plain.children[j] = c
    plain.num_extra_data_list = root.num_extra_data_list
    plain.extra_data_list.update_size()
    for j, ed in enumerate(root.extra_data_list):
        plain.extra_data_list[j] = ed
    if root.controller is not None:
        plain.controller = root.controller
    for j in range(len(plain.children)):
        c = plain.children[j]
        if isinstance(c, (NifFormat.NiTriShape, NifFormat.NiTriStrips)):
            plain.children[j] = wrap_in_billboard(c, bb_mode)
    return plain


def _normalize_billboard_root(data, i, root):
    """Demote a billboard root over particles, else wrap it; the new root.

    A NiBillboardNode re-orients its ENTIRE subtree every frame, which
    scrambles world-space particle emission -- the invisible flames.
    See: docs/commentary/asset_convert_nif.md#billboard-roots
    """
    if not isinstance(root, NifFormat.NiBillboardNode):
        return root
    has_psys = any(isinstance(b, NifFormat.NiParticleSystem)
                   for b in root.tree())
    if has_psys:
        bb_mode = int(getattr(root, 'billboard_mode', 1)) or 1
        new_root = _demote_billboard_root(root, bb_mode)
    else:
        new_root = NifFormat.NiNode()
        new_root.flags = NIF_FLAGS
        new_root.num_children = 1
        new_root.children.update_size()
        new_root.children[0] = root
    data.roots[i] = new_root
    return new_root


def _repoint_root_refs(root, old_root):
    """Move every back-reference from the replaced root onto the new one.

    old_root leaves data.roots, so pyffi writes any surviving link to it as
    null and Skyrim null-derefs on load.  Three kinds of link point back:
    controller targets (including a NiMultiTargetTransformController's
    extra_targets array), NiDefaultAVObjectPalette entries, and a skinned
    shape's NiSkinInstance.skeleton_root.
    See: docs/commentary/asset_convert_nif.md#dangling-root-back-references
    """
    ctrl = root.controller
    while ctrl is not None:
        if getattr(ctrl, 'target', None) is old_root:
            ctrl.target = root
        for k in range(len(getattr(ctrl, 'extra_targets', ()) or ())):
            if ctrl.extra_targets[k] is old_root:
                ctrl.extra_targets[k] = root
        ctrl = getattr(ctrl, 'next_controller', None)

    mgr = root.controller
    palette = getattr(mgr, 'object_palette', None) if mgr is not None else None
    if palette is not None and hasattr(palette, 'num_objs'):
        for entry in palette.objs:
            if entry.av_object is old_root:
                entry.av_object = root

    for blk in root.tree():
        si = getattr(blk, 'skin_instance', None)
        if si is not None and si.skeleton_root is old_root:
            si.skeleton_root = root


def _walk_root_children(root, fix_textures, stats):
    """Convert every child of the root, then compact the stripped slots."""
    if not hasattr(root, 'children'):
        return
    _compact_children(root)
    for j in range(len(root.children)):
        res = walk_node(root, root.children[j], fix_textures, stats)
        if isinstance(res, NifFormat.NiBillboardNode):
            res = skyrimize_billboard(res)
        root.children[j] = res
    _compact_children(root)


def _remap_replaced_blocks(root, block_map):
    """Re-point second links at the shapes that replaced their strips.

    A NiDefaultAVObjectPalette entry and a NiPSysMeshEmitter's emitter_meshes
    both reference geometry OUTSIDE the children arrays the walk rewrites, so
    each still names the orphaned NiTriStrips.  pyffi re-serialises that block
    because it is still reachable, leaving raw Oblivion strips in a Skyrim
    file, and the engine fails the whole NIF.
    See: docs/commentary/asset_convert_nif.md#second-links-to-replaced-geometry
    """
    if not block_map:
        return
    mgr = root.controller
    palette = getattr(mgr, 'object_palette', None) if mgr is not None else None
    if palette is not None and hasattr(palette, 'num_objs'):
        for entry in palette.objs:
            replacement = block_map.get(id(entry.av_object))
            if replacement is not None:
                entry.av_object = replacement

    for block in root.tree():
        if not isinstance(block, NifFormat.NiPSysMeshEmitter):
            continue
        for mi in range(len(block.emitter_meshes)):
            replacement = block_map.get(id(block.emitter_meshes[mi]))
            if replacement is not None:
                block.emitter_meshes[mi] = replacement


def _hide_emitter_sources(root, stats):
    """Hide the shapes that only say where particles spawn.

    Oblivion hides them with NiMaterialProperty.alpha 0; Skyrim has no such
    property and the conversion forces every node visible, so they shipped as
    solid untextured boxes over the effect.
    See: docs/commentary/asset_convert_nif.md#helper-geometry-must-not-draw
    """
    for block in root.tree():
        if not isinstance(block, NifFormat.NiPSysMeshEmitter):
            continue
        for mesh in block.emitter_meshes:
            if mesh is None:
                continue
            mesh.flags = int(mesh.flags) | 0x0001
            for pi in range(len(mesh.bs_properties)):
                mesh.bs_properties[pi] = None
            stats['emitter_meshes_hidden'] = \
                stats.get('emitter_meshes_hidden', 0) + 1


def _hide_uvless_lit_shapes(root, stats):
    """Drop the shader and hide any lit shape with no UVs.

    A BSLightingShaderProperty ALWAYS samples a diffuse texcoord, so UV-less
    geometry makes it read past the vertex buffer.  Genuine geometry always
    has UVs, so this can only catch helper volumes.
    See: docs/commentary/asset_convert_nif.md#helper-geometry-must-not-draw
    """
    for block in root.tree():
        if not isinstance(block, NifFormat.NiTriBasedGeom):
            continue
        geom_data = getattr(block, 'data', None)
        if geom_data is None or int(getattr(geom_data, 'num_uv_sets', 0) or 0):
            continue
        props = getattr(block, 'bs_properties', None)
        if props is None:
            continue
        lit = [pi for pi, p in enumerate(props)
               if isinstance(p, NifFormat.BSLightingShaderProperty)]
        if not lit:
            continue
        for pi in lit:
            props[pi] = None
        block.flags = int(block.flags) | 0x0001
        stats['uvless_lit_shapes_hidden'] = \
            stats.get('uvless_lit_shapes_hidden', 0) + 1


def _hide_helper_geometry(root, stats):
    """Hide the Oblivion helper volumes that must never be drawn."""
    _hide_emitter_sources(root, stats)
    _hide_uvless_lit_shapes(root, stats)


def _hoist_root_collision(data, root, wrapped, has_constraints, creature):
    """Move a child's collision onto the root, where Skyrim wants it.

    Skipped for a wrapped root (the wrap path already absorbs the transform),
    when the node whose collision the hoist would take (`collision_owner`) is
    really moved by animation, for constrained NIFs
    (the constraint IS the spatial relationship), for creatures (ragdoll
    collision lives on the bones), and for a mesh of held pieces a script
    releases (each piece must fall on its own).  A keyless stub is not
    animation.
    See: docs/commentary/asset_convert_collision.md#keyless-transform-stubs
    """
    if wrapped or has_constraints or creature or mesh_has_held_body(root):
        return
    if not hasattr(root, 'collision_object') or root.collision_object is not None:
        return
    owner = collision_owner(root)
    if owner is not None and node_moves_with_clip(data, root, owner):
        return
    if (is_fallout_source() and merge_static_parts(root)) or hoist_collision(root):
        remove_empty_collision_nodes(root)


def _run_source_fixups(data, stats=None):
    """Repair the source tree before the version upgrade changes how it reads.

    See: docs/commentary/asset_convert_nif.md#pre-upgrade-source-fixups
    """
    _prune_orphan_roots(data)
    resolve_palette_strings(data)
    fix_controller_flags(data)
    sanitize_geometry_data(data)
    if stats is not None:
        stats['arrow_fit'] = fit_arrow_to_draw(data)
    if is_morrowind(data):
        run_morrowind_fixups(data, stats)
    elif is_fallout_source():
        blended = blend_faded_shapes(data)
        if stats is not None:
            stats['faded_shapes_blended'] = blended
            stats['_sections'] = authored_sections(data)


def _classify_wearable(src_path, nif_basename, worn, biped_flags):
    """What the plugin says this mesh IS: armor, shield, and which slots.

    The wearing record's biped flags are AUTHORED data and always beat the
    filename or the folder (Nehrim files 88 worn meshes under its own
    folders); bit 13 is Shield, which catches the misspelled
    'towersheild.nif'. A one-sided Morrowind piece's own slot beats the flags.
    See: docs/commentary/asset_convert_armor.md#armor-offset-slot
    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """
    lowered = src_path.lower().replace('\\', '/')
    in_armor_dir = worn or 'armor' in lowered or 'clothes' in lowered
    is_shield = (shield_flags(biped_flags) if biped_flags
                 else 'shield' in nif_basename)
    authored_bp = body_part_for_flags(biped_flags) if biped_flags else None
    allowed = body_parts_for_flags(biped_flags) if biped_flags else None
    sided = wp.mesh_sided_slot()
    if sided:
        authored_bp, allowed = sided, [sided]
    single_slot = allowed is not None and len(allowed) == 1
    return {
        'in_armor_dir': in_armor_dir,
        'is_shield': is_shield,
        'authored_bp': authored_bp,
        'authored_allowed': allowed,
        'single_slot': single_slot,
        'slot_for_offset': authored_bp if single_slot else None,
    }


def _capture_bow_masks(data, nif_basename, is_gnd, in_armor_dir):
    """(is a bow, string vertex masks) read before the morpher is stripped.

    Detection mirrors equipment_rig: Prn='BackWeapon' plus 'bow' in the filename.
    """
    if 'bow' not in nif_basename or is_gnd or in_armor_dir:
        return False, {}
    for root in data.roots:
        if root is not None and (get_prn_bone(root)
                                 or wp.mesh_weapon_prn()) == 'BackWeapon':
            from asset_convert.character.bow_rig import capture_string_masks
            return True, capture_string_masks(data)
    return False, {}


def _copy_root_frame(fade, root):
    """Copy the root's transform, children, controller and collision across.

    The Morrowind havok material rides along: it is sampled pre-upgrade onto
    the OLD root, so without this collision falls back to stone.
    See: docs/commentary/asset_convert_nif.md#morrowind-surface-materials
    """
    fade.name = root.name
    fade.flags = NIF_FLAGS
    fade.translation = root.translation
    fade.rotation = root.rotation
    fade.scale = root.scale
    carry_havok_material(root, fade)
    if hasattr(root, 'collision_object'):
        fade.collision_object = root.collision_object
        if fade.collision_object is not None:
            fade.collision_object.target = fade
    fade.num_children = root.num_children
    fade.children.update_size()
    for j, child in enumerate(root.children):
        fade.children[j] = child
    if root.controller is not None:
        fade.controller = root.controller


def _append_extra(node, block):
    """Append one extra-data block to `node`."""
    node.num_extra_data_list += 1
    node.extra_data_list.update_size()
    node.extra_data_list[node.num_extra_data_list - 1] = block


def _carry_bsbound(fade, root, stats):
    """Carry the actor bounding box across, if the source has one.

    The engine uses BSBound as the actor's physical bounds, so a creature
    skeleton without one has nothing for the ragdoll handoff to land on.  Its
    values are NIF object space, not Havok space, so they copy verbatim.
    A Morrowind creature has the same box on a `Bounding Box` node.
    See: docs/commentary/asset_convert_nif.md#dangling-root-back-references
    """
    for ed in root.extra_data_list:
        if isinstance(ed, NifFormat.BSBound):
            _append_extra(fade, ed)
            stats['bsbound_kept'] = stats.get('bsbound_kept', 0) + 1
            return
    box = next((block.bounding_box for block in (root.tree() if stats.get(CREATURE_MESH) else ())
                if getattr(block, 'has_bounding_box', 0) and block.bounding_box.radius.z > 0), None)
    if box is not None:
        bound = NifFormat.BSBound()
        bound.name = b'BBX'
        bound.center, bound.dimensions = box.translation, box.radius
        _append_extra(fade, bound)
        stats['bsbound_kept'] = stats.get('bsbound_kept', 0) + 1


def _carry_furniture_markers(fade, root, stats):
    """Convert Oblivion floor entry points into Skyrim seat positions."""
    markers = source_markers(root)
    if not markers:
        return
    frn, furn_shift = _convert_furniture_markers(markers, root)
    if frn is None:
        return
    _append_extra(fade, frn)
    stats['furniture_markers'] = stats.get('furniture_markers', 0) + 1
    stats['_furn_origin_shift'] = furn_shift


def _to_fade_node(data, i, root, stats, src_path, wants_gnd_marker):
    """Replace a NiNode root with a BSFadeNode; the new root.

    Extra data is carried SELECTIVELY -- a bulk copy breaks animated objects.
    See: docs/commentary/asset_convert_nif.md#dangling-root-back-references
    """
    old_root = root
    if bytes(root.name).rstrip(b'\x00') == b'NPC Root [Root]':
        return fade_above_rig_root(data, i, root, stats)
    fade = NifFormat.BSFadeNode()
    _copy_root_frame(fade, root)
    if hasattr(root, 'extra_data_list'):
        _carry_bsbound(fade, root, stats)
        _carry_furniture_markers(fade, root, stats)
        convert_prn(root, fade, src_path)

    data.roots[i] = fade
    stats['root_converted'] += 1
    if wants_gnd_marker:
        add_inv_marker(fade, ARMOR_GND_INV_MARKER_ROT_X,
                        ARMOR_GND_INV_MARKER_ROT_Y,
                        ARMOR_GND_INV_MARKER_ROT_Z,
                        ARMOR_GND_INV_MARKER_ZOOM)
    _repoint_root_refs(fade, old_root)
    return fade


def _normalize_fade_root(root, stats, src_path):
    """Apply the root-normalization passes to an already-BSFadeNode root.

    The NiNode->BSFadeNode swap carries these across; a root that is already
    a BSFadeNode never reaches it.
    See: docs/commentary/asset_convert_nif.md#already-a-bsfadenode
    """
    if not hasattr(root, 'extra_data_list'):
        return
    _carry_furniture_markers(root, root, stats)
    drop_superseded_markers(root)
    convert_prn(root, root, src_path)


def _convert_one_root(data, i, root, stats, fix_textures, src_path, creature,
                      nif_basename, has_skin, is_worn_armor, wants_gnd_marker):
    """Convert one root in place.

    Root normalization, the NiNode->BSFadeNode swap (or the worn-armor
    equivalent), the tree walk, the animation passes and the collision work,
    in the order each depends on the last.
    """
    root = wrap_geometry_root(data, i, root, stats)
    root = _normalize_billboard_root(data, i, root)
    zero_fallout_root_rotation(root)

    latch_root_flags(root)
    is_sky = stats.get('_sky_type') is not None
    if type(root).__name__ == 'NiNode' and not is_worn_armor and not is_sky:
        root = _to_fade_node(data, i, root, stats, src_path, wants_gnd_marker)
    elif type(root).__name__ == 'NiNode' and is_worn_armor:
        prepare_armor_root(root)
    elif not is_worn_armor and not is_sky:
        _normalize_fade_root(root, stats, src_path)

    if isinstance(getattr(root, 'controller', None),
                  NifFormat.NiControllerManager):
        process_controller_manager(root, None)

    furn_shift = stats.pop('_furn_origin_shift', 0.0)
    wrapped = wrap_root_transform(root, has_skin, furn_shift)
    if wrapped:
        stats['root_rotation_baked'] += 1

    _walk_root_children(root, fix_textures, stats)
    _remap_replaced_blocks(root, stats.get('_block_map', {}))
    _run_animation_passes(root, stats)
    _hide_helper_geometry(root, stats)

    has_constraints = any(isinstance(b, NifFormat.bhkConstraint)
                          for b in data.blocks)
    _hoist_root_collision(data, root, wrapped, has_constraints, creature)
    if not is_sky:
        move_root_controller(root, has_skin, wrapped, stats)
    convert_root_collision(data, root, creature, nif_basename,
                            has_constraints)


def _upgrade_version(data, stats=None) -> bool:
    """Stamp the Skyrim version, then run the fixups that need it.

    Returns whether the source was a Morrowind mesh. A Morrowind skin
    partition is built HERE, not with the other source fixups: the 4.0.0.2
    schema has no `skin_partition` ref, so one built earlier is unreachable
    and the writer drops it.
    See: docs/commentary/asset_convert_nif.md#morrowind-skin-partitions
    """
    was_morrowind = is_morrowind(data)
    data.version = OUTPUT_VERSION
    data.user_version = OUTPUT_USER_VERSION
    data.user_version_2 = OUTPUT_USER_VERSION_2
    data.header.endian_type = ENDIAN_LITTLE
    if was_morrowind:
        build_skin_partitions(data, stats)
    return was_morrowind


def _finish_creature(data, has_skin, authored_bp, authored_allowed) -> None:
    """After the walk (it resets node flags): sheath and magic nodes, then skins.

    See: docs/commentary/asset_convert_creature.md#equip-node-synthesis
    """
    add_creature_equip_nodes(data)
    if has_skin:
        regen_creature_skins(data, authored_bp, authored_allowed)


def _prepare_rig(data, creature, is_gnd, in_armor_dir, is_shield,
                 authored_bp) -> bool:
    """Ready the skin and rig before the version upgrade; is the mesh skinned?

    A _gnd model's cloth-physics bones are stripped first.
    See: docs/commentary/asset_convert_armor.md#nif-worn-armor-conversion
    """
    has_skin = _has_skin(data)
    if is_gnd and has_skin:
        strip_gnd_skin(data)
        has_skin = False
    if creature:
        prepare_creature_rig(data)
    if creature and not has_skin:
        rigid_skin_creature_parts(data)
        has_skin = _has_skin(data)
    if not creature and not is_gnd and in_armor_dir:
        has_skin = prepare_worn_armor(data, has_skin, is_shield,
                                      authored_bp, _has_skin)
    return has_skin


def _convert_roots(data, stats, fix_textures, src_path, creature,
                   nif_basename, has_skin, is_worn_armor, is_gnd_armor,
                   was_morrowind) -> None:
    """Convert every root, then apply the Morrowind collision and shader rules.

    See: docs/commentary/asset_convert_nif.md#morrowind-collision
    """
    for i, root in enumerate(data.roots):
        if root is None:
            continue
        _convert_one_root(data, i, root, stats, fix_textures, src_path,
                          creature, nif_basename, has_skin, is_worn_armor,
                          is_gnd_armor)
        if was_morrowind:
            attach_morrowind_collision(data.roots[i], stats)
    if was_morrowind:
        strip_collision_nodes(data, stats)
        disable_specular(data, stats)
        opaque_unblended_shapes(data, stats)
        animate_doors(data, stats)
    else:
        strip_spinning_doors(data, stats)
    keyframe_moved(data, stats)


def _splice_worn_body(data, src_path, body_nibs, cls, slot_for_offset, race=None) -> None:
    """Splice Skyrim body skin into a retargeted worn piece.

    `body_nibs` is None when the piece was not retargeted. The embedded skin it
    names wins; otherwise the plan's skin fill, of `race`, fills whole partitions.
    See: docs/commentary/asset_convert_armor.md#body-splice-fill-partition
    See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
    """
    if body_nibs is None:
        return
    if wp.mesh_is_childs():
        wear_child_skin(data)
        return
    fill = wp.mesh_skin_fill()
    if not body_nibs:
        seat_over_body(data, fill, mesh_is_female(src_path))
    if not fill and SBP_32_BODY in {cls['authored_bp'], *(cls['authored_allowed'] or ())}:
        body_nibs = with_neck(body_nibs, 'femalebody_0.nif' if mesh_is_female(src_path) else 'malebody_0.nif')
    if body_nibs or fill:
        fill_bp = (cls['authored_bp'] if cls['single_slot'] else slot_for_offset) or 32
        splice_body_geometry(data, body_nibs, fill_body_part=fill_bp, fill=fill,
                             female=mesh_is_female(src_path), race=race,
                             claimed=None if is_fallout_source() else cls['authored_allowed'])


def _convert_nif(data, fix_textures=True, src_path='', weight=0,
                 creature=False, worn=False, parallax=False, biped_flags=0,
                 tex_fallback=(), hair=False, race=None):
    """Convert a PyFFI NifFormat.Data in-place to Skyrim format; stats dict.

    worn, parallax and creature each select a different path.
    See: docs/commentary/asset_convert_nif.md#convert-nif-path-flags
    Worn gear keeps a NiNode root; shields and _gnd take BSFadeNode.
    See: docs/commentary/asset_convert_armor.md#nif-worn-armor-conversion
    Body geometry is spliced after the retarget.
    See: docs/commentary/asset_convert_armor.md#body-splice-fill-partition
    """
    stats = {
        'strips_fixed': 0,
        'properties_converted': 0,
        'root_converted': 0,
        'root_rotation_baked': 0,
        'tangents_injected': 0,
        'bones_remapped': 0,
        'textures_fixed': 0,
        '_src_path': str(src_path),
        '_tex_fallback': tex_fallback or (),
        '_parallax': bool(parallax),
        CREATURE_MESH: bool(creature),
        '_sky_type': sky_object_type_for(src_path),
    }

    latch_source(data)
    _run_source_fixups(data, stats)
    stats['gore_caps_hidden'] = hide_dismember_caps(data) + hide_pipboy_sleeves(data)

    nif_basename = os.path.basename(src_path).lower()
    _is_gnd = is_ground_model(nif_basename)
    _cls = _classify_wearable(src_path, nif_basename, worn, biped_flags)
    _in_armor_dir = _cls['in_armor_dir']
    _is_shield = _cls['is_shield']
    _authored_bp = _cls['authored_bp']
    _authored_allowed = _cls['authored_allowed']
    _single_slot = _cls['single_slot']
    _slot_for_offset = _cls['slot_for_offset']

    _is_bow_weapon, _bow_string_masks = _capture_bow_masks(
        data, nif_basename, _is_gnd, _in_armor_dir)
    has_skin = _prepare_rig(data, creature, _is_gnd, _in_armor_dir,
                            _is_shield, _authored_bp)
    _body_nibs_to_splice = None

    was_morrowind = _upgrade_version(data, stats)

    _is_creature_body = creature and has_skin
    _is_worn_armor = (not _is_gnd and _in_armor_dir and not _is_shield) \
        or _is_creature_body
    _convert_roots(data, stats, fix_textures, src_path, creature,
                   nif_basename, has_skin, _is_worn_armor,
                   _is_gnd and _in_armor_dir, was_morrowind)

    if creature:
        _finish_creature(data, has_skin, _authored_bp, _authored_allowed)

    if not creature and not _is_gnd and _in_armor_dir and has_skin:
        _slot_for_offset, _body_nibs_to_splice = retarget_worn_armor(
            data, stats, src_path, weight, race, hair, has_skin,
            _authored_bp, _authored_allowed, _single_slot, _slot_for_offset,
            morrowind=was_morrowind)

    _splice_worn_body(data, src_path, _body_nibs_to_splice, _cls, _slot_for_offset, race)

    if _is_bow_weapon:
        add_bow_bend_rig(data, stats, _bow_string_masks)
    if has_skin and not creature:
        stats['skin_bones_capped'] = cap_skin_bones(
            data.roots, os.path.join(os.path.dirname(src_path), 'skeleton.nif'))
    _finish_partitions(data, stats)
    _finish_item(data, stats, creature)

    stats['tangents_injected'] = stats['properties_converted']

    return stats


def _finish_partitions(data, stats) -> None:
    """Last partition pass: strip partitions become triangles, FO3/FNV shapes get their authored sections
    back as extra data, then full sleeves take the forearm slot.
    """
    destripify_skin_partitions(data, stats)
    stats['section_shapes'] = write_sections(data, stats.pop('_sections', {}))
    stats['pipboy_sleeves_on_forearm'] = forearm_pipboy_sleeves(data)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _read_source(src_path, dst_path, result):
    """Read a source NIF, or None with result['error'] / ['copied'] set.

    Already-Skyrim versions are copied to dst_path unchanged with their texture
    bytes harvested. An empty file, a version no supported game writes
    (`skip_reason`) and a scene-less animation file (creatures/*/idleanims/*.nif
    hold only a NiControllerSequence) are skipped.
    """
    try:
        raw = source_files.read_bytes(src_path)
        if not raw:
            result['skip_reason'] = 'EMPTY'
            return None
        data = NifFormat.Data()
        data.inspect(_io.BytesIO(raw))
    except Exception:
        result['error'] = 'RD'
        return None
    if (data.version, data.user_version_2) in _SKYRIM_VERSIONS:
        try:
            _copy_skyrim_nif(src_path, dst_path, result['textures'])
            result['copied'] = True
        except Exception:
            result['error'] = 'RD'
        return None
    if data.version not in _SUPPORTED_VERSIONS:
        result['skip_reason'] = 'VER ' + '.'.join(str(b) for b in data.version.to_bytes(4, 'big'))
        return None
    data = NifFormat.Data()
    try:
        f = _io.BytesIO(raw)
        data.inspect(f)
        data.read(f)
    except Exception:
        result['error'] = 'RD'
        return None
    if not any(isinstance(r, NifFormat.NiAVObject) for r in data.roots):
        result['error'] = 'NOGEO'
        return None
    return data


def _authored_wear(src_path, src_meshes_dir, wearable_plan, creature, hair):
    """(worn, biped flags) the plugin states for this mesh; latches its gender.

    Hair carries biped bit 1, the slot a helmet-bearing record would, so it
    resolves body part 131 without guessing.  Asked before the conversion so
    the armor rules apply to gear filed outside meshes\armor and clothes.

    The clutter mass latches off the UNGATED plan: an item model is simulated
    whatever folder it sits in, and only a creature is never loose.
    """
    plan = (wearable_plan if src_meshes_dir is not None and not creature
            and not hair else None)
    wp.latch_variants(plan, src_path, src_meshes_dir)
    latch_clutter_mass(wearable_plan if not creature else None,
                       src_path, src_meshes_dir)
    latch_door_model(wearable_plan, src_path, src_meshes_dir)
    latch_fixture_model(wearable_plan, src_path, src_meshes_dir)
    latch_sit_travels(wearable_plan)
    if plan is None:
        return bool(hair), 0x02 if hair else 0
    return (wp.is_worn(plan, src_path, src_meshes_dir),
            wp.biped_flags_for(plan, src_path, src_meshes_dir))


def _finish_item(data, stats, creature: bool) -> None:
    """What the mesh is shown by when nobody wears it: its bone in animations, else its turn in the inventory."""
    if animation_bone():
        hang_in_animations(data, animation_bone())
    elif not creature:
        finalise_inv_markers(data, stats, _has_skin)


def _write_twins(data, blob: bytes, dst_path, is_arrow: bool) -> None:
    """Write every twin the converted mesh calls for beside `dst_path`."""
    write_actor_twin(data, dst_path)
    write_idle_trap_twin(data, dst_path)
    write_moved_twin(blob, dst_path)
    if is_arrow:
        write_flight_mesh(blob, dst_path)
    if LIVING_ONLY_EXTRA in source_root_flags():
        write_living_only_twin(data, dst_path)


def convert_nif(src_path, dst_path, *, fix_textures=True, remap_skeleton=None,
                src_meshes_dir=None, creature=False, wearable_plan=None,
                parallax=False, textures_only=False, tex_fallback=(),
                hair=False, race=None):
    """Convert a single Oblivion NIF to Skyrim format.

    Already-Skyrim versions are copied to dst_path unchanged.
    Unsupported/incompatible versions are skipped (not written to dst_path).
    Returns a result dict compatible with batch_convert's _update() expectations.

    src_meshes_dir: root of the source mesh tree (passed through by
    batch_convert), used to key a NIF against the wearable plan.

    wearable_plan: mapping from asset_convert.character.wearable_plan.build_plan, naming
    the _0/_1/plain variants each armor/clothing mesh is referenced as.  None
    disables weight-variant output entirely.

    parallax: carry Oblivion's parallax across (opt-in — see apply_parallax).

    textures_only: read and analyse every mesh, write NONE of them.  The
    height maps still get built, because the decision to build one needs the
    mesh's own APPLY_HILIGHT2 flag — see the mode's rationale in batch_convert.

    hair: this NIF is an Oblivion hair head part (asset_convert.character.hair_pipeline).
    Hair lives outside meshes\armor and no ARMO/CLOT record names it, so the
    wearable plan cannot mark it worn — but it is rigid Prn-attached geometry
    that needs exactly the same treatment as a helmet: a dismember skin bound
    to the head bone in slot 131.  Without this the mesh ships unskinned and
    also picks up a meaningless BSInvMarker (hair is never an inventory item).

    race: fit head gear to a BEAST race's skull instead of the shared human
    one (head_fit.BEAST_RACES).  Set only by the beast-variant pass below,
    which re-runs this conversion once per race; None is the normal path.
    """
    result = {
        'converted': False,
        'skipped': False,
        'copied': False,           # already-Skyrim, copied as-is
        'skip_reason': None,
        'error': None,
        'strips_fixed': False,
        'properties_converted': False,
        'root_converted': False,
        'root_rotation_baked': False,
        'version_upgraded': False,
        'textures': set(),         # texture paths this mesh references
        'overlay_diffuses': set(), # of those, the APPLY_HILIGHT2 overlays
    }

    data = _read_source(src_path, dst_path, result)
    if data is None:
        return result
    _worn, _biped_flags = _authored_wear(src_path, src_meshes_dir, wearable_plan,
                                         creature, hair)
    latch_source_hinge(data)
    latch_original(src_path, src_meshes_dir)

    stats = _convert_nif(data, fix_textures=fix_textures,
                         src_path=str(src_path), creature=creature,
                         worn=_worn, parallax=parallax,
                         biped_flags=_biped_flags,
                         tex_fallback=tex_fallback, hair=hair, race=race)

    _run_post_passes(data, stats, result, src_path, dst_path, textures_only)

    _harvest_textures(data, result['textures'])
    result['overlay_diffuses'] = stats.get('overlay_diffuses', set())
    if textures_only:
        return _finish_result(result, stats)

    buf = _io.BytesIO()
    try:
        data.write(buf)
    except Exception:
        result['error'] = 'WR'
        return result

    dst_dir = os.path.dirname(dst_path)
    if dst_dir:
        os.makedirs(dst_dir, exist_ok=True)
    with open(dst_path, 'wb') as f:
        f.write(buf.getvalue())
    record_scan_entry(data, output_root(dst_path)[2])
    _write_twins(data, buf.getvalue(), dst_path, bool(stats['arrow_fit']))

    write_weight_variants(data, buf, src_path, dst_path, src_meshes_dir,
                          wearable_plan, creature, race)
    if stats.get('_head_gear') and not creature and not hair and race is None:
        _write_beast_head_variants(
            src_path, dst_path,
            fix_textures=fix_textures, src_meshes_dir=src_meshes_dir,
            wearable_plan=wearable_plan, parallax=parallax)
    return _finish_result(result, stats)


def _texture_out_path(out_root, rel):
    """Where a texture pass writes `rel` (a `Textures\\...` path) under out_root.

    The texture copy writes the lowercase `textures` folder and the packer reads
    only that, so a shader path's `Textures` root must not open a second
    folder on a case-sensitive filesystem.
    """
    parts = rel.replace('\\', os.sep).replace('/', os.sep).split(os.sep)
    if parts and parts[0].lower() == 'textures':
        parts[0] = 'textures'
    return out_root + os.sep.join(parts)


def _build_flip_atlases(stats, dst_path):
    """Compose the frame-strip atlases process_geometry planned."""
    jobs = stats.pop('_flipbook_atlases', {})
    if not jobs:
        return
    out_root = output_root(dst_path)[0]
    if out_root is None:
        return
    from asset_convert.nif import flipbook
    for job in jobs.values():
        out = _texture_out_path(out_root, job['atlas_rel'])
        if output_files.exists(out):
            continue
        try:
            flipbook.build_flip_atlas(job['files'], out)
        except Exception:
            pass


def _build_height_maps(stats, dst_path):
    """Write the BC4 height maps apply_parallax planned.

    Each map is written once: the file test skips the other meshes sharing
    that diffuse, and 2359 flagged shapes share just 163 textures.
    """
    jobs = stats.pop('_parallax_maps', {})
    if not jobs:
        return
    out_root = output_root(dst_path)[0]
    if out_root is None:
        return
    from asset_convert.texture import parallax
    for job in jobs.values():
        out = _texture_out_path(out_root, job['height_rel'])
        if not output_files.exists(out):
            parallax.build_height_map(job['src'], out)


def _build_animobject_graph(data, stats, result, dst_path):
    """Give an animated object the behaviour graph PlayAnimation needs.

    Runs AFTER the conversion so stripped sequences cannot become dead states,
    and before the write so the BGED ships in the file. A gun's part
    sequences never earn one: FalloutRuntime starts them itself.
    See: docs/commentary/asset_convert_nif.md#animated-object-graphs
    """
    seq_names = collect_sequence_names(data)
    if not seq_names:
        return
    stripped = strip_empty_text_keys(data)
    if stripped:
        stats['empty_text_keys_stripped'] = stripped

    _, meshes_root, model_rel = output_root(dst_path)
    if meshes_root is None:
        return
    if add_end_poses(data):
        seq_names = collect_sequence_names(data)
    try:
        bged = generate_animobject_project(meshes_root, model_rel, seq_names,
                                           clamped_sequence_names(data))
        if bged and add_animobject_bged(data, bged):
            result['animobject_graph'] = bged
            stats['animobject_sequences'] = len(seq_names)
            if bged != VANILLA_AUTOPLAY_BGED:
                stats['graph_sound_keys'] = graph_sound_text_keys(data)
    except Exception as e:
        result['animobject_error'] = str(e)


def _tangent_branch(branch):
    """PyFFI's fix_addtangentspace on one branch: NiAVObjects only, shapes stop the descent."""
    if not isinstance(branch, NifFormat.NiAVObject):
        return
    if not isinstance(branch, NifFormat.NiTriBasedGeom):
        for child in branch.get_global_child_nodes():
            _tangent_branch(child)
        return
    if not any(isinstance(e, NifFormat.NiBinaryExtraData) and e.name == TANGENT_EXTRA_NAME
               for e in branch.get_extra_datas()):
        branch.update_tangent_space()


def _add_tangent_space(data):
    """Generate tangent space where a shape lacks it, as PyFFI's spell did (it stopped at the first error).

    Missing tangents light normal maps wrongly in Skyrim -- the "rainbow
    shaders" on architecture.
    """
    try:
        for root in data.get_global_child_nodes():
            _tangent_branch(root)
    except Exception:
        pass


def _run_post_passes(data, stats, result, src_path, dst_path, textures_only):
    """Everything that runs on the converted tree before it is written."""
    for root in data.roots:
        if root is not None:
            convert_flame_nodes(root, src_path, _convert_nif, stats)
    _build_flip_atlases(stats, dst_path)
    _build_height_maps(stats, dst_path)
    if is_fallout_source():
        stats['addon_nodes'] = remap_addon_nodes(data)
        stats['addon_root'] = wrap_addon_root(data, src_path)
    if not textures_only:
        parts = add_gun_part_sequences(data, src_path) if is_fallout_source() else []
        if parts:
            stats['gun_part_sequences'] = len(parts)
        _build_animobject_graph(data, stats, result, dst_path)
    _add_tangent_space(data)


def _write_beast_head_variants(src_path, dst_path, *, fix_textures,
                               src_meshes_dir, wearable_plan, parallax):
    """Write the per-beast-race copies of a head-gear NIF.

    The whole conversion is RE-RUN per race from the source file rather than
    the finished mesh being re-fitted.  A hood is multi-bone SKINNED geometry
    (Bip01 Head + Neck + Clavicles), so its head fit happens inside the
    retarget wrap -- there is no later point at which the head verts can be
    displaced again without redoing the skin solve.  Re-reading also keeps
    each variant a FIRST fit through its race's field, never a second
    displacement stacked on the human result.

    A variant that fails for any reason is simply not written: the ARMA for it
    then points at a missing mesh, which the engine falls back from to the
    default armature -- the pre-existing behaviour, never worse than it.
    """
    from asset_convert.character import head_fit
    races = head_fit.beast_races_available(mesh_is_female(src_path))
    if not races:
        return

    root, ext = os.path.splitext(str(dst_path))
    for race in races:
        out = root + head_fit.beast_variant_suffix(race) + ext
        try:
            convert_nif(src_path, out, fix_textures=fix_textures,
                        src_meshes_dir=src_meshes_dir,
                        wearable_plan=wearable_plan, parallax=parallax,
                        race=race)
        except Exception:
            try:
                if os.path.isfile(out):
                    os.remove(out)
            except OSError:
                pass


def _finish_result(result, stats):
    """Roll `stats` up into the worker's result dict.

    Its own function because --textures-only returns before the mesh is ever
    written, and both exits owe batch_convert the same accounting.
    """
    result['converted'] = True
    result['strips_fixed'] = stats['strips_fixed'] > 0
    result['properties_converted'] = stats['properties_converted'] > 0
    result['root_converted'] = stats['root_converted'] > 0
    result['root_rotation_baked'] = stats['root_rotation_baked'] > 0
    result['version_upgraded'] = True
    result['bones_remapped'] = stats['bones_remapped'] > 0
    result['textures_fixed'] = stats['properties_converted'] > 0  # proxy: every property conversion rewrites textures
    # Parallax accounting.  Carried up per CATEGORY, because "skipped" on its
    # own sends the next person back to all 163 flagged textures with no lead —
    # over half of them legitimately have no height data to carry.
    # `spec_` rides in the same bucket: both are per-category counters merged
    # with Counter.update(), and both answer "why was this shape left alone".
    _px = {k: v for k, v in stats.items()
           if k.startswith('parallax_') or k.startswith('spec_')
           or k.startswith('glow_')}
    if _px:
        result['parallax'] = _px
    # Carried separately from the counters above: this one is a SET of texture
    # paths, and `parallax` is merged with Counter.update().
    _au = stats.get('_alpha_opacity_diffuse')
    if _au:
        result['alpha_opacity_diffuse'] = _au
    return result
