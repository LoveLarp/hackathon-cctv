import cv2
import numpy as np
import pytest

from engine.attributes import colour_of
from engine.types import Colour


def _car(body_bgr, bg_bgr=(90, 95, 100), h=120, w=200, noise=6, seed=0):
    """A synthetic 'car' crop: a body-coloured blob on a road-coloured background."""
    rng = np.random.default_rng(seed)
    img = np.empty((h, w, 3), np.uint8)
    img[:] = bg_bgr
    cv2.rectangle(img, (int(w * .08), int(h * .15)), (int(w * .92), int(h * .88)), body_bgr, -1)
    # windows (dark) and wheels (black) like a real car
    cv2.rectangle(img, (int(w * .25), int(h * .17)), (int(w * .75), int(h * .32)), (40, 40, 40), -1)
    cv2.circle(img, (int(w * .25), int(h * .88)), int(h * .1), (15, 15, 15), -1)
    cv2.circle(img, (int(w * .75), int(h * .88)), int(h * .1), (15, 15, 15), -1)
    n = rng.integers(-noise, noise + 1, img.shape)
    return np.clip(img.astype(int) + n, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("bgr,expected", [
    ((245, 245, 245), Colour.white),
    ((18, 18, 18), Colour.black),
    ((175, 172, 170), Colour.silver),
    ((95, 95, 95), Colour.grey),
    ((30, 30, 200), Colour.red),
    ((190, 90, 20), Colour.blue),
    ((40, 150, 40), Colour.green),
    ((20, 210, 230), Colour.yellow),
    ((0, 120, 240), Colour.orange),
    ((30, 60, 100), Colour.brown),
    ((160, 200, 225), Colour.beige),
])
def test_colour_names(bgr, expected):
    bg = (60, 62, 64) if expected not in (Colour.grey, Colour.black) else (150, 160, 150)
    col, share = colour_of(_car(bgr, bg))
    assert col == expected, (bgr, col, share)


def test_grey_car_on_grey_road_still_named():
    col, _ = colour_of(_car((100, 100, 100), (98, 99, 101)))
    assert col in (Colour.grey, Colour.silver)


def test_degenerate():
    assert colour_of(np.zeros((4, 4, 3), np.uint8))[0] == Colour.unknown
    assert colour_of(None)[0] == Colour.unknown
