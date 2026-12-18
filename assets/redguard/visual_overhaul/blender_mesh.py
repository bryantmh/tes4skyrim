"""Export Blender positions and indexed face-corner data for the NIF writer."""

UNIT = 70.0


def game_geometry(ob, transform=None):
    """Read triangulated positions, split normals and texture UVs from Blender."""
    mesh = ob.data
    mesh.calc_loop_triangles()
    normals = mesh.corner_normals
    uv = mesh.uv_layers.active.data
    points, vertex_ids, tris = [], {}, []
    normal_transform = transform.to_3x3().inverted().transposed() if transform is not None else None
    for triangle in mesh.loop_triangles:
        corners = []
        for index in triangle.loops:
            local = mesh.vertices[mesh.loops[index].vertex_index].co
            normal = normals[index].vector
            if transform is not None:
                local = transform @ local
                normal = (normal_transform @ normal).normalized()
            corner = tuple(round(value, 6) for value in (
                *(local * UNIT), *normal, uv[index].uv.x, 1 - uv[index].uv.y
            ))
            if corner not in vertex_ids:
                vertex_ids[corner] = len(points)
                points.append(corner)
            corners.append(vertex_ids[corner])
        tris.append(corners)
    return {"verts": points, "tris": tris}


MAX_SHAPE = 60000


def append_object(groups, obj, depsgraph):
    """Group adjusted object data into material shapes within NIF array limits."""
    evaluated = obj.evaluated_get(depsgraph)
    if len(evaluated.data.materials) != 1:
        raise ValueError(f"{obj.name} must use one assigned material")
    material = evaluated.data.materials[0].name
    parts = groups.setdefault(material, [{"verts": [], "tris": []}])
    matrix = evaluated.matrix_world
    data = game_geometry(evaluated, None if matrix.is_identity else matrix)
    if any(len(part) > MAX_SHAPE for part in data.values()):
        raise ValueError(f"Split {obj.name} into smaller mesh objects before export")
    last = parts[-1]
    if any(len(last[key]) + len(data[key]) > MAX_SHAPE for key in data):
        last = {"verts": [], "tris": []}
        parts.append(last)
    offset = len(last["verts"])
    last["tris"].extend(tuple(v + offset for v in tri) for tri in data["tris"])
    last["verts"].extend(data["verts"])


def mesh_groups(coll, depsgraph):
    """Read all editable components below one game model collection."""
    groups = {}
    for obj in sorted(coll.all_objects, key=lambda item: item.name):
        if obj.type == "MESH":
            append_object(groups, obj, depsgraph)
    return groups
