# -*- coding: utf-8 -*-
"""
Password-protected files.

Two faults, both measured on a file locked with a password:

  * Saving it took the password off. Open it, turn a page, press Save, and
    the file on disk opened for anyone after that -- nothing said so.
  * Every tool failed on it even though the password had been typed when it
    was opened: Extract Text, Compress, Split, Watermark, Merge, Convert and
    Protect all read the file again from disk, without the password, and
    stopped with "document closed or encrypted".

The password typed at opening is kept here, in memory only and only while
the file is open, so the tools can open the file with it. And a locked file
is written back locked, with its own password, owner password and
permissions, which the program could not rebuild itself: it may only ever
have been told one of the two passwords.

Keeping the lock has a trap in it. MuPDF writes the file with the key it
worked out from the password, and two things throw that key away: asking
the document whether it needs a password (it tries an empty one), and
writing it out to memory. After either, a save that keeps the lock came out
with every page blank. The first is undone by giving the password again just
before saving; the second cannot be undone, so the search, which needs the
document in memory, takes a copy of the pages instead (see
PDFDocument.snapshot). And every locked save is read back and compared page
by page before it is allowed to count, so a blank file is never left in
place of the work.

Design & development: Jaafer Sabah
"""
import os
from typing import Optional

import fitz

_passwords = {}


class PasswordNeeded(ValueError):
    """A locked file this program has not been given the password for."""


def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def remember(path: str, password: Optional[str]) -> None:
    """The password this file was opened with."""
    if path and password:
        _passwords[_key(path)] = password


def forget(path: str) -> None:
    if path:
        _passwords.pop(_key(path), None)


def password_for(path: str) -> Optional[str]:
    return _passwords.get(_key(path)) if path else None


def open_pdf(path: str):
    """fitz.open, with the password already given for this file."""
    doc = fitz.open(path)
    if doc.needs_pass:
        password = password_for(path)
        if not password or not doc.authenticate(password):
            doc.close()
            raise PasswordNeeded(
                "%s is protected with a password. Open it in PDF Manager "
                "first, with its password." % os.path.basename(path))
    return doc


def lock_of(doc) -> Optional[str]:
    """How the document is locked ("Standard V5 R6 256-bit AES"), or None.

    Read it as soon as the document is open: writing the document out to
    memory forgets it.
    """
    try:
        return (doc.metadata or {}).get("encryption") or None
    except Exception:
        return None


def save(doc, path: str, locked: Optional[str], password: Optional[str],
         **options) -> None:
    """doc.save, keeping the lock on a document that was opened locked."""
    if not locked:
        doc.save(path, **options)
        return
    # Asking needs_pass since the password was given cost the document its
    # key; giving the password again brings it back.
    doc.authenticate(password or "")
    doc.save(path, encryption=fitz.PDF_ENCRYPT_KEEP, **options)
    problem = _check(doc, path, password)
    if problem:
        try:
            os.remove(path)
        except OSError:
            pass    # the error below says what went wrong; this is tidying
        raise RuntimeError("the password could not be kept on the file (%s). "
                           "Nothing was written." % problem)


def _check(doc, path: str, password: Optional[str]) -> Optional[str]:
    """What is wrong with the file just written, or None."""
    try:
        written = fitz.open(path)
    except Exception as e:
        return "it cannot be opened: %s" % e
    try:
        if written.needs_pass and not written.authenticate(password or ""):
            return "its password does not open it"
        if not lock_of(written):
            return "it came out without a password"
        if written.page_count != doc.page_count:
            return "%d pages came out of %d" % (written.page_count,
                                                doc.page_count)
        for i in range(doc.page_count):
            if written[i].read_contents() != doc[i].read_contents():
                return "page %d came out different" % (i + 1)
        return None
    except Exception as e:
        return str(e)
    finally:
        written.close()
