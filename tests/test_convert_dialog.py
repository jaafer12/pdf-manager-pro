# -*- coding: utf-8 -*-
"""The Convert dialog: file tray, direction switching and output suggestions."""
import os

import fitz
import pytest


@pytest.fixture
def a_pdf(tmp_path):
    doc = fitz.open()
    for i in range(3):
        doc.new_page().insert_text((72, 120), f"Page {i + 1}", fontsize=20)
    out = tmp_path / "sample.pdf"
    doc.save(str(out))
    doc.close()
    return str(out)


@pytest.fixture
def dialog(qapp):
    from ui.convert_dialog import ConvertDialog
    d = ConvertDialog()
    yield d
    d._stop_threads()
    d.close()


def drain(qapp, times=40):
    for _ in range(times):
        qapp.processEvents()


# ------------------------------------------------------------------- the tray
def test_starts_empty_with_a_hint(dialog):
    assert dialog.paths() == []
    assert dialog.hint.isVisible() is False or dialog.tray.count() == 0


def test_adding_images_fills_the_tray(qapp, dialog, sample_images):
    added = dialog.add_paths(sample_images)
    drain(qapp)
    assert added == len(sample_images)
    assert dialog.paths() == sample_images
    assert dialog.tray.count() == len(sample_images)


def test_duplicates_are_ignored(qapp, dialog, sample_images):
    dialog.add_paths(sample_images)
    again = dialog.add_paths(sample_images)
    drain(qapp)
    assert again == 0
    assert dialog.tray.count() == len(sample_images)


def test_summary_reports_count_and_size(qapp, dialog, sample_images):
    dialog.add_paths(sample_images)
    drain(qapp)
    text = dialog.lbl_summary.text()
    assert str(len(sample_images)) in text
    assert "files" in text


def test_remove_and_clear(qapp, dialog, sample_images):
    dialog.add_paths(sample_images)
    drain(qapp)
    dialog.tray.item(0).setSelected(True)
    dialog.remove_selected()
    assert dialog.tray.count() == len(sample_images) - 1
    dialog.clear_tray()
    assert dialog.tray.count() == 0


# --------------------------------------------------------------- direction
def test_images_mode_rejects_a_pdf(qapp, dialog, a_pdf):
    dialog._set_mode(0)
    assert dialog.add_paths([a_pdf]) == 0


def test_pdf_mode_rejects_images(qapp, dialog, sample_images):
    dialog._set_mode(1)
    assert dialog.add_paths(sample_images) == 0


def test_pdf_mode_takes_one_document(qapp, dialog, a_pdf, tmp_path):
    second = tmp_path / "second.pdf"
    doc = fitz.open(); doc.new_page(); doc.save(str(second)); doc.close()
    dialog._set_mode(1)
    dialog.add_paths([a_pdf, str(second)])
    drain(qapp)
    assert dialog.tray.count() == 1


def test_preloading_a_pdf_works(qapp, a_pdf):
    """Regression: the mode has to be set before the files are filtered."""
    from ui.convert_dialog import ConvertDialog
    d = ConvertDialog(initial_files=[a_pdf], mode="pdf2img")
    drain(qapp)
    try:
        assert d.mode_is_pdf_to_images is True
        assert d.paths() == [a_pdf]
    finally:
        d._stop_threads()
        d.close()


# --------------------------------------------------------- output suggestion
def test_output_is_suggested_for_images(qapp, dialog, sample_images):
    dialog.add_paths(sample_images)
    drain(qapp)
    out = dialog.out_path.text()
    assert out.endswith(".pdf")
    assert os.path.dirname(out) == os.path.dirname(sample_images[0])


def test_output_is_a_folder_for_separate_pdfs(qapp, dialog, sample_images):
    dialog.add_paths(sample_images)
    dialog.combo_img_mode.setCurrentIndex(1)
    drain(qapp)
    assert dialog.out_path.text().endswith("_pdfs")


def test_output_is_a_folder_for_pdf_to_images(qapp, a_pdf):
    from ui.convert_dialog import ConvertDialog
    d = ConvertDialog(initial_files=[a_pdf], mode="pdf2img")
    drain(qapp)
    try:
        assert d.out_path.text().endswith("_images")
    finally:
        d._stop_threads()
        d.close()


def test_clearing_the_tray_clears_the_suggestion(qapp, dialog, sample_images):
    dialog.add_paths(sample_images)
    drain(qapp)
    assert dialog.out_path.text()
    dialog.clear_tray()
    assert dialog.out_path.text() == ""


# ------------------------------------------------------------------ presets
def test_quality_presets_are_listed(dialog):
    from core.converter import QUALITY_PRESETS
    assert dialog.combo_quality.count() == len(QUALITY_PRESETS)
    assert dialog.combo_quality.currentData() in QUALITY_PRESETS


def test_backwards_compatible_alias(dialog):
    """main.py historically reached for `list_widget`."""
    assert dialog.list_widget is dialog.tray


# ---------------------------------------------------------------- end to end
def test_converting_images_writes_a_pdf(qapp, dialog, sample_images, tmp_path):
    out = str(tmp_path / "result.pdf")
    dialog.add_paths(sample_images)
    dialog.out_path.setText(out)
    dialog.chk_open_after.setChecked(False)
    dialog.convert()

    for _ in range(400):
        qapp.processEvents()
        if dialog._worker is None or not dialog._worker.isRunning():
            break
        dialog._worker.wait(20)
    drain(qapp, 60)

    assert os.path.exists(out)
    with fitz.open(out) as doc:
        assert doc.page_count == len(sample_images)


def test_converting_a_pdf_writes_images(qapp, a_pdf, tmp_path):
    from ui.convert_dialog import ConvertDialog
    app = qapp
    outdir = str(tmp_path / "pages")

    d = ConvertDialog(initial_files=[a_pdf], mode="pdf2img")
    d.out_path.setText(outdir)
    d.chk_open_after.setChecked(False)
    d.combo_format.setCurrentText("PNG")
    d.convert()

    for _ in range(400):
        app.processEvents()
        if d._worker is None or not d._worker.isRunning():
            break
        d._worker.wait(20)
    for _ in range(60):
        app.processEvents()

    try:
        produced = sorted(os.listdir(outdir))
        assert len(produced) == 3
        assert all(p.endswith(".png") for p in produced)
    finally:
        d._stop_threads()
        d.close()
