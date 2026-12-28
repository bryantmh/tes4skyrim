"""Hunding's masked face and swept helmet, and the goblin head under his foot.

Both are worked in half space (x is the distance from the head's middle), placed by the source texture's projection:
face u=.5 v=.43 are the eyes, and so on. See: relief.py for the projections.
"""
import numpy as np

from cage_sculpt import polyline_distance, smoothstep, spline

GILT = 1.0
FACE_MIDDLE, GOBLIN_MIDDLE = -80.0, -197.0


def carve_face(clay):
    """The stern mask: high arched brows, lidded eyes, long nose, set mouth."""
    c = clay.fold(FACE_MIDDLE)
    c.ball((0, -58, 252), (47, 55, 72), k=8)
    c.ball((0, -60, 310), (48, 49, 40), k=10)
    c.ball((0, -92, 214), (25, 24, 20), k=12)
    c.ball((0, -98, 193), (17, 21, 12), k=9)
    c.tube([(46, -56, 238), (40, -78, 206), (18, -104, 188)], (9, 9, 8), k=14)
    c.ball((29, -92, 256), (14, 15, 11), k=12)
    c.ball((21, -112, 283), (15, 13, 10.5), k=8, carve=True)
    c.ball((21, -93.5, 281), (10.5, 10.5, 9.5), k=1.5)
    c.tube([(9, -101, 279), (15, -105.5, 284), (24, -106, 285), (33, -98, 279.5)], (1.6, 2.4, 2.4, 1.6), k=2)
    c.tube([(9, -101, 279), (18, -105, 276), (26, -104, 275.5), (33, -98, 279.5)], (1.2, 1.7, 1.7, 1.2), k=2)
    c.tube([(3, -112, 284), (10, -112, 292), (22, -107, 298), (35, -97, 298), (45, -84, 290)],
           (4, 4.6, 4.6, 4, 2.5), k=5)
    c.tube([(0, -107, 292), (0, -117, 272), (0, -128, 251)], (6, 6.6, 8.2), k=8, smooth=False)
    c.ball((8.5, -117, 247.5), (7, 10, 6), k=5)
    c.ball((5, -124, 242), (2.6, 5, 2.4), k=1.5, carve=True)
    c.tube([(13, -117, 251), (20, -113, 240), (25, -109, 228)], (.8, 1.1, .5), k=9, carve=True)


def carve_mouth(clay):
    """Lips, the line between them and the chin crease."""
    c = clay.fold(FACE_MIDDLE)
    c.tube([(0, -116.5, 219), (7, -116, 220), (20, -106, 213.5)], (3.6, 3.4, 1.2), k=3)
    c.tube([(0, -116, 209), (9, -114, 209.5), (19, -106.5, 212.5)], (4.4, 4, 1.2), k=3)
    c.tube([(0, -121, 214), (8, -119, 214.4), (19, -108, 213)], (.9, .9, .7), k=1.6, carve=True)
    c.tube([(0, -119, 233), (0, -120, 224)], (1.8, 2.4), k=3, carve=True, smooth=False)


def carve_helm(clay):
    """The pointed face opening, the crest, and flutes gathering toward the tail."""
    c = clay.fold(FACE_MIDDLE)
    x, y, z = c.points.T
    head = smoothstep(182, 200, z) * smoothstep(430, 390, z) * (x < 100) * smoothstep(-74, -50, y)
    fan = np.arctan2(z - 318 + 26 * np.sin((262 - y) / 95), 268 - y)
    ridge = np.abs(np.sin(fan * 17)) ** .7
    c.raise_by(head * smoothstep(5, 90, 262 - y) * (4.6 * ridge - 2) * smoothstep(4, 14, x))
    front = np.flatnonzero((y < -30) & (z > 170) & (z < 380) & (x < 80))
    if len(front):
        edge = spline([(0, 0, 344), (16, 0, 331), (34, 0, 314), (46, 0, 292), (49, 0, 264), (46, 0, 234), (38, 0, 206),
                       (27, 0, 184)])
        gap = polyline_distance(c.points[front] * (1, 0, 1), edge, np.zeros(len(edge)))
        rim = np.exp(-(gap / 5.5) ** 4) * smoothstep(-50, -72, y[front])
        c.dist[front] -= 7 * rim + 2.5 * np.exp(-((gap - 12) / 2) ** 2) * smoothstep(-32, -60, y[front]) * (x[front] > 40)
        c.material[front] = np.maximum(c.material[front], rim)
    c.tube([(0, -84, 344), (0, -98, 324), (0, -109, 303)], (6, 5, 2.5), k=5, material=GILT)
    c.ball((0, -100, 322), (6, 6, 9), k=2, material=GILT)
    crest = [(0, -84, 346), (0, -66, 356), (0, -34, 370), (0, 48, 368), (0, 130, 359), (0, 200, 335), (0, 246, 314)]
    c.tube(crest, (5, 7, 9, 10, 11, 10, 5), k=7, material=GILT)


