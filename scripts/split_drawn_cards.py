"""Split landing/src/assets/drawn-cards.png into two layers for the hero float animation.

drawn-card-front.webp:gold card + its motion marks
drawn-card-back.webp: holographic card + its marks, with the part hidden behind the gold card filled in

Both are the full picture size (x2, with smoothed edges), so stacking them gives the original drawing.
Needs: numpy, scipy, pillow.   Run: python3 scripts/split_drawn_cards.py
"""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ASSETS = Path(__file__).resolve().parent.parent / 'landing/src/assets'
OUTLINE = 6           # px, thickness of the drawn card outline
SHIFT = (162, -71)    # (y, x) from the gold card to the same spot on the holographic card
SKEW = 11             # px, extra downward shift at the left end, where the two drawings differ slightly
SCALE = 2

img = np.array(Image.open(ASSETS / 'drawn-cards.png').convert('RGBA')).astype(float)
rgb, solid = img[..., :3], img[..., 3] > 128
dark = (rgb.max(-1) < 90) & solid

# separate the two cards (one connected blob) from the loose motion marks
blobs, n = ndi.label(solid, np.ones((3, 3)))
cards = blobs == 1 + np.argmax(ndi.sum(solid, blobs, range(1, n + 1)))
marks = solid & ~cards
yy, xx = np.indices(solid.shape)
front_marks = marks & (yy < 300) & (xx > 400)

# gold card = its two paper areas (gold, grey), holes filled, grown by the outline
paper, _ = ndi.label(solid & ~dark)
gold = np.isin(paper, [paper[180, 330], paper[300, 400]])
gold = ndi.binary_fill_holes(ndi.binary_closing(gold, np.ones((3, 3)), iterations=5))


def grow(mask, r):
    return ndi.distance_transform_edt(~mask) <= r


front = grow(gold, OUTLINE + .3) & cards
# final cut-out: only the ink of the outline, so no colour of the card behind comes along
front_cut = gold | (grow(gold, OUTLINE - 1) & dark & cards)
front_cut = ndi.binary_opening(front_cut, np.ones((3, 3)))


def to_back(mask):
    dy = SHIFT[0] + SKEW * np.clip((500 - xx) / 305, 0, 1)
    return ndi.map_coordinates(mask.astype(float), [yy - dy, xx - SHIFT[1]], order=1) > .5


# holographic card: what is visible, plus the gold card's silhouette moved onto it
visible = cards & ~ndi.binary_dilation(front, iterations=2)
hidden = to_back(front)
hidden &= ndi.binary_dilation(front, iterations=2)
back = visible | hidden

# fill the hidden part: colours spread in from the visible card, line work borrowed from the gold card
known = visible & ~ndi.binary_dilation(dark, iterations=2)
known &= yy < 460
near = ndi.distance_transform_edt(~known, return_distances=False, return_indices=True)
fill = rgb[near[0], near[1]]
fill[known] = rgb[known]
for _ in range(1500):
    fill = np.where(known[..., None], rgb, ndi.uniform_filter(fill, (3, 3, 0)))
ink = to_back(dark & front)
back_rgb = np.where((visible | marks)[..., None], rgb, np.where(ink[..., None], 0, fill))


def save(name, color, mask):
    # bleed colour past the edge so scaling never mixes in the transparent background
    i = ndi.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    size = (mask.shape[1] * SCALE, mask.shape[0] * SCALE)
    c = Image.fromarray(color[i[0], i[1]].clip(0, 255).astype('uint8')).resize(size, Image.LANCZOS)
    a = np.array(Image.fromarray((mask * 255).astype('uint8')).resize(size, Image.BICUBIC)).astype(float)
    a = ((ndi.gaussian_filter(a, 1.2) / 255 - .5) * 2 + .5).clip(0, 1) * 255   # smooth the jagged edge
    c.putalpha(Image.fromarray(a.astype('uint8')))
    c.save(ASSETS / name, lossless=False, quality=90, method=6)


save('drawn-card-front.webp', rgb, front_cut | front_marks)
save('drawn-card-back.webp', back_rgb, back | (marks & ~front_marks))
