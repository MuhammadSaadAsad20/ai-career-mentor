"""Packs the rendered lights into the files that the web app loads.

    python web/art/pack.py RENDER_FOLDER      (needs numpy and Pillow)

lights-VIEW.webp holds six grey pictures in a grid: rings 1 to 5, then the lamp.
The browser colours each one and adds them up. depth-VIEW.webp is the distance of each pixel.
still-VIEW.webp is a finished picture, for browsers without WebGL and for places without motion.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

SOURCE = Path(sys.argv[1])
OUT = Path(__file__).resolve().parent.parent / "src" / "room"
# The same numbers as in src/room/lights.ts.
BRIGHTEST = 1.6
TINTS = ["#1a3cf5", "#b3123f", "#f23a1a", "#ff8a24", "#ffdcae", "#c9d4ff"]
EXPOSURE = 1.3
LAMP = 0.4
# How many pictures across. No side may pass 4096 pixels, the most that every device can load.
ACROSS = {"room": 2, "hall": 3, "seat": 3}

rng = np.random.default_rng(1)


def eight_bits(picture):
    # A little noise hides the steps between the 256 values in the slow, dark gradients.
    return (np.clip(picture + rng.uniform(-0.5, 0.5, picture.shape) / 255, 0, 1) * 255).astype(np.uint8)


def linear(colour):
    c = np.array([int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c < 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def develop(x):
    """From light to what a screen shows: a film-like curve, then the screen's own."""
    x = np.clip(x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14), 0, 1)
    return np.where(x < 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


for view in ("room", "hall", "seat"):
    lights = [np.load(SOURCE / f"{view}-{number}.npy") for number in range(1, 7)]
    # The square root keeps detail in the dark parts. The browser squares it again.
    small = [np.sqrt(np.clip(light / BRIGHTEST, 0, 1)) for light in lights]
    across = ACROSS[view]
    grid = np.vstack([np.hstack(small[i : i + across]) for i in range(0, 6, across)])
    Image.fromarray(eight_bits(grid)).save(OUT / f"lights-{view}.webp", quality=88, method=6)

    depth = Image.fromarray(eight_bits(np.load(SOURCE / f"{view}-depth.npy")))
    depth.resize((depth.width // 3, depth.height // 3)).save(OUT / f"depth-{view}.webp", quality=80, method=6)

    levels = [1, 1, 1, 1, 1, LAMP]
    still = sum(light[..., None] * linear(tint) * level for light, tint, level in zip(lights, TINTS, levels))
    Image.fromarray(eight_bits(develop(still * EXPOSURE))).save(OUT / f"still-{view}.webp", quality=84, method=6)

for file in sorted(OUT.glob("*.webp")):
    print(f"{file.name}: {file.stat().st_size // 1024} KB, {Image.open(file).size}")
