"""The observatory's plates: aged bronze and copper with engraved panels, raised rings, framed windows and lenses."""
from functools import partial

import numpy as np

from building import Fitting
from compose import Bar, Cut, Piece, Set, composed
from scans import Stuff, surface

BRONZE = Stuff("Metal017", relief=1.5, contrast=.85, gloss=.5, hue=.3)
COPPER = Stuff("Metal017", size=.7, relief=1.2, contrast=.6, gloss=.5, hue=.15)
STEEL = Stuff("Metal023", relief=1.4, contrast=.9, gloss=.5, hue=.4)
GLASS = Stuff("Metal023", relief=.15, contrast=.3, gloss=.95, hue=.1)
DARK = (50, 30, 18)


def disc(x, y, radius, sides=16):
    """A round plate."""
    turns = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    return Cut(tuple(zip((x + radius * np.cos(turns)).round(3).tolist(), (y + radius * np.sin(turns)).round(3).tolist())))


def frame(left, top, right, bottom, wide=.9):
    """The four bars of a rectangle whose outer edge is the given box."""
    return (Piece(left, top, right, top + wide), Piece(left, bottom - wide, right, bottom),
            Piece(left, top + wide, left + wide, bottom - wide), Piece(right - wide, top + wide, right, bottom - wide))


def frames(*boxes, wide=.9):
    """The bars of several rectangles."""
    return tuple(bar for box in boxes for bar in frame(*box, wide))


def engraved(*pieces):
    """Lines cut into the plate."""
    return Set(pieces, BRONZE, lift=-7.0, corner=1.0, bevel=2.5, ragged=.8, gap=0.0, vary=0.0, paint=DARK)


def plates(*pieces, lift=11.0, paint=None, stuff=COPPER, keep=.7):
    """Plates and rims riveted on, their edges worn bright."""
    return Set(pieces, stuff, lift=lift, corner=2.0, bevel=6.0, ragged=1.0, gap=0.0, vary=.06, keep=keep, paint=paint, forged=.35)


def sunk(*pieces, paint=(44, 26, 16)):
    """Dark plates set back in a frame."""
    return Set(pieces, BRONZE, lift=-9.0, corner=1.5, bevel=4.0, ragged=1.0, gap=0.0, vary=.05, paint=paint)


def lens(x, y, radius, paint):
    """A polished round glass."""
    return Set((disc(x, y, radius),), GLASS, lift=radius * 3.2, corner=2.0, bevel=radius * 7.5, ragged=0.0, gap=0.0, vary=0.0, paint=paint)


#: 20_0, the dome's great plate: its engraved panels, its rings (x, y, radius), and the window with its shelves.
DOME_LINES = frames((92, 27, 134, 52), (92, 62, 112, 87), (97, 66, 107, 83), (147, 20, 199, 70), (152, 30, 194, 60), (118, 94, 134, 108),
                    (140, 75, 205, 110), (146, 80, 199, 105), (212, 38, 245, 112), (217, 70, 232, 107), (213, 114, 232, 136),
                    (235, 118, 246, 135), (182, 113, 206, 136), (127, 155, 160, 170), (127, 173, 160, 182), (127, 187, 142, 218),
                    (131, 191, 138, 214), (146, 189, 160, 204), (146, 206, 160, 218), (56, 150, 112, 196), (60, 154, 84, 192),
                    (14, 200, 118, 226))
DOME_SEAMS = (Piece(-5, 130, 137, 132), Piece(-5, 231, 261, 234), Piece(-5, 12, 261, 15), Piece(136, 16, 138, 143), Piece(120, 143, 122, 231))
DOME_RINGS, WINDOW = ((46, 72, 27), (34, 163, 15), (155, 129, 13)), (163, 140, 233, 228)
WINDOW_RIM, SIDE_RIM = frame(*WINDOW, 5), frame(235, 142, 254, 215, 3)
SHELVES = (Piece(182, 162, 224, 166), Piece(182, 176, 200, 210), Piece(204, 178, 219, 188), Piece(204, 191, 219, 200), Piece(204, 203, 219, 212))
#: 21_1: its engraved panels and the three stepped frames.
CIRCUIT = (*frames((7, 14, 41, 85), (10, 17, 21, 81), (4, 87, 41, 112), (62, 95, 73, 136), (6, 147, 38, 173), (50, 143, 73, 177),
                   (4, 174, 49, 212), (6, 178, 17, 208), (19, 179, 26, 190), (28, 179, 35, 190), (37, 180, 47, 190), (76, 129, 100, 153)),
           Bar(42, 88, 42, 168, 1.2), Bar(42, 168, 61, 184, 1.2), Bar(61, 184, 61, 202, 1.2), Bar(61, 202, 45, 218, 1.2),
           Bar(78, 186, 62, 212, 1.2), Bar(84, 200, 104, 200, 1.2), Piece(18, 215, 105, 216.2), Piece(18, 232, 102, 233.2))