def carve_goblin(clay):
    """The goblin's heavy brow, sunken slit eyes, broad nose and cheekbones."""
    c = clay.fold(GOBLIN_MIDDLE)
    c.tube([(16, -800, -1176), (60, -794, -1152), (112, -764, -1142), (148, -712, -1156)], (18, 25, 21, 5), k=30)
    c.ball((82, -826, -1205), (50, 36, 29), k=16, carve=True)
    c.ball((130, -764, -1200), (52, 54, 34), k=14, carve=True)
    c.ball((34, -796, -1222), (32, 38, 26), k=20)
    c.ball((42, -812, -1240), (44, 40, 28), k=20)
    c.ball((78, -776, -1207), (30, 27, 24), k=5)
    c.tube([(46, -802, -1217), (66, -813, -1196), (92, -810, -1189), (124, -779, -1201)], (4, 7, 8, 5), k=4)
    c.tube([(46, -802, -1217), (74, -815, -1220), (102, -804, -1219), (124, -779, -1201)], (4, 6, 6, 5), k=4)
    c.tube([(62, -809, -1209), (84, -813, -1207), (108, -797, -1206)], (1.5, 3.5, 1.5), k=2, carve=True)
    c.tube([(0, -735, -1130), (0, -800, -1176), (0, -864, -1222)], (10, 15, 22), k=22)
    c.ball((0, -889, -1233), (25, 20, 18), k=10)
    c.ball((27, -874, -1239), (18, 20, 14), k=8)
    c.ball((15, -896, -1247), (8, 12, 6), k=4, carve=True)
    c.tube([(56, -842, -1238), (104, -808, -1242), (143, -735, -1238), (148, -640, -1202), (140, -560, -1172)],
           (12, 18, 20, 18, 8), k=26)
    c.tube([(34, -878, -1226), (62, -864, -1246), (80, -846, -1275)], (4, 5, 3), k=9, carve=True)


def goblin_shade(points):
    """0..1 darkness of the hollows the source paints black: the sockets, the mouth and under the ears."""
    x, y, z = points.T
    x = np.abs(x - GOBLIN_MIDDLE)
    dark = np.zeros(len(points))
    for center, radii in (((130, -760, -1202), (60, 58, 35)), ((84, -816, -1206), (46, 40, 21)),
                          ((100, -800, -1294), (110, 150, 17)), ((160, -520, -1215), (50, 70, 30))):
        reach = np.sqrt(sum(((a - c) / r) ** 2 for a, c, r in zip((x, y, z), center, radii)))
        dark = np.maximum(dark, smoothstep(1.12, .55, reach))
    return dark


def carve_goblin_jaw(clay):
    """The snarling mouth: a torn opening back to the cheek, upper teeth and two lower tusks."""
    c = clay.fold(GOBLIN_MIDDLE)
    c.tube([(0, -884, -1266), (50, -874, -1264), (104, -838, -1268), (148, -770, -1276), (152, -690, -1282)],
           (13, 14, 14, 12, 4), k=16)
    c.tube([(0, -893, -1298), (52, -885, -1296), (112, -846, -1298), (158, -772, -1302), (172, -676, -1300)],
           (15, 16, 17, 15, 6), k=5, carve=True)
    row = [(7, -879), (21, -878), (35, -875), (66, -865), (81, -857), (96, -847), (110, -835), (123, -820), (135, -802),
           (145, -783), (152, -762), (157, -740)]
    for x, y in row:
        c.tube([(x, y, -1276), (x, y - 1, -1302)], (7, 2.5), k=1.5, smooth=False)
    c.tube([(50, -872, -1272), (51, -882, -1296), (50, -884, -1316)], (10, 7.5, 2), k=2)
    c.tube([(59, -874, -1326), (66, -884, -1300), (68, -880, -1270), (66, -872, -1248)], (12, 10, 7, 2), k=3)
    c.tube([(0, -880, -1330), (56, -872, -1328), (110, -834, -1328), (144, -764, -1328), (146, -650, -1330)],
           (12, 12, 13, 13, 4), k=22)


def carve_goblin_ears(clay):
    """Long pointed ears swept back along the skull, with neck cords below them."""
    c = clay.fold(GOBLIN_MIDDLE)
    x, y, z = c.points.T
    top = smoothstep(-1190, -1130, z) * smoothstep(-560, -700, y) * (z < -1050) * (x < 150)
    c.raise_by(top * 5 * np.sin((np.hypot(x * .55, y + 640) + .5 * z) / 8.5))
    ear = [(140, -622, -1262), (164, -566, -1216), (178, -500, -1160), (180, -430, -1116), (176, -366, -1088)]
    c.tube(ear, (12, 27, 27, 17, 3), k=22)
    c.tube([(x + 21, y + 4, z - 2) for x, y, z in ear[1:4]], (13, 15, 8), k=8, carve=True)
    c.tube([(158, -604, -1212), (180, -558, -1180), (192, -500, -1130), (188, -430, -1099), (177, -362, -1086)],
           (6, 8, 7, 6, 3), k=4)
    c.ball((160, -596, -1226), (12, 14, 19), k=6)
    cords = smoothstep(-590, -530, y) * smoothstep(-1170, -1230, z) * (z > -1345) * (x < 210)
    c.raise_by(cords * 11 * (np.abs(np.sin((y + .45 * z) / 24)) ** .8 - .5))
