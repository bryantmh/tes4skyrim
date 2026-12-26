"""Ship's timber: every board its own cut of a scanned wood, bare or under worn paint, with open seams and nails.

See: docs/commentary/assets_redguard_visual_overhaul.md#ship-timber
"""
from dataclasses import dataclass

import numpy as np

from scans import Stuff as Scan, picked, scan
from skins import blend, grid, noise, step, tint

#: Weathered, cracked oak for hulls and decks, and straight pine, its grain running down the scan, for masts and rails.
OAK, SPAR = Scan("Wood062", relief=1.6, contrast=1.45, hue=.3), Scan("Wood092", relief=1.1, contrast=1.7, hue=.3)
#: Where across the pine scan a pole may start: past the scan's one round knot, which would repeat along it.
CLEAR = 190
#: The color of wood that has lost its paint to sun and salt.
BARE = np.array((112, 95, 75)) / 255
NAIL = (.10, .075, .06)


@dataclass
class Deal:
    """A page's boards, per texel: scanned tone and relief, seams, nails and rust (0..1), and texels to the nearest seam."""

    tone: np.ndarray
    relief: np.ndarray
    seam: np.ndarray
    nails: np.ndarray
    rust: np.ndarray
    edge: np.ndarray


def deal(shape, boards, flow=None, stuff=OAK):
    """Lay a page of `boards` (a skins.Boards), each cut from its own place in the scan `stuff`.

    `flow` replaces the down coordinate (0..1), so boards can follow a painted curve.
    """
    u, v = grid(shape)[::-1] if boards.upright else grid(shape)
    long, wide = shape if boards.upright else shape[::-1]
    rng = np.random.default_rng(boards.seed)
    place = (v if flow is None else flow) * boards.count
    row, tall = np.floor(place).astype(int), wide / boards.count
    row, down = (np.mod(row, boards.count) if flow is None else np.mod(row, 97)), place - row
    ends = max(boards.joints, 1)
    run = u * ends - (rng.random(97)[row] if boards.joints else 0)
    piece = np.mod(np.floor(run).astype(int), ends)
    along = (run - np.floor(run)) * long / ends
    number = np.mod(row * 7 + piece, 211)
    starts = rng.integers(0, scan(stuff.name)[1].shape[0], (2, 211))
    tone, relief = picked(stuff, starts[0][number] + down * tall / stuff.size, starts[1][number] + along / stuff.size)
    butt = np.minimum(along, long / ends - along) if boards.joints else np.full(shape, 1e3)
    edge = np.minimum(np.minimum(down, 1 - down) * tall, butt) + .9 * noise(shape, (40, 40), 2, boards.seed + 2)
    shade = 1 + .20 * (rng.random((211, 1)) - .5) + .05 * (rng.random((211, 3)) - .5)
    lift = 2.4 * (rng.random(211) - .5)
    heads, rust = nailed(boards, butt, down, tall)
    return Deal(tone * shade[number], relief + lift[number], step(3.2, 1.0, edge), heads, rust, edge)


def nailed(boards, butt, down, tall):
    """(nail heads, rust round them) of the pair beside every butt joint."""
    if not (boards.nails and boards.joints):
        return np.zeros_like(butt), np.zeros_like(butt)
    away = np.hypot(butt - 15, (np.abs(down - .5) - .24) * tall)
    return step(4.2, 2.8, away), step(15, 3, away)


def timbered(laid, away, upright, stuff, seed):
    """Lay one whole timber over the boards: `away` is texels outside its outline, negative inside; its shadow falls round it."""
    rows, cols = np.indices(away.shape)
    start = np.random.default_rng(seed).integers(0, scan(stuff.name)[1].shape[0], 2)
    down, along = (cols, rows) if upright else (rows, cols)
    tone, relief = picked(stuff, start[0] + down / stuff.size, start[1] + along / stuff.size)
    inside = step(.8, -.8, away)
    laid.tone = laid.tone * (1 - .5 * np.exp(-np.maximum(away, 0) / 10))[..., None]
    laid.tone = laid.tone * (1 - inside[..., None]) + tone * inside[..., None]
    laid.relief = laid.relief * (1 - inside) + relief * inside
    laid.seam, laid.nails, laid.rust = (field * (1 - inside) for field in (laid.seam, laid.nails, laid.rust))
    laid.edge = np.where(away < 0, -2 * away, np.minimum(laid.edge, away))


def bare(laid, color):
    """The color map of unpainted boards."""
    return color * laid.tone


def coated(laid, color, share, seed):
    """(color map, paint 0..1) of painted boards that have lost `share` of their paint, first on edges and raised grain."""
    shape = laid.edge.shape
    grain = laid.relief / max(laid.relief.std(), 1e-6)
    loss = (.62 * noise(shape, (5, 4), 5, seed, .62) + .20 * noise(shape, (90, 6), 2, seed + 1) + .20 * grain
            + .55 * np.exp(-np.maximum(laid.edge, 0) / 5))
    limit, thin = np.quantile(loss, [1 - share, max(1 - 3.2 * share, 0)])
    paint = 1 - step(limit - .03, limit + .05, loss)
    worn = .34 * step(thin, limit, loss)
    faded = 1 + .09 * np.clip(noise(shape, (4, 5), 4, seed + 2), -1.4, 1.4)
    film = tint(color * (1 + (laid.tone - 1) * .55), faded)
    return blend(BARE * laid.tone, blend(film, BARE * laid.tone, worn), paint), paint


def joined(color, height, gloss, laid, cover):
    """Cut the seams and drive the nails of `laid` into the maps where `cover` (0..1) is wood."""
    shadow = .30 * np.exp(-np.maximum(laid.edge, 0) / 4.5)
    color = tint(color, 1 - cover * np.maximum(shadow, .80 * laid.seam))
    color = blend(color, (.24, .12, .06), .30 * laid.rust * cover)
    color = blend(color, NAIL, .85 * laid.nails * cover)
    height = height + cover * (1.2 * laid.nails - 5.0 * laid.seam - 2.2 * np.exp(-np.maximum(laid.edge, 0) / 3))
    return color, height, gloss * (1 - .7 * laid.seam * cover)


def round_timber(shape, stuff=SPAR, wide=300, seed=0, upright=False):
    """(tone, relief) for a pole or rail: grain along it, `wide` texels of the scan round it, the last fifth faded into the first."""
    long, around = shape if upright else shape[::-1]
    side = scan(stuff.name)[1].shape[0]
    first = np.random.default_rng(seed).integers(CLEAR, side - wide)
    share = np.arange(around) / around
    cols = np.arange(long) * max(1, round(long / side)) * side / long
    down, across = np.meshgrid(first + share * wide, cols, indexing="ij")
    (tone, relief), (next_tone, next_relief) = picked(stuff, across, down), picked(stuff, across, down - wide)
    fade = step(.8, 1, share)[:, None]
    tone, relief = tone + (next_tone - tone) * fade[..., None], relief + (next_relief - relief) * fade
    return (tone.swapaxes(0, 1), relief.T) if upright else (tone, relief)
