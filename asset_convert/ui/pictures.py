"""Fit a picture into the box the menus' class and birthsign pictures share."""

from PIL import Image

#: The menus' picture shape: twice the 256x128 of Morrowind's own, for art drawn or read sharper than that.
PICTURE = (512, 256)


def fit_picture(image: Image.Image, size: tuple) -> Image.Image:
    """`image`'s painted part, whole, centered in a transparent `size`."""
    painted = image.crop(image.getbbox() or (0, 0, *image.size))
    scale = min(size[0] / painted.width, size[1] / painted.height)
    painted = painted.resize((max(1, round(painted.width * scale)), max(1, round(painted.height * scale))), Image.LANCZOS)
    out = Image.new(image.mode, size, 0)
    out.paste(painted, ((size[0] - painted.width) // 2, (size[1] - painted.height) // 2))
    return out
