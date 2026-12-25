# -*- coding: utf-8 -*-
"""
The print window and the printer's own settings.

Two ways a person changes a printer's settings, and the window ignored both:

  * Printer Settings, the driver's own sheet opened from this window. Only
    copies, colour, orientation and sides were read back from it. The paper
    size chosen there was read and dropped, and everything else -- paper
    type, quality, tray, the driver's own options -- never reached the job.
    Now the whole of it is used for the job (core.printer_settings.adopt),
    and the paper box, copies, colour and sides follow what was chosen.

  * The printer's Printing Preferences in Windows. The window opened on its
    own defaults (colour, one side) and on the paper it remembered from last
    time, and forced them on the job, so a change made in Windows only showed
    when the window happened to agree with it. Now it opens on what the
    preferences say, and a paper remembered from before gives way when the
    preferences have changed since.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import QSizeF
from PyQt6.QtGui import QPageSize
from PyQt6.QtWidgets import QMessageBox

from core import printer_settings, win_paper
from core.printer import PDFPrinter
from ui.print_state import SESSION_PRINT_SETTINGS as _SESSION_PRINT_SETTINGS

_DUPLEX_INDEX = {"none": 0, "long": 1, "short": 2}
_DUPLEX_NAME = {index: name for name, index in _DUPLEX_INDEX.items()}


class PrintDriverMixin:
    # The DEVMODE chosen in Printer Settings for the printer now selected,
    # or None while the printer's own preferences are in force.
    _driver_devmode = None

    # ------------------------------------------------------------ reading
    def _printer_prefs(self, name):
        """The printer's saved preferences, read once per window."""
        seen = self.__dict__.setdefault("_prefs_seen", {})
        if name not in seen:
            seen[name] = printer_settings.read_devmode(name)
        return seen[name]

    def _prefs_paper_code(self, name):
        """The Windows paper number the preferences are set to, or None."""
        return printer_settings.describe(self._printer_prefs(name)).get("paper_size")

    def _prefs_paper_index(self, name, supported):
        """Where the preferences' paper sits in the printer's own list."""
        code = self._prefs_paper_code(name)
        if not code:
            return None
        for i, size in enumerate(supported):
            if size.windowsId() == code:
                return i
        return None

    def _prefs_changed_since(self, name, recorded):
        """True when the printer's preferences are not what they were."""
        if not recorded:
            return False
        now = printer_settings.fingerprint(self._printer_prefs(name))
        return bool(now) and now != recorded

    # --------------------------------------------- following the preferences
    def _defaults_from_printer(self, name=None):
        """Colour and sides as the printer's preferences have them."""
        name = name or self.printer_combo.currentText()
        prefs = printer_settings.describe(self._printer_prefs(name))
        if not prefs:
            return
        for widget in (self.chk_grayscale, self.combo_duplex):
            widget.blockSignals(True)
        try:
            if "grayscale" in prefs:
                self.chk_grayscale.setChecked(bool(prefs["grayscale"]))
            if "duplex" in prefs:
                self.combo_duplex.setCurrentIndex(
                    _DUPLEX_INDEX.get(prefs["duplex"], 0))
        finally:
            for widget in (self.chk_grayscale, self.combo_duplex):
                widget.blockSignals(False)
        self._sides_restored()

    # -------------------------------------------------------------- the tray
    def _tray_for_paper(self):
        """The tray to ask for with the paper chosen, or None to leave it.

        A printer's preferences can name a tray as well as a paper: both HP
        PageWides here are set to A4 from Tray 2. Choosing A5 changed the
        paper and left the tray, so the printer was told, in so many words,
        "A5, from Tray 2" -- and pulled A4, or stopped and asked for paper.
        A paper other than the one the preferences are for is now taken from
        whichever tray holds it. A tray picked by hand in Printer Settings
        is kept, and so is the usual tray for the usual paper.
        """
        name = self.printer_combo.currentText()
        prefs = printer_settings.describe(self._printer_prefs(name))
        usual, tray = prefs.get("paper_size"), prefs.get("tray")
        if not usual or not tray or tray in (win_paper.TRAY_AUTO,
                                             win_paper.TRAY_BY_PAPER):
            return None
        if self._driver_devmode:
            picked = printer_settings.describe(self._driver_devmode).get("tray")
            if picked and picked != tray:
                return None
        try:
            paper = self.printer.pageLayout().pageSize().windowsId()
        except Exception:
            return None
        if not paper or paper == usual:
            return None
        return win_paper.automatic_tray(name, paper)

    def _use_the_right_tray(self):
        """Put the tray on the printer that is about to print."""
        tray = self._tray_for_paper()
        if tray is not None:
            from PyQt6.QtPrintSupport import QPrinter
            source = QPrinter.PaperSource
            self.printer.setPaperSource(
                source.Auto if tray == win_paper.TRAY_AUTO
                else source.FormSource)
            self._tray_changed = True
        elif getattr(self, "_tray_changed", False):
            # An earlier attempt in this window asked for another tray; the
            # printer is opened afresh to have its own one back.
            self._tray_changed = False
            name = self.printer_combo.currentText()
            size = self.printer.pageLayout().pageSize()
            if self._driver_devmode:
                printer_settings.adopt(self.printer, name, self._driver_devmode)
            else:
                printer_settings.forget(self.printer, name)
            PDFPrinter.set_paper(self.printer, size)
        return tray

    # --------------------------------------------------- the driver's sheet
    def _choices_for_driver(self):
        """This window's choices, for the sheet to open on."""
        size = None
        sizes = getattr(self, "_paper_sizes", None) or []
        index = self.combo_paper.currentIndex()
        if 0 <= index < len(sizes):
            size = sizes[index]
        else:
            try:
                size = self.printer.pageLayout().pageSize()
            except Exception:
                size = None
        landscape = None
        if self.radio_landscape.isChecked():
            landscape = True
        elif self.radio_portrait.isChecked():
            landscape = False
        return {
            "paper_size": size.windowsId() if size is not None else None,
            "landscape": landscape,
            "copies": self.spin_copies.value(),
            "duplex": _DUPLEX_NAME.get(self.combo_duplex.currentIndex(), "none"),
            "grayscale": self.chk_grayscale.isChecked(),
        }

    def _open_prop(self):
        """Open the selected printer's own settings sheet, not a generic dialog."""
        name = self.printer_combo.currentText()
        if not name:
            QMessageBox.information(self, "Printer Settings", "Select a printer first.")
            return

        if self.printer.printerName() != name:
            self.printer.setPrinterName(name)

        if printer_settings.is_supported():
            try:
                base = self._driver_devmode or self._printer_prefs(name)
                seed = (printer_settings.with_choices(base, **self._choices_for_driver())
                        if base else None)
                self._sheet_opened_on = printer_settings.describe(seed)
                chosen = printer_settings.edit(name, int(self.window().winId()), seed)
            except Exception as e:
                from core import crash_guard
                crash_guard.note("opening the settings of %r" % name, e)
                chosen = None

            if isinstance(chosen, (bytes, bytearray)):
                self._use_driver_settings(name, bytes(chosen))
                return
            if chosen is False:
                return  # user cancelled the driver sheet; do not fall back

        # Fallback for non-Windows or a driver without a property sheet.
        from PyQt6.QtPrintSupport import QPrintDialog
        from PyQt6.QtWidgets import QDialog
        dialog = QPrintDialog(self.printer, self)
        dialog.setOption(QPrintDialog.PrintDialogOption.PrintToFile, False)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name = self.printer.printerName()
            if self.printer_combo.currentText() != new_name:
                idx = self.printer_combo.findText(new_name)
                if idx >= 0:
                    self.printer_combo.setCurrentIndex(idx)
                else:
                    self.printer_combo.addItem(new_name)
                    self.printer_combo.setCurrentText(new_name)

    def _use_driver_settings(self, name, devmode):
        """Print with what the sheet returned, and show it in the window."""
        self._driver_devmode = devmode
        passed_on = printer_settings.adopt(self.printer, name, devmode)
        chosen = printer_settings.describe(devmode)
        # The sheet always answers upright or sideways, asked or not. Taken as
        # a choice, one visit to it -- for the paper, the tray, the quality --
        # turned Auto off here, and it stayed off for the next documents: a
        # sideways page then printed at half its size on an upright sheet.
        if chosen.get("landscape") == \
                getattr(self, "_sheet_opened_on", {}).get("landscape"):
            chosen.pop("landscape", None)
        self._apply_printer_settings(chosen)
        self._show_driver_note(passed_on)

    def _apply_printer_settings(self, chosen):
        """Push what the driver dialog returned into the printer and the UI."""
        if "copies" in chosen:
            self.spin_copies.setValue(max(1, min(999, chosen["copies"])))
        # "collate" deliberately not taken from the driver: some printers
        # report it off by default, which would silently undo the setting.
        self._sync_collate_enabled()

        if "grayscale" in chosen:
            self.chk_grayscale.setChecked(bool(chosen["grayscale"]))

        if "landscape" in chosen:
            if chosen["landscape"]:
                self.radio_landscape.setChecked(True)
            else:
                self.radio_portrait.setChecked(True)

        duplex = chosen.get("duplex")
        if duplex in _DUPLEX_INDEX:
            self.combo_duplex.setCurrentIndex(_DUPLEX_INDEX[duplex])

        # The paper chosen in the sheet. It was read and then dropped, so the
        # box and the preview kept the old sheet and the job printed on it.
        index = self._paper_index_for(chosen)
        if index is not None and index != self.combo_paper.currentIndex():
            self.combo_paper.setCurrentIndex(index)
        else:
            # Opening the printer again puts back the sheet it had before;
            # the one in the box is the one meant.
            self._apply_paper_size(self.combo_paper.currentIndex())

        self.update_preview()
        self._update_job_summary()

    def _paper_index_for(self, chosen):
        """Where the driver's paper sits in the box, if it is there."""
        sizes = getattr(self, "_paper_sizes", None) or []
        code = chosen.get("paper_size")
        if code:
            for i, size in enumerate(sizes):
                if size.windowsId() == code:
                    return i
            known = QPageSize.id(code)
            if known != QPageSize.PageSizeId.Custom:
                index = self._index_of_paper(QPageSize(known))
                if index is not None:
                    return index
        mm = chosen.get("paper_mm")
        if mm:
            return self._index_of_paper(
                QPageSize(QSizeF(*mm), QPageSize.Unit.Millimeter, "driver"))
        return None

    def _show_driver_note(self, passed_on):
        """Say, while it is so, that the sheet's choices are being used."""
        note = getattr(self, "note_driver", None)
        if note is None:
            return
        if passed_on is None:
            note.setVisible(False)
            return
        if passed_on:
            text = ("Printing with the choices made in Printer Settings.  "
                    "<a href='reset'>Use the printer's own settings</a>")
        else:
            text = ("Paper, copies, colour and sides from Printer Settings are "
                    "used; its other choices could not be passed to this "
                    "printer.  <a href='reset'>Undo</a>")
        note.setText(text)
        note.setVisible(True)

    def _forget_driver_settings(self, _link=None):
        """Back to the printer's own preferences for this job."""
        name = self.printer_combo.currentText()
        self._driver_devmode = None
        printer_settings.forget(self.printer, name)
        self._apply_paper_size(self.combo_paper.currentIndex())
        self._show_driver_note(None)
        self.update_preview()

    def _readopt_driver_settings(self):
        """The sheet's choices, again, after the printer was opened afresh."""
        name = self.printer_combo.currentText()
        if self._driver_devmode and name:
            passed_on = printer_settings.adopt(self.printer, name,
                                               self._driver_devmode)
            self._apply_paper_size(self.combo_paper.currentIndex())
            self._show_driver_note(passed_on)
        else:
            self._show_driver_note(None)

    def _session_driver_state(self):
        """What the session keeps of this: the sheet's choices and the
        preferences they were made against."""
        name = self.printer_combo.currentText()
        return {
            "driver": self._driver_devmode,
            "prefs": printer_settings.fingerprint(self._printer_prefs(name)),
        }

    def _restore_driver_state(self):
        """Take the sheet's choices back from the session, if they still fit."""
        self._driver_devmode = _SESSION_PRINT_SETTINGS.get("driver")
        self._readopt_driver_settings()