STEPS = ((61, 37, 95, 84), (5, 117, 23, 142), (78, 155, 97, 179))
STRIP_RIM, STRIP_PLATE = frame(100, 5, 157, 58, 7), (Piece(111, 15, 146, 49),)
RIVETS = tuple(disc(x, 32, 3, 8) for x in (16, 48, 80, 176, 208, 240))
SQUARE_RIM, SQUARE_PLATE = frame(1, 1, 63, 63, 9), (Piece(17, 17, 47, 50),)
BADGE = ((48, 3), (93, 25), (93, 77), (46, 116), (3, 77), (3, 25))
BADGE_RIM = tuple(Bar(*one, *two, 5) for one, two in zip(BADGE, BADGE[1:] + BADGE[:1]))
PINS = ((30, 27), (68, 26), (24, 82), (70, 82))
SPOKES = tuple(Bar(*(65 + 21 * np.array((np.cos(a), np.sin(a)))).round(2).tolist(), *(65 + 36 * np.array((np.cos(a), np.sin(a)))).round(2).tolist(), 1.4)
               for a in np.radians(np.arange(0, 360, 22.5) + 6))


def ring_line(x, y, radius, sides=20):
    """A thin circle, as short bars."""
    turns = np.linspace(0, 2 * np.pi, sides + 1)
    spots = np.column_stack([x + radius * np.cos(turns), y + radius * np.sin(turns)]).round(3).tolist()
    return tuple(Bar(*one, *two, 1.4) for one, two in zip(spots, spots[1:]))


def stepped(left, top, right, bottom):
    """The layers of a frame that steps down to a dark middle."""
    wide = .16 * (right - left)
    inner = (left + 1.4 * wide, top + 1.4 * wide, right - 1.4 * wide, bottom - 1.4 * wide)
    return (plates(*frame(left, top, right, bottom, wide), paint=(74, 52, 30), lift=16.0), sunk(Piece(*inner)),
            plates(*frame(*inner, .8 * wide), paint=(158, 88, 32)))


