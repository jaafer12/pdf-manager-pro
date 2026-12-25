# -*- coding: utf-8 -*-
"""Merge: per-file page selection, ordering, and the dialog around it."""
import os

import fitz
import pytest


def make_pdf(path, pages, label):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 120), f"{label}-{i + 1}", fontsize=24)
    doc.save(str(path))
    doc.close()
    return str(path)


@pytest.fixture
def three_pdfs(tmp_path):
    return [
        make_pdf(tmp_path / "alpha.pdf", 3, "A"),
        make_pdf(tmp_path / "beta.pdf", 4, "B"),
        make_pdf(tmp_path / "gamma.pdf", 2, "C"),
    ]


def labels(path):
    with fitz.open(path) as doc:
        return [doc[i].get_text().strip() for i in range(doc.page_count)]


# ------------------------------------------------------------------- core
def test_merge_keeps_file_order(three_pdfs, tmp_path):
    from core.pdf_operations import merge_pdfs
    out = str(tmp_path / "out.pdf")
    merge_pdfs(three_pdfs, out)
    assert labels(out) == ["A-1", "A-2", "A-3", "B-1", "B-2", "B-3", "B-4",
                           "C-1", "C-2"]


def test_page_selection_per_file(three_pdfs, tmp_path):
    from core.pdf_operations import merge_pdfs
    out = str(tmp_path / "sel.pdf")
    merge_pdfs(three_pdfs, out, page_selections=[[0], [1, 3], None])
    assert labels(out) == ["A-1", "B-2", "B-4", "C-1", "C-2"]


def test_selection_ignores_out_of_range_pages(three_pdfs, tmp_path):
    from core.pdf_operations import merge_pdfs
    out = str(tmp_path / "clamp.pdf")
    merge_pdfs(three_pdfs, out, page_selections=[[0, 99], None, None])
    assert labels(out)[0] == "A-1"
    assert len(labels(out)) == 1 + 4 + 2


def test_empty_selection_everywhere_raises(three_pdfs, tmp_path):
    from core.pdf_operations import merge_pdfs
    with pytest.raises(RuntimeError):
        merge_pdfs(three_pdfs, str(tmp_path / "none.pdf"),
                   page_selections=[[], [], []])


def test_interleave_alternates(three_pdfs, tmp_path):
    from core.pdf_operations import merge_pdfs
    out = str(tmp_path / "inter.pdf")
    merge_pdfs(three_pdfs, out, interleave=True)
    assert labels(out)[:3] == ["A-1", "B-1", "C-1"]
    assert labels(out)[3:6] == ["A-2", "B-2", "C-2"]


def test_interleave_with_selection(three_pdfs, tmp_path):
    from core.pdf_operations import merge_pdfs
    out = str(tmp_path / "is.pdf")
    merge_pdfs(three_pdfs, out, interleave=True,
               page_selections=[[0, 1], [2], None])
    assert labels(out)[:3] == ["A-1", "B-3", "C-1"]


def test_progress_is_reported(three_pdfs, tmp_path):
    from core.pdf_operations import merge_pdfs
    seen = []
    merge_pdfs(three_pdfs, str(tmp_path / "p.pdf"),
               progress_callback=lambda c, t: seen.append((c, t)))
    assert seen and seen[-1][0] == seen[-1][1]


# ------------------------------------------------------------------ dialog
@pytest.fixture
def dialog(qapp):
    from ui.merge_dialog import MergeDialog
    d = MergeDialog()
    yield d
    d._stop_threads()
    d.close()


def settle(qapp, d, ms=6000):
    for loader in d._loaders:
        loader.wait(ms)
    for _ in range(120):
        qapp.processEvents()


def test_adding_files_builds_cards(qapp, dialog, three_pdfs):
    assert dialog.add_files(three_pdfs) == 3
    settle(qapp, dialog)
    assert dialog.paths() == three_pdfs
    assert dialog.tray.count() == 3


def test_page_counts_land_on_the_cards(qapp, dialog, three_pdfs):
    dialog.add_files(three_pdfs)
    settle(qapp, dialog)
    from ui.merge_dialog import ROLE_TOTAL
    totals = [dialog.tray.item(i).data(ROLE_TOTAL) for i in range(3)]
    assert totals == [3, 4, 2]


def test_summary_counts_pages(qapp, dialog, three_pdfs):
    dialog.add_files(three_pdfs)
    settle(qapp, dialog)
    assert "9 pages" in dialog.lbl_summary.text()


def test_summary_follows_a_page_selection(qapp, dialog, three_pdfs):
    from ui.merge_dialog import ROLE_PAGES
    dialog.add_files(three_pdfs)
    settle(qapp, dialog)
    dialog.tray.item(1).setData(ROLE_PAGES, [0, 1])   # 2 of beta's 4
    dialog._relabel(dialog.tray.item(1))
    dialog._refresh_summary()
    assert "7 pages" in dialog.lbl_summary.text()
    assert "2 / 4 pages" in dialog.tray.item(1).text()


def test_non_pdf_and_duplicates_are_rejected(qapp, dialog, three_pdfs, tmp_path):
    junk = tmp_path / "note.txt"
    junk.write_text("not a pdf")
    dialog.add_files(three_pdfs)
    assert dialog.add_files([str(junk)]) == 0
    assert dialog.add_files(three_pdfs) == 0
    settle(qapp, dialog)
    assert dialog.tray.count() == 3


def test_move_up_and_down(qapp, dialog, three_pdfs):
    dialog.add_files(three_pdfs)
    settle(qapp, dialog)
    dialog.tray.item(2).setSelected(True)
    dialog.move_selected(-1)
    assert os.path.basename(dialog.paths()[1]) == "gamma.pdf"
    dialog.move_selected(1)
    assert os.path.basename(dialog.paths()[2]) == "gamma.pdf"


def test_move_stops_at_the_edges(qapp, dialog, three_pdfs):
    dialog.add_files(three_pdfs)
    settle(qapp, dialog)
    before = dialog.paths()
    dialog.tray.item(0).setSelected(True)
    dialog.move_selected(-1)
    assert dialog.paths() == before


def test_sort_by_name(qapp, dialog, three_pdfs):
    dialog.add_files(list(reversed(three_pdfs)))
    settle(qapp, dialog)
    dialog.sort_by_name()
    assert [os.path.basename(p) for p in dialog.paths()] == \
        ["alpha.pdf", "beta.pdf", "gamma.pdf"]


def test_output_is_suggested(qapp, dialog, three_pdfs):
    dialog.add_files(three_pdfs)
    settle(qapp, dialog)
    out = dialog.out_path.text()
    assert out.endswith(".pdf")
    assert "merged" in os.path.basename(out)
    assert os.path.dirname(out) == os.path.dirname(three_pdfs[0])


def test_compact_range_formatting():
    from ui.page_picker import compact
    assert compact([0, 1, 2, 5]) == "1-3, 6"
    assert compact([3]) == "4"
    assert compact([]) == ""


def test_merge_end_to_end(qapp, dialog, three_pdfs, tmp_path):
    out = str(tmp_path / "final.pdf")
    dialog.add_files(three_pdfs)
    settle(qapp, dialog)
    dialog.out_path.setText(out)
    dialog.chk_open_after.setChecked(False)
    dialog.merge_files()

    for _ in range(400):
        qapp.processEvents()
        if dialog._worker is None or not dialog._worker.isRunning():
            break
        dialog._worker.wait(20)
    for _ in range(60):
        qapp.processEvents()

    assert os.path.exists(out)
    assert labels(out)[0] == "A-1"
    with fitz.open(out) as doc:
        assert doc.page_count == 9
