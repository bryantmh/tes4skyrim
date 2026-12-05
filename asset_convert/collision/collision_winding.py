"""The authored facing of collision triangles.

A one-sided mesh collides on the side this facing names. A two-sided one
(FO3/FNV, Morroblivion, or the toggle) collides both ways and keeps it only
for the navmesh's inside-an-object test, which reads the first (authored)
half. A triangle faces the side its own stored normal names -- the same
normal Oblivion's ray casts honor -- and keeps its winding when it stores
none.

See: docs/commentary/asset_convert_collision.md#two-sided-collision
"""

import math

#: An authored normal must oppose the face normal by this much to count.
AUTHORED_NORMAL_DOT = -0.3


def face_normal(tri):
    """Normalized face normal for a triangle given as three xyz tuples."""
    (v0, v1, v2) = tri
    ux, uy, uz = v1[0]-v0[0], v1[1]-v0[1], v1[2]-v0[2]
    vx, vy, vz = v2[0]-v0[0], v2[1]-v0[1], v2[2]-v0[2]
    nx = uy*vz - uz*vy
    ny = uz*vx - ux*vz
    nz = ux*vy - uy*vx
    mag = math.sqrt(nx*nx + ny*ny + nz*nz)
    if mag > 0:
        nx /= mag; ny /= mag; nz /= mag
    return nx, ny, nz


def wound_to(tri, normal):
    """`tri`, rewound when its winding faces against its stored `normal` (None: as it is)."""
    if normal is None:
        return tri
    length = math.sqrt(normal[0]**2 + normal[1]**2 + normal[2]**2)
    if length < 1e-6:
        return tri
    n = face_normal(tri)
    dot = (n[0]*normal[0] + n[1]*normal[1] + n[2]*normal[2]) / length
    return (tri[0], tri[2], tri[1]) if dot < AUTHORED_NORMAL_DOT else tri


def authored_facing(tris, authored_normals):
    """`tris` wound as their parallel stored normals say; None keeps the winding.

    See: docs/commentary/asset_convert_collision.md#two-sided-collision
    """
    if not authored_normals or len(authored_normals) != len(tris):
        return tris
    return [wound_to(t, n) for t, n in zip(tris, authored_normals)]
