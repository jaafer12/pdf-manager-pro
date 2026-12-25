# -*- coding: utf-8 -*-
"""
The program speaks plain English.

About forty of its messages read as if put through a translator: "Open File
PDF", "Merged with Success", "Deleted 3 Page", "No All pages of the document
can be deleted.", "Under Development Partition Feature". They are rewritten,
and these phrases are kept from coming back.

Design & development: Jaafer Sabah
"""
import ast
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BANNED = [
    r"with Success",
    r"File PDF",
    r"No File is open",
    r"Page/Pages",
    r"Coming Soon",
    r"Under Development",
    r"No All pages",
    r"No can ",
    r"No You can",
    r"Images Page",
    r"partition File",
    r"Failed to [A-Z]",          # "Failed to Open", "Failed to Extract"
    r"the File\b",
]


def program_strings():
    """Every string literal in the program's own code, with where it is."""
    found = []
    for folder in ("core", "ui", ""):
        base = os.path.join(ROOT, folder)
        for name in sorted(os.listdir(base)):
            if not name.endswith(".py") or name == "whats_new_history.py":
                continue        # What's New quotes the old messages on purpose
            path = os.path.join(base, name)
            tree = ast.parse(open(path, encoding="utf-8").read())
            docstrings = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                     ast.AsyncFunctionDef)) and node.body:
                    first = node.body[0]
                    if isinstance(first, ast.Expr) and \
                            isinstance(first.value, ast.Constant):
                        docstrings.add(id(first.value))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                        and id(node) not in docstrings:
                    found.append(("%s:%d" % (os.path.join(folder, name),
                                             node.lineno), node.value))
    return found


@pytest.mark.parametrize("phrase", BANNED)
def test_no_translated_phrases(phrase):
    hits = [where for where, text in program_strings()
            if re.search(phrase, text)]
    assert hits == [], "%r is back at %s" % (phrase, ", ".join(hits))


def test_page_counts_say_page_or_pages(qapp, fresh_window, tmp_path,
                                       monkeypatch):
    import fitz
    from PyQt6.QtWidgets import QMessageBox
    path = str(tmp_path / "three.pdf")
    doc = fitz.open()
    for _ in range(3):
        doc.new_page()
    doc.save(path)
    doc.close()
    window = fresh_window
    window.open_file(path)
    for _ in range(100):
        qapp.processEvents()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Yes))
    window.rotate_pages([0], 90)
    assert window.statusbar.currentMessage() == "Turned 1 page by 90°"
    window.rotate_pages([0, 1], 90)
    assert window.statusbar.currentMessage() == "Turned 2 pages by 90°"
    told = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(
        lambda *a, **k: told.append(a[2])))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(
        lambda *a, **k: told.append(a[2])))
    window.delete_pages([0])
    assert told == []
    assert window.statusbar.currentMessage() == "Deleted 1 page"
