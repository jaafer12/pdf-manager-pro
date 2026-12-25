# -*- coding: utf-8 -*-
"""
One file, one tab.

Opening a document already open used to add a second tab of it. There was a
guard, but it compared raw strings, and Windows hands the same file over under
several spellings: a different case, or the short 8.3 name. Each spelling
slipped past the guard and opened the file again.

Design & development: Jaafer Sabah
"""
import ctypes
import os
import sys

import fitz
import pytest

from utils import canonical_path, same_file


# ------------------------------------------------------------ the comparison
def test_the_same_path_matches_itself(tmp_path):
    path = str(tmp_path / "report.pdf")
    assert same_file(path, path)


def test_case_does_not_make_a_different_file(tmp_path):
    """Windows treats Report.pdf and report.pdf as one file. So must we."""
    path = str(tmp_path / "Report.pdf")
    assert same_file(path, path.lower())
    assert same_file(path, path.upper())


def test_slashes_and_dot_segments_do_not_matter(tmp_path):
    path = str(tmp_path / "report.pdf")
    assert same_file(path, path.replace("\\", "/"))
    assert same_file(path, os.path.join(str(tmp_path), ".", "report.pdf"))


@pytest.mark.skipif(sys.platform != "win32", reason="8.3 names are a Windows thing")
def test_the_short_name_is_the_same_file(tmp_path):
    """The shell passes REPORT~1.PDF for a file saved as Report Draft.pdf."""
    doc = fitz.open()
    doc.new_page()
    long_path = str(tmp_path / "A Report With A Long Name.pdf")
    doc.save(long_path)
    doc.close()

    buffer = ctypes.create_unicode_buffer(600)
    if not ctypes.windll.kernel32.GetShortPathNameW(long_path, buffer, 600):
        pytest.skip("this volume has 8.3 names switched off")
    short_path = buffer.value
    assert short_path != long_path, "no short name was produced to test with"
    assert same_file(long_path, short_path)


def test_two_different_files_stay_different(tmp_path):
    assert not same_file(str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf"))


def test_an_empty_path_matches_nothing(tmp_path):
    assert not same_file("", str(tmp_path / "a.pdf"))
    assert not same_file(str(tmp_path / "a.pdf"), "")
    assert canonical_path("") == ""


def test_a_missing_file_still_canonicalises(tmp_path):
    """It is used before the file is known to exist, so it must not throw."""
    assert canonical_path(str(tmp_path / "not here.pdf"))


# ------------------------------------------------------------------- the tabs
def make_pdf(tmp_path, name="A Report With A Long Name.pdf", pages=3):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 100), "page %d" % (i + 1))
    path = str(tmp_path / name)
    doc.save(path)
    doc.close()
    return path


def settle(qapp, window):
    for _ in range(200):
        qapp.processEvents()
        tab = window._current_tab
        if tab and tab.pdf_doc and tab.thumbnail_view.count() >= tab.pdf_doc.page_count:
            return


def spellings(path):
    """The ways the shell might hand one file over."""
    forms = [("as saved", path),
             ("lower case", path.lower()),
             ("upper case name", os.path.join(os.path.dirname(path),
                                              os.path.basename(path).upper())),
             ("forward slashes", path.replace("\\", "/")),
             ("dot segment", os.path.join(os.path.dirname(path), ".",
                                          os.path.basename(path)))]
    if sys.platform == "win32":
        buffer = ctypes.create_unicode_buffer(600)
        if ctypes.windll.kernel32.GetShortPathNameW(path, buffer, 600):
            forms.append(("short 8.3 name", buffer.value))
    return forms


def test_opening_the_same_file_again_reuses_its_tab(qapp, fresh_window, tmp_path):
    window = fresh_window
    path = make_pdf(tmp_path)

    window.open_file(path)
    settle(qapp, window)
    assert len(window._open_documents()) == 1

    for label, spelling in spellings(path):
        window.open_file(spelling)
        settle(qapp, window)
        assert len(window._open_documents()) == 1, \
            "%s opened a second tab: %s" % (label, spelling)


def test_the_existing_tab_is_brought_forward(qapp, fresh_window, tmp_path):
    window = fresh_window
    first = make_pdf(tmp_path, "first.pdf")
    second = make_pdf(tmp_path, "second.pdf")

    window.open_file(first)
    settle(qapp, window)
    window._add_new_tab()
    window.open_file(second)
    settle(qapp, window)
    assert len(window._open_documents()) == 2

    window.open_file(first.upper())
    settle(qapp, window)
    assert len(window._open_documents()) == 2, "a third tab appeared"
    assert same_file(window.current_file, first), \
        "the tab holding that file was not brought forward"


def test_a_genuinely_different_file_still_opens(qapp, fresh_window, tmp_path):
    """The guard must not become so keen that it blocks real files."""
    window = fresh_window
    window.open_file(make_pdf(tmp_path, "one.pdf"))
    settle(qapp, window)
    window._add_new_tab()
    window.open_file(make_pdf(tmp_path, "two.pdf"))
    settle(qapp, window)
    assert len(window._open_documents()) == 2


def test_the_price_button_counts_it_once(qapp, fresh_window, tmp_path):
    """A duplicate tab used to double the pages, and so the price."""
    window = fresh_window
    path = make_pdf(tmp_path, "priced.pdf", pages=4)
    window.open_file(path)
    settle(qapp, window)
    window.open_file(path.lower())
    settle(qapp, window)
    assert window.total_page_count() == 4
    assert window.price_button_pages.text() == "1 file · 4 pages"


# -------------------------------------------------------------- recent files
def test_the_recent_list_holds_it_once(qapp, fresh_window, tmp_path):
    window = fresh_window
    path = make_pdf(tmp_path, "recent.pdf")

    window._push_recent(path)
    window._push_recent(path.lower())
    window._push_recent(path.upper())

    matches = [p for p in window._recent_files if same_file(p, path)]
    assert len(matches) == 1, "the same file is listed %d times" % len(matches)
