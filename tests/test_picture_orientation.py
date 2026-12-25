# -*- coding: utf-8 -*-
"""
Pictures turned into a PDF come out the way the camera held them.

Measured on 9.1, with a 400 x 200 picture whose EXIF says "turn it a quarter":

    RGB JPEG        upright        (img2pdf turns it itself)
    grayscale JPEG  on its side    (re-encoded, and the turn was lost)
    CMYK JPEG       on its side
    WEBP            on its side
    mirrored (2)    the whole PDF failed: "Unsupported flipped rotation mode"

And in "one PDF per picture", a picture that failed left a PDF of 0 bytes
behind and reported the pictures that had worked as a failure.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PIL import Image

from core.converter import images_to_separate_pdfs, images_to_single_pdf


def picture(folder, name, mode="RGB", orientation=6, fmt="JPEG"):
    colour = {"L": 128, "RGB": (200, 100, 50), "CMYK": (0, 50, 100, 0)}[mode]
    image = Image.new(mode, (400, 200), colour)
    exif = Image.Exif()
    exif[0x0112] = orientation
    path = os.path.join(folder, name)
    image.save(path, fmt, exif=exif.tobytes())
    return path


def page_is_tall(pdf):
    with fitz.open(pdf) as f:
        return f[0].rect.height > f[0].rect.width


@pytest.mark.parametrize("name, mode, fmt", [
    ("rgb.jpg", "RGB", "JPEG"),
    ("gray.jpg", "L", "JPEG"),
    ("cmyk.jpg", "CMYK", "JPEG"),
    ("photo.webp", "RGB", "WEBP"),
    ("photo.tif", "RGB", "TIFF"),
])
def test_a_photo_taken_upright_comes_out_upright(tmp_path, name, mode, fmt):
    path = picture(str(tmp_path), name, mode, 6, fmt)
    out = str(tmp_path / "out.pdf")
    images_to_single_pdf([path], out)
    assert page_is_tall(out), "%s came out on its side" % name


def test_a_picture_with_no_turn_is_left_as_it_is(tmp_path):
    path = picture(str(tmp_path), "wide.jpg", orientation=1)
    out = str(tmp_path / "out.pdf")
    images_to_single_pdf([path], out)
    assert not page_is_tall(out)


@pytest.mark.parametrize("orientation", [2, 4, 5, 7])
def test_a_mirrored_selfie_does_not_stop_the_pdf(tmp_path, orientation):
    folder = str(tmp_path)
    paths = [picture(folder, "1.jpg", orientation=1),
             picture(folder, "2.jpg", orientation=orientation),
             picture(folder, "3.jpg", orientation=1)]
    out = str(tmp_path / "out.pdf")
    images_to_single_pdf(paths, out)              # raised on 9.1
    with fitz.open(out) as f:
        assert f.page_count == 3
    if orientation in (5, 7):                     # a quarter turn as well
        with fitz.open(out) as f:
            assert f[1].rect.height > f[1].rect.width


def test_the_mirror_is_undone(tmp_path):
    """Orientation 2 is a left-right mirror: the left edge belongs on the right."""
    image = Image.new("RGB", (200, 100), (255, 255, 255))
    for x in range(20):
        for y in range(100):
            image.putpixel((x, y), (0, 0, 0))          # dark band on the left
    exif = Image.Exif()
    exif[0x0112] = 2
    path = str(tmp_path / "selfie.jpg")
    image.save(path, "JPEG", exif=exif.tobytes(), quality=95)
    out = str(tmp_path / "out.pdf")
    images_to_single_pdf([path], out)
    with fitz.open(out) as f:
        pix = f[0].get_pixmap()
    right = pix.pixel(pix.width - 3, pix.height // 2)
    left = pix.pixel(2, pix.height // 2)
    assert sum(right) < sum(left), "the band is still on the left"


def test_one_bad_picture_leaves_no_empty_pdf(tmp_path):
    folder = str(tmp_path)
    good = [picture(folder, "a.jpg", orientation=1),
            picture(folder, "c.jpg", orientation=1)]
    bad = os.path.join(folder, "b.jpg")
    with open(bad, "wb") as f:
        f.write(b"not a picture")
    out = str(tmp_path / "out")
    with pytest.raises(RuntimeError) as raised:
        images_to_separate_pdfs([good[0], bad, good[1]], out)
    said = str(raised.value)
    assert "2 of 3" in said and "b.jpg" in said
    made = sorted(os.listdir(out))
    assert made == ["a.pdf", "c.pdf"], made
    assert all(os.path.getsize(os.path.join(out, n)) > 0 for n in made)


def test_a_mirrored_selfie_also_works_one_pdf_each(tmp_path):
    folder = str(tmp_path)
    paths = [picture(folder, "a.jpg", orientation=1),
             picture(folder, "b.jpg", orientation=2)]
    out = str(tmp_path / "out")
    made = images_to_separate_pdfs(paths, out)
    assert [os.path.basename(p) for p in made] == ["a.pdf", "b.pdf"]
    assert all(os.path.getsize(p) > 0 for p in made)
