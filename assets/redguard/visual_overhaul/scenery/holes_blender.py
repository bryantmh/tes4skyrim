"""Cast the rays of `holes.py` inside Blender: `blender -b -P holes_blender.py -- <job.npz> <result.npz>`."""
import sys

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

#: The share of its picture a camera inside something sees as holes.
INSIDE = .9
#: Farthest a ray goes, the light's way, and the colors of the sky, the land, what stands on it and a hole.
FAR, LIGHT = 40000.0, np.array([-.5, -.35, .79])
SKY, LAND, STONE, HOLE = (.45, .65, .9), (.78, .66, .45), (.66, .44, .28), (1, 0, 1)


def rays(eye, target, width, height, spread):
    """The unit ways (height, width, 3) of a camera's pixels."""
    ahead = (target - eye) / np.linalg.norm(target - eye)
    right = np.cross(ahead, (0, 0, 1))
    right /= np.linalg.norm(right)
    across = ((np.arange(width) + .5) / width * 2 - 1) * spread
    down = (1 - (np.arange(height) + .5) / height * 2) * spread * height / width
    ways = ahead + across[None, :, None] * right + down[:, None, None] * np.cross(right, ahead)
    return ways / np.linalg.norm(ways, axis=2, keepdims=True)


def main():
    """One picture and the holes in it for every camera of the job; a camera inside something sees nothing."""
    job, out = np.load(sys.argv[-2]), sys.argv[-1]
    land, height, width, spread = len(job["land"]), int(job["height"]), int(job["width"]), float(job["spread"])
    tris = np.concatenate([job["land"], job["stands"]])
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    tree = BVHTree.FromPolygons(tris.reshape(-1, 3).tolist(), np.arange(len(tris) * 3).reshape(-1, 3).tolist(), all_triangles=True)
    pictures, holes = [], []
    for view in job["views"]:
        eye = Vector(view[:3])
        picture = np.full((height, width, 3), SKY)
        pictures.append(picture)
        above = tree.ray_cast(eye, Vector((.01, .02, 1)), FAR)[2]
        if above is not None and normals[above][2] > 0:
            picture[:] = 0
            continue
        ways, own = rays(view[:3], view[3:], width, height, spread), []
        for at in np.ndindex(height, width):
            way = ways[at]
            spot, _, hit, _ = tree.ray_cast(eye, Vector(way), FAR)
            if hit is None:
                continue
            if normals[hit] @ way > 0:
                picture[at] = HOLE
                own.append((*spot, hit - land))
            else:
                picture[at] = np.array(LAND if hit < land else STONE) * (.35 + .65 * max(0, normals[hit] @ LIGHT))
        if len(own) > INSIDE * width * height:
            picture[:] = 0
        else:
            holes += own
    np.savez_compressed(out, pictures=np.array(pictures), holes=np.array(holes).reshape(-1, 4))


main()