BOSSES = (disc(22, 108, 14), disc(82, 108, 14), disc(52, 112, 10))
BOSS_CAPS = (disc(22, 108, 7), disc(82, 108, 7), disc(52, 112, 5))
SKINS = {
    "20_0": partial(composed, "20_0", [
        engraved(*DOME_LINES), engraved(*DOME_SEAMS), plates(*(disc(*ring) for ring in DOME_RINGS)),
        engraved(*(bar for x, y, r in DOME_RINGS for bar in ring_line(x, y, .74 * r))),
        plates(*(disc(x, y, .5 * r) for x, y, r in DOME_RINGS), lift=16.0),
        sunk(Piece(*WINDOW), Piece(237, 144, 252, 213)), plates(*SHELVES, paint=(120, 58, 26)),
        plates(*WINDOW_RIM, *SIDE_RIM, lift=18.0, paint=(142, 82, 36))], BRONZE, blur=9.0),
    "20_1": partial(surface, "20_1", BRONZE, blur=28.0),
    "20_2": partial(composed, "20_2", [sunk(Piece(-5, 77, 133, 95)), plates(Piece(-5, 81, 133, 91), paint=(116, 72, 44))], COPPER, blur=9.0),
    "20_3": partial(composed, "20_3", [
        plates(Piece(-5, -4, 261, 6), Piece(-5, 57, 261, 68), paint=(112, 70, 30)), sunk(Piece(104, 9, 153, 54)),
        plates(*STRIP_RIM, paint=(134, 98, 66)), plates(*STRIP_PLATE, lift=14.0), plates(*RIVETS, lift=16.0)], BRONZE, blur=7.0),
    "20_4": partial(composed, "20_4", [sunk(Piece(4, 4, 60, 60)), plates(*SQUARE_RIM), plates(*SQUARE_PLATE, lift=14.0)], BRONZE, scale=16),
    "20_5": partial(surface, "20_5", COPPER, blur=6.0), "20_6": partial(surface, "20_6", COPPER, blur=3.0, scale=16),
    "20_8": partial(composed, "20_8", [
        plates(*frame(0, 0, 64, 64, 6), paint=(150, 96, 52)),
        engraved(Bar(14, 14, 36, 54, 1.6), Bar(18, 12, 41, 54, 1.6), Bar(12, 28, 12, 54, 1.6), Bar(36, 46, 52, 44, 1.6)),
        plates(Cut(((22, 21), (28, 15), (50, 14), (51, 20), (44, 28), (30, 28))), paint=(136, 84, 50))], BRONZE, blur=7.0, scale=16),
    "21_0": partial(composed, "21_0", [
        sunk(Piece(51, 8, 74, 252), paint=(40, 42, 46)), plates(*frame(-3, 68, 110, 144, 5), paint=(110, 58, 26), lift=18.0),
        sunk(Piece(2, 73, 105, 139), paint=(62, 28, 14)), plates(*BOSSES, paint=(136, 66, 26)),
        plates(*BOSS_CAPS, paint=(164, 96, 44), lift=16.0)], STEEL, blur=9.0),
    "21_1": partial(composed, "21_1", [
        engraved(*CIRCUIT), plates(Piece(106, -5, 133, 261), paint=(120, 46, 16)),
        *(layer for box in STEPS for layer in stepped(*box))], BRONZE, blur=9.0),
    "21_2": partial(composed, "21_2", [
        plates(*frame(11, 11, 115, 116, 6), paint=(116, 62, 26)), plates(*frame(19, 17, 107, 109, 14), paint=(122, 88, 62), lift=14.0),
        plates(*frame(34, 34, 96, 95, 6), paint=(172, 74, 26), lift=18.0), sunk(Piece(40, 40, 90, 89), paint=(46, 14, 8)),
        plates(disc(64, 64, 20.5), paint=(190, 110, 40), lift=16.0), lens(64, 64, 17.5, (40, 12, 12))], COPPER, blur=9.0),
    "21_3": partial(composed, "21_3", [
        plates(Cut(BADGE), paint=(188, 124, 40), lift=8.0), plates(*BADGE_RIM, paint=(138, 82, 26), lift=17.0),
        plates(disc(49, 56, 28), paint=(150, 88, 28), lift=14.0), engraved(*ring_line(49, 56, 22)),
        plates(disc(49, 56, 18), paint=(172, 104, 34), lift=18.0),
        engraved(*frame(41, 87, 53, 103, 2), Bar(12, 53, 12, 62, 1.6), Bar(16, 53, 16, 62, 1.6), Bar(80, 50, 85, 56, 1.6)),
        lens(49, 55, 13, (206, 140, 46)), plates(*(disc(x, y, 3.4, 12) for x, y in PINS), paint=(206, 150, 70), lift=18.0)],
        COPPER, fill=(150, 98, 34)),
    "21_4": partial(composed, "21_4", [
        plates(disc(65, 65, 39.5), paint=(112, 72, 48), lift=12.0), engraved(*SPOKES), engraved(*ring_line(65, 65, 36.5)),
        plates(disc(65, 65, 21), paint=(66, 46, 36), lift=18.0), lens(65, 65, 18, (26, 18, 18))], STEEL, blur=9.0),
    "234_1": partial(surface, "234_1", BRONZE, blur=3.0, scale=16)}
FITTINGS = {
    "20_0": Fitting(0.0, ((tuple(disc(*ring) for ring in DOME_RINGS), 7.0), (tuple(disc(x, y, .5 * r) for x, y, r in DOME_RINGS), 11.0),
                          (WINDOW_RIM, 9.0), (SIDE_RIM, 6.0))),
    "20_3": Fitting(0.0, ((STRIP_RIM, 6.0), (STRIP_PLATE, 4.0))),
    "20_4": Fitting(0.0, ((SQUARE_RIM, 4.0), (SQUARE_PLATE, 3.0))),
    "20_8": Fitting(0.0, ((frame(0, 0, 64, 64, 6), 3.0),)),
    "21_0": Fitting(0.0, ((frame(0, 68, 110, 144, 5), 6.0), (BOSSES, 4.0), (BOSS_CAPS, 6.0))),
    "21_1": Fitting(0.0, tuple((frame(*box, .16 * (box[2] - box[0])), 6.0) for box in STEPS)),
    "21_2": Fitting(0.0, ((frame(11, 11, 115, 116, 6), 6.0), (frame(34, 34, 96, 95, 6), 9.0), ((disc(64, 64, 20.5),), 5.0),
                          ((disc(64, 64, 17.5),), 10.0))),
    "21_3": Fitting(0.0, (((Cut(BADGE),), 3.0), (BADGE_RIM, 7.0), ((disc(49, 56, 28),), 6.0), ((disc(49, 56, 18),), 9.0),
                          ((disc(49, 55, 13),), 14.0), (tuple(disc(x, y, 3.4, 12) for x, y in PINS), 6.0))),
    "21_4": Fitting(0.0, (((disc(65, 65, 39.5),), 5.0), ((disc(65, 65, 21),), 9.0), ((disc(65, 65, 18),), 14.0)))}
