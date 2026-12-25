# -*- coding: utf-8 -*-
"""
The copy of a file as it was before this program first saved over it.

It used to be written next to the file itself, as "name.pdf.bak": a second
full copy in the user's own folder (57.7 MB beside a 57.7 MB scan), made
again on the first save of every session, and one that Windows would not
open with a double click. Nothing said it was there or what it was for.

It now goes into the program's own folder, as an ordinary PDF named after
the file and the moment it was kept -- "report (before 2026-09-29 14.03.07).pdf"
-- which File > Open Backups Folder shows. The newest fifty are kept.

Design & development: Jaafer Sabah
"""
import glob
import os
import shutil
import time

KEEP = 50


def folder() -> str:
    from core import app_settings
    return os.path.join(app_settings.data_folder(), "Backups")


def keep_copy(source: str) -> str:
    """Copy `source` into the backups folder; the copy's path."""
    from utils import get_unique_filepath
    target_folder = folder()
    os.makedirs(target_folder, exist_ok=True)
    stem = os.path.splitext(os.path.basename(source))[0]
    stamp = time.strftime("%Y-%m-%d %H.%M.%S")
    target = get_unique_filepath(
        os.path.join(target_folder, "%s (before %s).pdf" % (stem, stamp)))
    # copyfile, not copy2: the copy's own time is when it was kept, which is
    # what the oldest-first clearing below goes by.
    shutil.copyfile(source, target)
    prune()
    return target


def all_copies():
    """Every kept copy, newest first."""
    copies = glob.glob(os.path.join(folder(), "*.pdf"))
    return sorted(copies, key=os.path.getmtime, reverse=True)


def prune(keep: int = KEEP) -> None:
    for old in all_copies()[keep:]:
        try:
            os.remove(old)
        except OSError:
            pass    # open somewhere; it goes next time
