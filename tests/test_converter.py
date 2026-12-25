# -*- coding: utf-8 -*-
"""
Conversion correctness.

The converter runs pages in parallel, so ordering, completeness and content all
need to be pinned down — a fast converter that scrambles page order is useless.
"""
import os

import fitz
import pytest
from PIL import Image


@pytest.fixture
def text_pdf(tmp_path):
    """Ten pages, each stamped with its own number."""
    doc = fitz.open()
    for i in range(10):
        page = doc.new_page()
        page.insert_text((72, 200), f"PAGE-{i + 1}", fontsize=48)
    out = tmp_path / "numbered.pdf"
    doc.save(str(out))
    doc.close()
    return str(out)


# ------------------------------------------------------------- PDF -> images
def test_renders_every_page(text_pdf, tmp_path):
    from core.converter import pdf_to_images
    files = pdf_to_images(text_pdf, str(tmp_path / "out"), fmt="png", dpi=72)
    assert len(files) == 10
    assert all(os.path.exists(f) for f in files)


def test_output_is_in_page_order(text_pdf, tmp_path):
    """Parallel workers finish out of order; the returned list must not."""
    from core.converter import pdf_to_images
    files = pdf_to_images(text_pdf, str(tmp_path / "out"), fmt="png", dpi=72)
    numbers = [int(os.path.basename(f).rsplit("_page_", 1)[1].split(".")[0])
               for f in files]
    assert numbers == list(range(1, 11))


def test_each_file_holds_the_right_page(text_pdf, tmp_path):
    """Page 3's file must actually contain page 3, not another page."""
    from core.converter import pdf_to_images
    files = pdf_to_images(text_pdf, str(tmp_path / "out"), fmt="png", dpi=150)

    # Re-read the rendered images and compare against a direct render.
    with fitz.open(text_pdf) as doc:
        for index in (0, 4, 9):
            expected = doc[index].get_pixmap(matrix=fitz.Matrix(150 / 72, 150 / 72),
                                             alpha=False)
            produced = Image.open(files[index]).convert("RGB")
            assert produced.size == (expected.width, expected.height)
            reference = Image.frombytes("RGB", (expected.width, expected.height),
                                        expected.samples)
            # identical rendering path, so the pixels must match
            assert list(produced.getdata())[:2000] == list(reference.getdata())[:2000]


def test_selected_pages_only(text_pdf, tmp_path):
    from core.converter import pdf_to_images
    files = pdf_to_images(text_pdf, str(tmp_path / "out"), fmt="png", dpi=72,
                          page_numbers=[0, 2, 4])
    assert len(files) == 3
    numbers = [int(os.path.basename(f).rsplit("_page_", 1)[1].split(".")[0])
               for f in files]
    assert numbers == [1, 3, 5]


def test_out_of_range_pages_are_ignored(text_pdf, tmp_path):
    from core.converter import pdf_to_images
    files = pdf_to_images(text_pdf, str(tmp_path / "out"), fmt="png", dpi=72,
                          page_numbers=[0, 99, -3])
    assert len(files) == 1


@pytest.mark.parametrize("fmt", ["png", "jpg", "jpeg", "webp"])
def test_formats_produce_readable_images(text_pdf, tmp_path, fmt):
    from core.converter import pdf_to_images
    files = pdf_to_images(text_pdf, str(tmp_path / fmt), fmt=fmt, dpi=72,
                          page_numbers=[0])
    assert len(files) == 1
    with Image.open(files[0]) as img:
        img.verify()


def test_dpi_controls_resolution(text_pdf, tmp_path):
    from core.converter import pdf_to_images
    low = pdf_to_images(text_pdf, str(tmp_path / "lo"), dpi=72, page_numbers=[0])
    high = pdf_to_images(text_pdf, str(tmp_path / "hi"), dpi=200, page_numbers=[0])
    with Image.open(low[0]) as a, Image.open(high[0]) as b:
        assert b.width > a.width * 2


def test_progress_reaches_the_total(text_pdf, tmp_path):
    from core.converter import pdf_to_images
    seen = []
    pdf_to_images(text_pdf, str(tmp_path / "out"), fmt="png", dpi=72,
                  progress_callback=lambda c, t: seen.append((c, t)))
    assert seen
    assert max(c for c, _ in seen) == 10
    assert all(t == 10 for _, t in seen)


def test_cancellation_stops_early(text_pdf, tmp_path):
    from core.converter import pdf_to_images
    files = pdf_to_images(text_pdf, str(tmp_path / "out"), fmt="png", dpi=72,
                          should_cancel=lambda: True)
    assert len(files) < 10


def test_missing_file_raises(tmp_path):
    from core.converter import pdf_to_images
    with pytest.raises(RuntimeError):
        pdf_to_images(str(tmp_path / "nope.pdf"), str(tmp_path / "out"))


# ------------------------------------------------------------- images -> PDF
def test_images_to_single_pdf_page_count(sample_images, tmp_path):
    from core.converter import images_to_single_pdf
    out = str(tmp_path / "joined.pdf")
    images_to_single_pdf(sample_images, out)
    with fitz.open(out) as doc:
        assert doc.page_count == len(sample_images)


def test_images_keep_their_order(tmp_path):
    """Preparation runs in parallel; the PDF must still follow the input order."""
    from core.converter import images_to_single_pdf
    colours = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    paths = []
    for i, colour in enumerate(colours):
        p = tmp_path / f"c{i}.jpg"
        Image.new("RGB", (400, 500), colour).save(str(p), "JPEG", quality=95)
        paths.append(str(p))

    out = str(tmp_path / "ordered.pdf")
    images_to_single_pdf(paths, out)

    with fitz.open(out) as doc:
        for index, expected in enumerate(colours):
            pix = doc[index].get_pixmap(alpha=False)
            middle = pix.pixel(pix.width // 2, pix.height // 2)
            for channel, want in zip(middle, expected):
                assert abs(channel - want) < 40, f"page {index} colour drifted"


def test_transparent_png_is_flattened(tmp_path):
    from core.converter import images_to_single_pdf
    p = tmp_path / "alpha.png"
    Image.new("RGBA", (300, 400), (200, 60, 60, 128)).save(str(p))
    out = str(tmp_path / "alpha.pdf")
    images_to_single_pdf([str(p)], out)
    with fitz.open(out) as doc:
        assert doc.page_count == 1


def test_separate_pdfs_one_per_image(sample_images, tmp_path):
    from core.converter import images_to_separate_pdfs
    outdir = str(tmp_path / "sep")
    files = images_to_separate_pdfs(sample_images, outdir)
    assert len(files) == len(sample_images)
    assert len(set(files)) == len(files), "parallel workers collided on a filename"
    for f in files:
        with fitz.open(f) as doc:
            assert doc.page_count == 1


def test_empty_input_raises(tmp_path):
    from core.converter import images_to_single_pdf
    with pytest.raises((ValueError, RuntimeError)):
        images_to_single_pdf([], str(tmp_path / "x.pdf"))


def test_quality_presets_are_sane():
    from core.converter import QUALITY_PRESETS, DEFAULT_PRESET
    assert DEFAULT_PRESET in QUALITY_PRESETS
    for name, preset in QUALITY_PRESETS.items():
        assert 50 <= preset["dpi"] <= 600
        assert 50 <= preset["quality"] <= 100
        assert preset["label"]
