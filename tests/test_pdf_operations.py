# -*- coding: utf-8 -*-
"""Core document operations and image conversion."""
import os

import fitz
import pytest


def test_open_reports_page_count(multipage_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(multipage_pdf)
    try:
        assert doc.page_count == 5
    finally:
        doc.close()


def test_delete_pages(multipage_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(multipage_pdf)
    try:
        doc.delete_pages([1, 3])
        assert doc.page_count == 3
        assert doc.is_modified is True
    finally:
        doc.close()


def test_cannot_delete_every_page(multipage_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(multipage_pdf)
    try:
        with pytest.raises(RuntimeError):
            doc.delete_pages([0, 1, 2, 3, 4])
        assert doc.page_count == 5
    finally:
        doc.close()


def test_rotate_pages(multipage_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(multipage_pdf)
    try:
        doc.rotate_pages([0], 90)
        assert doc.doc[0].rotation == 90
        doc.rotate_pages([0], 270)
        assert doc.doc[0].rotation == 0
    finally:
        doc.close()


def test_reorder_pages(multipage_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(multipage_pdf)
    try:
        doc.reorder_pages([4, 3, 2, 1, 0])
        assert "Page number 5" in doc.get_page_text(0)
        assert "Page number 1" in doc.get_page_text(4)
    finally:
        doc.close()


def test_extract_pages(multipage_pdf, tmp_path):
    from core.pdf_operations import PDFDocument
    out = str(tmp_path / "extract.pdf")
    doc = PDFDocument(multipage_pdf)
    try:
        doc.extract_pages([0, 2], out)
    finally:
        doc.close()
    with fitz.open(out) as d:
        assert d.page_count == 2


def test_merge_pdfs(multipage_pdf, sample_pdf, tmp_path):
    from core.pdf_operations import merge_pdfs
    out = str(tmp_path / "merged.pdf")
    merge_pdfs([multipage_pdf, sample_pdf], out)
    with fitz.open(out) as d:
        assert d.page_count == 6


def test_split_each_page(multipage_pdf, tmp_path):
    from core.pdf_operations import split_pdf
    outdir = str(tmp_path / "split")
    files = split_pdf(multipage_pdf, outdir, mode="each")
    assert len(files) == 5
    assert all(os.path.exists(f) for f in files)


def test_images_to_single_pdf(sample_images, tmp_path):
    from core.converter import images_to_single_pdf
    out = str(tmp_path / "images.pdf")
    images_to_single_pdf(sample_images, out)
    with fitz.open(out) as d:
        assert d.page_count == len(sample_images)


def test_duplicate_page_via_intermediate_document(multipage_pdf):
    """PyMuPDF refuses insert_pdf() into the same object; we route via a temp."""
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(multipage_pdf)
    try:
        with pytest.raises(ValueError):
            doc.doc.insert_pdf(doc.doc, from_page=0, to_page=0)

        before = doc.page_count
        tmp = fitz.open()
        tmp.insert_pdf(doc.doc, from_page=0, to_page=0)
        doc.doc.insert_pdf(tmp)
        tmp.close()
        assert doc.page_count == before + 1
    finally:
        doc.close()


def test_parse_page_range():
    from utils import parse_page_range
    assert parse_page_range("1,3,5-7", 10) == [0, 2, 4, 5, 6]
    with pytest.raises(ValueError):
        parse_page_range("40-50", 5)
    with pytest.raises(ValueError):
        parse_page_range("", 5)
