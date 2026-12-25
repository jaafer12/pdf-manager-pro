# -*- coding: utf-8 -*-
"""
Printing on both sides of the paper when the printer cannot do it itself.

Seven of the printers on this machine have a duplex unit and turn the paper
over on their own. Two do not, and for those the job has to be done in two
passes: print one side of every sheet, let the paper be turned over by hand,
then print the other side.

Everything in here is the arithmetic of that. It touches no printer and no
window, so it can be checked on its own.

Design & development: Jaafer Sabah
"""
from typing import List, Optional, Sequence, Tuple


def sheets_of(pages: Sequence[int], per_sheet: int = 1) -> List[List[int]]:
    """The job as pieces of paper: the pages that go on each one."""
    per_sheet = max(1, per_sheet)
    pages = list(pages)
    return [pages[i:i + per_sheet] for i in range(0, len(pages), per_sheet)]


def split_sides(pages: Sequence[int],
                per_sheet: int = 1) -> Tuple[List[int], List[int]]:
    """Which pages go on the front of each sheet, and which on the back.

    Sheet one carries the first page on its front and the second on its back,
    sheet two the third and fourth, and so on. With an odd number of pages the
    last sheet simply has nothing on its back.

        [0, 1, 2, 3, 4]  ->  fronts [0, 2, 4], backs [1, 3]

    It is sheets that are split, not pages, so this stays right when several
    pages are being put on each sheet:

        per_sheet=2, [0..7]  ->  fronts [0, 1, 4, 5], backs [2, 3, 6, 7]
    """
    sheets = sheets_of(pages, per_sheet)
    fronts = [page for sheet in sheets[0::2] for page in sheet]
    backs = [page for sheet in sheets[1::2] for page in sheet]
    return fronts, backs


def sheet_count(pages: Sequence[int], per_sheet: int = 1) -> int:
    """How many pieces of paper the job will use, printed on both sides."""
    return (len(sheets_of(pages, per_sheet)) + 1) // 2


def last_sheet_first(pages: Sequence[int],
                     per_sheet: int = 1) -> List[Optional[int]]:
    """The same sheets of paper, the last one first.

    Reverse pages used to reverse the pages, which is only the same thing with
    one page to a side of a sheet. With two to a sheet it put 7 and 6 on the
    first sheet with 6 on the right; printed on both sides it put page 6 on
    the back of page 7, and left page 1 alone at the end. It is the order of
    the sheets that has to change -- each keeps its own pages, in their own
    order -- with a part-filled sheet made up with blanks so that it still
    goes out as a sheet of its own. per_sheet is the pages on one piece of
    paper: both sides of it, when it is printed on both.
    """
    return backs_in_feed_order(pages, True, per_sheet)


def backs_in_feed_order(backs: Sequence[int], reverse: bool,
                        per_sheet: int = 1,
                        front_sheets: Optional[int] = None) -> List[Optional[int]]:
    """The order the second pass has to be sent in.

    Which order is right depends on the printer, and no program can know it:
    it comes down to whether the paper leaves face up or face down, and which
    way the tray feeds. Most printers want the backs sent in reverse, which is
    the default, and the one control in the turn-over window flips it for
    anyone whose printer disagrees. The answer is then remembered for that
    printer, so it is a question asked once rather than every time.

    It is the sheets that are put back to front. The pages on any one sheet
    keep their order, or a reversed job would come out mirrored as well.

    None stands for a place left blank, and two kinds are needed in reverse:

      * With an odd number of sheets the last one has nothing on its back,
        yet it is the first sheet fed back in. Nothing was sent for it, so
        every back landed one sheet early: page 2 on the back of page 3,
        page 4 on the back of page 5. It now gets a blank sheet of its own
        (front_sheets says how many sheets the first pass printed).
      * With several pages to a sheet, a half-full last sheet moved to the
        front, and since the printer groups pages in fixed runs, the whole
        second pass shifted: 7 and 3 on one sheet, 4 alone on the next. Each
        sheet is now filled out to its full run.
    """
    if not reverse:
        return list(backs)
    per_sheet = max(1, per_sheet)
    sheets = [list(sheet) for sheet in sheets_of(backs, per_sheet)]
    if front_sheets is not None and front_sheets > len(sheets):
        sheets.append([])               # the last sheet's empty back
    return [page for sheet in reversed(sheets)
            for page in sheet + [None] * (per_sheet - len(sheet))]


def describe_pass(sheets: int, copies: int = 1) -> str:
    """What to tell the user is now sitting in the output tray."""
    if copies > 1:
        total = sheets * copies
        return "%d sheets have printed on one side (%d x %d copies)." % (
            total, sheets, copies)
    if sheets == 1:
        return "1 sheet has printed on one side."
    return "%d sheets have printed on one side." % sheets


def printer_turns_paper_itself(name: str,
                               cache: Optional[dict] = None) -> bool:
    """Whether this printer has a duplex unit.

    Asking costs a driver load, and it is inside that load that some drivers
    raise a fault Windows handles rather than Python, so the answer is kept.
    The same reasoning is written out at greater length in
    PaperMixin._paper_sizes_for, which guards the same hazard.
    """
    if not name:
        return False
    if cache is not None and name in cache:
        return cache[name]

    answer = False
    try:
        from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo
        info = QPrinterInfo.printerInfo(name)
        if info is not None and not info.isNull():
            modes = info.supportedDuplexModes()
            answer = any(m != QPrinter.DuplexMode.DuplexNone for m in modes)
    except Exception as e:
        from core import crash_guard
        crash_guard.note("asking whether %r can print both sides" % name, e)

    if cache is not None:
        cache[name] = answer
    return answer
