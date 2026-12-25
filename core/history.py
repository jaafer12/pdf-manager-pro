# -*- coding: utf-8 -*-
"""
Undo/redo built on an operation journal.

The old approach wrote a full copy of the PDF to a temp file before every edit.
On a large document that meant a multi-megabyte write per click and up to ten
copies on disk at once, and redo was impossible.

Here each edit records only what changed — which pages moved, which rotated,
which were removed and the bytes needed to bring them back. Undo replays the
inverse, redo replays the original. Memory use is proportional to the edit, not
to the document.

Design & development: Jaafer Sabah
"""

from typing import List, Optional

import fitz


class Operation:
    """One reversible edit."""

    label = "operation"

    def apply(self, doc: "fitz.Document") -> None:
        raise NotImplementedError

    def revert(self, doc: "fitz.Document") -> None:
        raise NotImplementedError


class ReorderPages(Operation):
    """Page order changed. The inverse order is derived from the forward one.

    This records an order and nothing else, so it can only describe a shuffle:
    every page still there, in a different place. It cannot describe a
    deletion, because a page that is gone from the document cannot be selected
    back into it -- undo would need the bytes, and there are none here.

    It used to be handed short lists all the same, by the Rearrange window
    when pages had been deleted in it. Undoing that raised
    "IndexError: list assignment index out of range" on the line below, or,
    when the page deleted happened to be the last one, silently did nothing
    and left the page gone for good. Deletions are now journalled as
    DeletePages, which does keep the bytes, and a list that is not a
    permutation is refused here rather than failing later at undo.
    """

    label = "reorder pages"

    def __init__(self, new_order: List[int], page_count: int):
        self.new_order = list(new_order)
        self.page_count = page_count
        # Against page_count, not against the length of the list: an order of
        # 0, 1, 2, 3 for a document of five pages is a permutation of itself
        # but a deletion of the fifth page, and that is the case that used to
        # fail in silence.
        if sorted(self.new_order) != list(range(page_count)):
            raise ValueError(
                "a reorder of %d pages must be a permutation of them, not %r"
                % (page_count, self.new_order))

    def apply(self, doc):
        doc.select(self.new_order)

    def revert(self, doc):
        # new_order[i] is the old index now sitting at position i, so the
        # inverse permutation puts every page back where it came from.
        inverse = [0] * len(self.new_order)
        for position, original in enumerate(self.new_order):
            inverse[original] = position
        doc.select(inverse)


class RotatePages(Operation):
    """Rotation is its own inverse once the angle is negated."""

    label = "rotate pages"

    def __init__(self, page_numbers: List[int], angle: int):
        self.page_numbers = list(page_numbers)
        self.angle = angle % 360

    def _turn(self, doc, angle):
        for index in self.page_numbers:
            if 0 <= index < doc.page_count:
                page = doc[index]
                page.set_rotation((page.rotation + angle) % 360)

    def apply(self, doc):
        self._turn(doc, self.angle)

    def revert(self, doc):
        self._turn(doc, -self.angle)


class DeletePages(Operation):
    """Deletion keeps the removed pages as PDF bytes so they can come back."""

    label = "delete pages"

    def __init__(self, page_numbers: List[int]):
        self.page_numbers = sorted(set(page_numbers))
        self._payload: Optional[bytes] = None

    def apply(self, doc):
        if self._payload is None:
            # Capture the pages before they disappear.
            keeper = fitz.open()
            try:
                for index in self.page_numbers:
                    keeper.insert_pdf(doc, from_page=index, to_page=index)
                self._payload = keeper.tobytes()
            finally:
                keeper.close()

        for index in sorted(self.page_numbers, reverse=True):
            doc.delete_page(index)

    def revert(self, doc):
        if not self._payload:
            return
        source = fitz.open("pdf", self._payload)
        try:
            # Re-insert lowest index first so later positions stay correct.
            for slot, index in enumerate(self.page_numbers):
                doc.insert_pdf(source, from_page=slot, to_page=slot,
                               start_at=index)
        finally:
            source.close()


class InsertPages(Operation):
    """Pages added from another document or an image."""

    label = "insert pages"

    def __init__(self, payload: bytes, at_index: int, count: int):
        self.payload = payload
        self.at_index = at_index
        self.count = count

    def apply(self, doc):
        source = fitz.open("pdf", self.payload)
        try:
            doc.insert_pdf(source, start_at=self.at_index)
        finally:
            source.close()

    def revert(self, doc):
        for index in range(self.at_index + self.count - 1, self.at_index - 1, -1):
            if 0 <= index < doc.page_count:
                doc.delete_page(index)


class CombinedEdit(Operation):
    """Several operations that the person doing them thinks of as one.

    A visit to the Rearrange window can delete pages, shuffle what is left and
    turn some of them, and each of those is a different kind of operation. Put
    on the journal separately, they took one press of undo each: undoing a
    visit that had deleted a page and moved another put the moved page back and
    left the deleted one gone, which reads as undo not working.

    Reverting runs backwards, because the later operations were applied to the
    document the earlier ones left behind.
    """

    def __init__(self, operations: List[Operation], label: str = "the changes"):
        self.operations = list(operations)
        self.label = label

    def apply(self, doc):
        for operation in self.operations:
            operation.apply(doc)

    def revert(self, doc):
        for operation in reversed(self.operations):
            operation.revert(doc)


class History:
    """Undo/redo stacks for one document."""

    def __init__(self, limit: int = 50):
        self.limit = limit
        self._undo: List[Operation] = []
        self._redo: List[Operation] = []

    # ------------------------------------------------------------------
    def push(self, operation: Operation, doc, already_applied: bool = False) -> None:
        """Run an operation and record it.

        already_applied is for an operation whose effect is on the document
        before it reaches the journal -- a CombinedEdit built from operations
        that were each applied as they were worked out.
        """
        if not already_applied:
            operation.apply(doc)
        self._undo.append(operation)
        # Any redo branch is invalidated by a fresh edit.
        self._redo.clear()
        while len(self._undo) > self.limit:
            self._undo.pop(0)

    def undo(self, doc) -> Optional[str]:
        if not self._undo:
            return None
        operation = self._undo.pop()
        operation.revert(doc)
        self._redo.append(operation)
        return operation.label

    def redo(self, doc) -> Optional[str]:
        if not self._redo:
            return None
        operation = self._redo.pop()
        operation.apply(doc)
        self._undo.append(operation)
        return operation.label

    # ------------------------------------------------------------------
    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def next_undo_label(self) -> Optional[str]:
        return self._undo[-1].label if self._undo else None

    def next_redo_label(self) -> Optional[str]:
        return self._redo[-1].label if self._redo else None

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()
