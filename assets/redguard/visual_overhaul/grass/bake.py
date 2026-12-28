"""The atlas of a grass's cards: four rendered views of a clump side by side, and their mip levels.

See: docs/commentary/tes4_export_redguard.md#grass
"""
import numpy as np

#: Alpha the game cuts at; smaller mip levels keep the share of the picture above it.
CUTOFF = 100 / 255
GAMMA = 2.2
#: Share of a pixel's hue that is the plant's average, and the light, in averages, at which brightness levels off by half.
HUE, SHOULDER = .5, 2.0
#: The spread of the light in every picture, as the deviation of its logarithm, and the most it is stretched to get there.
SPREAD, STRETCH = .6, 3.0


def halved(image: np.ndarray) -> np.ndarray:
    """An image averaged down to half its side, its color weighed by coverage."""
    side = image.shape[0] // 2
    weighed = np.concatenate([image[..., :3] * image[..., 3:], image[..., 3:]], -1)
    mean = weighed.reshape(side, 2, side, 2, 4).mean((1, 3))
    mean[..., :3] /= np.maximum(mean[..., 3:], 1e-6)
    return mean


def filled(levels: list) -> list:
    """The levels with empty pixels colored from the next smaller one, so blade edges take no dark fringe."""
    out = [levels[-1]]
    for level in reversed(levels[:-1]):
        under = out[0][..., :3].repeat(2, 0).repeat(2, 1)
        out.insert(0, np.concatenate([np.where(level[..., 3:] > 0, level[..., :3], under), level[..., 3:]], -1))
    return out


def kept_cover(alpha: np.ndarray, share: float) -> np.ndarray:
    """Alpha raised, never lowered, until `share` of the pixels stay above the cutoff."""
    at_share = np.quantile(alpha, 1 - share, method='higher')
    return np.clip(alpha * max(1, CUTOFF / max(at_share, 1e-3)), 0, 1)


def softened(light: np.ndarray, color: np.ndarray) -> np.ndarray:
    """Linear colors with highlights held down and hues nearer `color`: white tips turn gray in the game's shade."""
    gray = np.maximum(light.mean(-1, keepdims=True), 1e-6)
    hue = HUE * color / color.mean() + (1 - HUE) * light / gray
    return hue * gray / (gray + SHOULDER * color.mean())


def contrasted(level: np.ndarray, color: np.ndarray) -> np.ndarray:
    """A mip level with the light of what it shows spread by `SPREAD` about `color`: averaging blades turns them into one flat shape."""
    shown = level[..., 3] > CUTOFF
    light = np.log(np.maximum(level[..., :3].mean(-1), 1e-6))
    middle = light[shown].mean() if shown.any() else 0
    stretch = np.clip(SPREAD / max(light[shown].std(), 1e-3), 1, STRETCH) if shown.any() else 1
    out = level.copy()
    out[..., :3] *= np.exp((stretch - 1) * np.clip(light - middle, -1.5, 1.5))[..., None]
    out[..., :3] *= color / np.maximum(out[shown][:, :3].mean(0), 1e-6) if shown.any() else 1
    return out


def atlas(views: list, color: list) -> list:
    """The mip levels (RGBA bytes, foot first) of four views (linear color times coverage, coverage), `color` on average."""
    top = np.concatenate([np.concatenate(views[:2], 1), np.concatenate(views[2:], 1)]).astype(np.float64)
    top[..., :3] /= np.maximum(top[..., 3:], 1e-6)
    shown = top[..., 3] > CUTOFF
    wanted = (np.array(color) / 255) ** GAMMA
    top[..., :3] = softened(top[..., :3] * wanted / top[shown][:, :3].mean(0), wanted)
    levels = [top]
    while levels[-1].shape[0] > 1:
        levels.append(halved(levels[-1]))
    mips = []
    for level in filled(levels):
        painted = np.clip(contrasted(level, wanted)[..., :3], 0, 1) ** (1 / GAMMA)
        mips.append((np.dstack([painted, kept_cover(level[..., 3], shown.mean())]) * 255).round().astype(np.uint8))
    return mips
