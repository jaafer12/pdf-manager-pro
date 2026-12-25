# -*- coding: utf-8 -*-
"""
Every control in the print window, and where it sits.

Construction only, kept apart from print_dialog.py so the dialog's
behaviour can be read without scrolling past all of it.

Every setting is a row -- its name on the left, its answer on the right --
and all of them fit on the window at once. They used to be six sections
under six headings, and how a page was sized and which way up it went were
below the edge, found only by scrolling.

Design & development: Jaafer Sabah
"""

import fitz
import math
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QComboBox, 
    QPushButton, QSpinBox, QCheckBox, QGroupBox, QRadioButton, 
    QLineEdit, QScrollArea, QFrame, QSizePolicy, QButtonGroup,
    QMessageBox, QGraphicsDropShadowEffect, QGridLayout
)
from PyQt6.QtCore import Qt, QSize, pyqtSlot, QRect, QRectF, QThread, pyqtSignal
from ui.print_preview import PrintPreviewMixin
from ui.print_session import PrintSessionMixin
from PyQt6.QtGui import QPixmap, QImage, QIcon, QColor, QFont, QPainter, QPen
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo, QPrintDialog
from PyQt6.QtGui import QPageLayout, QPageSize
from core.printer import PDFPrinter
from utils import parse_page_range, points_to_inches
from ui.print_state import (PAPER_SIZE_CACHE as _PAPER_SIZE_CACHE,
                            SESSION_PRINT_SETTINGS as _SESSION_PRINT_SETTINGS,
                            reset_print_session)


from ui.icons import make_icon
from ui.segments import Segment, SegmentRow
from ui.theme import get_current_theme


class PrintLayoutMixin:
    """Part of PrintDialog. Never instantiated on its own."""

    # The names down the left of the settings all take this much, so every
    # control starts on the same line.
    LABEL_WIDTH = 82
    ROW_HEIGHT = 36
    PANEL_WIDTH = 500

    def _init_ui(self):
        """Build the window: its settings, its sheet, and the bar beneath."""
        self.setWindowTitle('Print Document')
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        from PyQt6.QtWidgets import QApplication
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(1140, screen.width() - 50)
        # Tall enough for every setting at once: nothing below an edge.
        h = min(800, screen.height() - 50)
        self.resize(w, h)
        x = screen.x() + (screen.width() - w) // 2
        y = screen.y() + (screen.height() - h) // 2
        self.move(x, y)

        # Use the shared design system instead of a hard-coded light palette,
        # so this dialog follows the app theme like every other window.
        from ui.styles import get_print_dialog_stylesheet
        self.setStyleSheet(get_print_dialog_stylesheet())

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        content_layout = QHBoxLayout()
        content_layout.setSpacing(0)
        settings_panel = self._build_settings_panel()
        preview_panel = self._build_preview_panel()
        self._build_footer(main_layout, content_layout,
                           settings_panel, preview_panel)

    # ------------------------------------------------------------------
    # Small pieces every section is built from
    # ------------------------------------------------------------------
    def _row(self, layout, title, *controls):
        """A name on the left and what answers it on the right.

        A control given as (widget, stretch) takes that share of the room;
        one given by itself keeps its own width.
        """
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        if title:
            name = QLabel(title)
            name.setObjectName("FieldName")
            name.setFixedWidth(self.LABEL_WIDTH)
            row.addWidget(name)
        else:
            # Empty space, not an empty label: a row whose only control is
            # hidden then takes up no height at all.
            row.addSpacing(self.LABEL_WIDTH + row.spacing())
        for control in controls:
            if isinstance(control, tuple):
                row.addWidget(control[0], control[1])
            else:
                row.addWidget(control)
        layout.addLayout(row)
        return row

    @staticmethod
    def _divider(layout):
        """The line between one group of questions and the next."""
        layout.addSpacing(7)
        line = QFrame()
        line.setObjectName("SettingsRule")
        line.setFixedHeight(1)
        layout.addWidget(line)
        layout.addSpacing(7)

    def _field(self, control, name="FieldCombo"):
        control.setObjectName(name)
        control.setFixedHeight(self.ROW_HEIGHT)
        return control

    def _build_printer_section(self, s_layout):
        """Which printer the job goes to."""
        quiet = get_current_theme()["TEXT_SECONDARY"]

        self.printer_combo = self._field(QComboBox())
        self.printer_combo.setSizePolicy(QSizePolicy.Policy.Expanding,
                                         QSizePolicy.Policy.Fixed)
        # Never squeeze the name into an ellipsis, and let the popup grow wider
        # than the combo so long queue names stay fully readable.
        self.printer_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.printer_combo.setMinimumContentsLength(10)
        self.printer_combo.view().setTextElideMode(Qt.TextElideMode.ElideNone)
        self.printer_combo.setToolTip("Select the printer")
        self._row(s_layout, "Printer", (self.printer_combo, 1))

        # The printer this program starts on, chosen here rather than in
        # Windows. A counter with nine machines had a photo printer as the
        # system default, and every print window opened on a postcard sheet
        # because of it. Changing the Windows default would have changed it
        # for every other program on the machine too.
        self.btn_default_printer = QPushButton()
        self.btn_default_printer.setObjectName("DefaultPrinterButton")
        self.btn_default_printer.setCheckable(True)
        # Named here as well, so the row is not blank during the moment it
        # takes to ask Windows what printers exist.
        self.btn_default_printer.setText("  Make this your default printer")
        self.btn_default_printer.setIcon(
            make_icon("star", get_current_theme()["TEXT_MUTED"], 15))
        self.btn_default_printer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_default_printer.setToolTip(
            "The print window will open on this printer every time.\n"
            "Only this program is affected; Windows keeps its own default.")

        self.btn_prop = QPushButton("  Printer Settings")
        self.btn_prop.setObjectName("QuietButton")
        self.btn_prop.setIcon(make_icon("sliders", quiet, 15))
        self.btn_prop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_prop.setToolTip("Open this printer's own settings dialog")
        for button in (self.btn_default_printer, self.btn_prop):
            button.setFixedHeight(28)
        under = self._row(s_layout, "", self.btn_default_printer)
        under.addStretch()
        under.addWidget(self.btn_prop)

        # Shown while the choices made in Printer Settings are the ones being
        # printed with, with a way back to the printer's own.
        self.note_driver = self._note("DriverNote")
        self.note_driver.setTextFormat(Qt.TextFormat.RichText)
        self._row(s_layout, "", (self.note_driver, 1))

    def _build_paper_section(self, s_layout):
        """The paper size, and the way into the margins."""
        quiet = get_current_theme()["TEXT_SECONDARY"]
        self.combo_paper = self._field(QComboBox())
        self.combo_paper.setSizePolicy(QSizePolicy.Policy.Expanding,
                                       QSizePolicy.Policy.Fixed)
        self.combo_paper.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_paper.setMinimumContentsLength(10)
        self.combo_paper.setToolTip(
            "Paper size. Starts on whatever the printer is set to use.\n"
            "Sizes the printer's driver does not list are shown at the end.")
        self.btn_page_setup = QPushButton("  Page Setup")
        self.btn_page_setup.setIcon(make_icon("settings", quiet, 15))
        self.btn_page_setup.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_page_setup.setToolTip("Paper size, orientation and margins")
        self.btn_page_setup.setFixedHeight(self.ROW_HEIGHT)
        self._row(s_layout, "Paper", (self.combo_paper, 1),
                  self.btn_page_setup)

        # Only speaks when a chosen size turns out to be one the printer
        # cannot take; silent the rest of the time.
        self.note_paper = self._note("ManualDuplexNote")
        self._row(s_layout, "", (self.note_paper, 1))

    @staticmethod
    def _note(name):
        """A line of advice that stays out of sight until it is needed."""
        note = QLabel("")
        note.setObjectName(name)
        note.setWordWrap(True)
        note.setVisible(False)
        return note

    def _build_pages_section(self, s_layout):
        """Which pages of the document to send."""
        self.radio_all = Segment("All pages")
        self.radio_all.setChecked(True)
        # Named with its number, so there is no doubt which page it means.
        self.radio_current = Segment(
            "Current page (%d)" % (getattr(self, "active_page", 0) + 1))
        self.radio_pages = Segment("Range")
        self.radio_pages.setToolTip("Print only the pages typed below")
        # Buttons that share a parent are one choice unless they are grouped.
        # These three and the orientation buttons once shared one, so pressing
        # Landscape unticked "All pages" and pages 2-3 went out as all five.
        # Each SegmentRow keeps a group of its own.
        choice = SegmentRow(self.radio_all, self.radio_current,
                            self.radio_pages)
        self.page_choice_group = choice.group
        self._row(s_layout, "Pages", (choice, 1))

        self.line_pages = self._field(QLineEdit(), "FieldEdit")
        self.line_pages.setPlaceholderText("e.g. 1, 3, 5-12")
        self.line_pages.setEnabled(False)
        # Pressing Range is asking to type one.
        self.radio_pages.clicked.connect(
            lambda _=False: self.line_pages.setFocus())
        self.combo_odd_even = self._field(QComboBox())
        self.combo_odd_even.addItems(
            ["All pages in range", "Odd pages only", "Even pages only"])
        self._row(s_layout, "", (self.line_pages, 1), (self.combo_odd_even, 1))

    def _build_copies_section(self, s_layout):
        """How many, in what colour, and on how many sides."""
        accent = get_current_theme()["PRIMARY_COLOR"]

        # A QSpinBox holds the value; the two buttons beside it are its arrows.
        self.spin_copies = QSpinBox()
        self.spin_copies.setObjectName("StepValue")
        self.spin_copies.setRange(1, 999)
        self.spin_copies.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin_copies.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_copies.setFixedSize(64, self.ROW_HEIGHT)

        def step(glyph, name, tip, slot):
            button = QPushButton()
            button.setObjectName(name)
            button.setIcon(make_icon(glyph, accent, 15))
            button.setFixedSize(42, self.ROW_HEIGHT)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            return button

        self.btn_copies_less = step("minus", "StepLeft", "One fewer copy",
                                    self.spin_copies.stepDown)
        self.btn_copies_more = step("plus", "StepRight", "One more copy",
                                    self.spin_copies.stepUp)
        self.chk_collate = QCheckBox("Collate")
        self.chk_collate.setChecked(True)
        self.chk_collate.setToolTip(
            "Print each copy as a complete document (1, 2, 3 - 1, 2, 3) "
            "rather than all of page one, then all of page two." + chr(10) +
            "On for every printer unless you turn it off here.")
        copies = self._row(s_layout, "Copies")
        joined = QHBoxLayout()
        joined.setSpacing(0)
        for part in (self.btn_copies_less, self.spin_copies,
                     self.btn_copies_more):
            joined.addWidget(part)
        copies.addLayout(joined)
        copies.addSpacing(12)
        copies.addWidget(self.chk_collate)
        copies.addStretch()

        # Colour or not decides the price, so it is asked outright rather than
        # left as one tick among four.
        self.btn_colour = Segment("Full color")
        self.btn_colour.setChecked(True)
        self.chk_grayscale = Segment("Black && white")
        self.chk_grayscale.setToolTip("Send the job in shades of gray")
        self.chk_grayscale.set_partner(self.btn_colour)
        self._row(s_layout, "Color",
                  (SegmentRow(self.btn_colour, self.chk_grayscale), 1))

        # The binding edge only appears once both sides have been asked for,
        # because until then it means nothing.
        self.btn_one_side = Segment("One side")
        self.btn_one_side.setChecked(True)
        self.btn_both_sides = Segment("Both sides", fill="BOTH_SIDES")
        sides = SegmentRow(self.btn_one_side, self.btn_both_sides)
        self.sides_group = sides.group
        self._row(s_layout, "Sides", (sides, 1))

        self.sides_extra = QWidget()
        extra = QVBoxLayout(self.sides_extra)
        extra.setContentsMargins(self.LABEL_WIDTH + 8, 0, 0, 0)
        extra.setSpacing(6)
        self.btn_long_edge = Segment("Long edge")
        self.btn_long_edge.setChecked(True)
        self.btn_short_edge = Segment("Short edge")
        edges = SegmentRow(self.btn_long_edge, self.btn_short_edge)
        self.edge_group = edges.group
        extra.addWidget(edges)
        self.lbl_sides_hint = QLabel("")
        self.lbl_sides_hint.setObjectName("FieldHint")
        self.lbl_sides_hint.setWordWrap(True)
        extra.addWidget(self.lbl_sides_hint)

        # Shown only for a printer with no duplex unit, where "both sides"
        # means two passes and a pause to turn the paper over.
        self.note_manual_duplex = self._note("ManualDuplexNote")
        self.note_manual_duplex.setText(
            "This printer has no duplex unit, so it will print one side, then "
            "show you how to put the paper back for the other.")
        extra.addWidget(self.note_manual_duplex)
        self.sides_extra.setVisible(False)
        s_layout.addWidget(self.sides_extra)

        # Where the answer actually lives. The window shows two pairs of
        # buttons; the rest of the program -- what is saved between documents,
        # the job log, the driver's own settings sheet -- has always read one
        # value from here, and still does. It is never shown.
        self.combo_duplex = QComboBox()
        self.combo_duplex.setVisible(False)
        self.combo_duplex.addItems([
            "Print One Sided",
            "Both Sides (Flip on Long Edge)",
            "Both Sides (Flip on Short Edge)"
        ])

    def _build_sizing_section(self, s_layout):
        """How a page is fitted onto a sheet, or several onto one."""
        self.btn_size_tab = Segment("Size")
        self.btn_size_tab.setChecked(True)
        self.btn_size_tab.setToolTip("One page on each sheet")
        self.btn_multi_tab = Segment("Multiple")
        self.btn_multi_tab.setToolTip("Several pages on each sheet")
        self._row(s_layout, "Layout",
                  (SegmentRow(self.btn_size_tab, self.btn_multi_tab), 1))

        # -- how one page is scaled onto the sheet --
        self.size_widget = QWidget()
        size = QVBoxLayout(self.size_widget)
        size.setContentsMargins(0, 0, 0, 0)
        size.setSpacing(8)
        self.radio_fit = Segment("Fit")
        self.radio_fit.setChecked(True)
        self.radio_fit.setToolTip("Fill the sheet with the page")
        self.radio_actual = Segment("Actual size")
        self.radio_shrink = Segment("Shrink")
        self.radio_shrink.setToolTip("Make smaller only the pages that are "
                                     "bigger than the sheet")
        self.radio_custom = Segment("Custom")
        self.radio_custom.setToolTip("A percentage of the page's own size")
        scale = SegmentRow(self.radio_fit, self.radio_actual,
                           self.radio_shrink, self.radio_custom)
        self.scale_choice_group = scale.group
        self._row(size, "", (scale, 1))

        self.spin_scale = self._field(QSpinBox(), "FieldSpin")
        self.spin_scale.setRange(1, 400)
        self.spin_scale.setValue(100)
        self.spin_scale.setSuffix(" %")
        self.spin_scale.setEnabled(False)
        self.spin_scale.setFixedWidth(110)
        self.custom_row = QWidget()
        custom = QVBoxLayout(self.custom_row)
        custom.setContentsMargins(0, 0, 0, 0)
        hint = QLabel("of the page's own size")
        hint.setObjectName("FieldHint")
        self._row(custom, "", self.spin_scale, (hint, 1))
        self.custom_row.setVisible(False)
        self.radio_custom.toggled.connect(self.custom_row.setVisible)
        size.addWidget(self.custom_row)

        # -- several pages on one sheet --
        self.multi_widget = QWidget()
        multi = QVBoxLayout(self.multi_widget)
        multi.setContentsMargins(0, 0, 0, 0)
        multi.setSpacing(8)
        self.combo_pps = self._field(QComboBox())
        self.combo_pps.addItems(["2", "4", "6", "9", "16"])
        self.combo_pps.setFixedWidth(76)
        self.combo_direction = self._field(QComboBox())
        self.combo_direction.addItems(["Horizontal", "Vertical"])
        # Down the first column, then the next: the order asked for.
        self.combo_direction.setCurrentText("Vertical")
        order = QLabel("Page order")
        order.setObjectName("FieldName")
        per_sheet = QLabel("per sheet")
        per_sheet.setObjectName("FieldName")
        self._row(multi, "", self.combo_pps, per_sheet, order,
                  (self.combo_direction, 1)).insertSpacing(3, 14)
        self.chk_page_border = QCheckBox("Print page border")
        self.chk_page_border.setChecked(True)
        self._row(multi, "", (self.chk_page_border, 1))
        self.multi_widget.hide()

        s_layout.addWidget(self.size_widget)
        s_layout.addWidget(self.multi_widget)

    def _build_orientation_section(self, s_layout):
        """Which way up."""
        self.radio_auto_orient = Segment("Auto")
        self.radio_auto_orient.setChecked(True)
        self.radio_auto_orient.setToolTip("Turn the sheet to suit the page")
        self.radio_portrait = Segment("Portrait")
        self.radio_landscape = Segment("Landscape")
        turn = SegmentRow(self.radio_auto_orient, self.radio_portrait,
                          self.radio_landscape)
        self.orientation_group = turn.group
        self._row(s_layout, "Orientation", (turn, 1))

    def _build_extras_section(self, s_layout):
        """The two switches most jobs never need."""
        self.chk_reverse = QCheckBox("Reverse pages")
        self.chk_reverse.setToolTip(
            "Print from the last page to the first, for printers that stack "
            "face up and leave the job in the wrong order.")

        # Named for what it is for. Deliberately never remembered: it is a
        # one-off aid, so every print window opens with it off.
        self.chk_first_mark = QCheckBox("Mark the first sheet")
        self.chk_first_mark.setChecked(False)
        self.chk_first_mark.setToolTip(
            "Prints a small red 1 at the top of the first sheet only, so this "
            "file can be found in a stack and stapled." + chr(10) +
            "Nothing is covered up: the page is moved down to make room." +
            chr(10) + "Always starts off.")
        self._row(s_layout, "More", (self.chk_reverse, 1),
                  (self.chk_first_mark, 1))
        s_layout.addStretch()

        self.spin_copies.valueChanged.connect(self._sync_collate_enabled)
        self._sync_collate_enabled(self.spin_copies.value())
        self.chk_first_mark.toggled.connect(lambda _=False: self.update_preview())
        self.chk_reverse.toggled.connect(lambda _=False: self._update_pages())
        # The sentence beside Print repeats these two, so it moves with them.
        self.spin_copies.valueChanged.connect(
            lambda _=0: self._update_job_summary())
        self.chk_grayscale.toggled.connect(
            lambda _=False: self._update_job_summary())

    # ------------------------------------------------------------------
    # The two halves of the window
    # ------------------------------------------------------------------
    def _build_settings_panel(self):
        """Every question the job has, on one page and in one column."""
        settings_panel = QWidget()
        settings_panel.setObjectName("settingsPanel")
        settings_panel.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True)
        settings_panel.setFixedWidth(self.PANEL_WIDTH)
        settings_layout = QVBoxLayout(settings_panel)
        settings_layout.setContentsMargins(20, 14, 6, 8)

        # Everything fits at the window's usual height. The scroll area is for
        # small screens, and for a job that opens every optional row at once.
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_content.setObjectName("scrollContent")
        s_layout = QVBoxLayout(scroll_content)
        s_layout.setContentsMargins(0, 2, 14, 2)
        s_layout.setSpacing(10)
        # Which pages come straight after the paper: it is the question asked
        # on almost every job.
        self._build_printer_section(s_layout)
        self._build_paper_section(s_layout)
        self._divider(s_layout)
        self._build_pages_section(s_layout)
        self._build_copies_section(s_layout)
        self._divider(s_layout)
        self._build_sizing_section(s_layout)
        self._build_orientation_section(s_layout)
        self._divider(s_layout)
        self._build_extras_section(s_layout)

        scroll_area.setWidget(scroll_content)
        settings_layout.addWidget(scroll_area)

        # Scrolling down this panel must not change the paper size, the subset
        # or the copy count on the way past. The wheel scrolls; clicking picks.
        from ui.no_wheel import protect
        self._wheel_guard = protect(scroll_content, scroll_area)
        # The duplex value is no longer a control on the panel, so walking the
        # panel does not reach it. Guard it anyway: it is still a combo box,
        # and the rule is that no print setting changes under the wheel.
        self.combo_duplex.installEventFilter(self._wheel_guard)

        return settings_panel

    def _build_preview_panel(self):
        """The sheet on the right: what it is, the sheet, and which one."""
        quiet = get_current_theme()["TEXT_SECONDARY"]
        faint = get_current_theme()["BORDER_STRONG"]
        preview_panel = QWidget()
        preview_panel.setObjectName("previewPanel")
        preview_panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(20, 14, 20, 14)
        preview_layout.setSpacing(8)

        def small_button(glyph, tip, slot):
            button = QPushButton()
            button.setObjectName("navBtn")
            button.setFixedSize(32, 32)
            icon = QIcon(make_icon(glyph, quiet, 17))
            # Qt's own idea of a disabled icon hardly differs in the dark.
            icon.addPixmap(make_icon(glyph, faint, 17).pixmap(QSize(17, 17)),
                           QIcon.Mode.Disabled)
            button.setIcon(icon)
            button.setIconSize(QSize(17, 17))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            return button

        # -- above the sheet: what it is, and how large it is drawn --
        info_row = QHBoxLayout()
        info_row.setSpacing(2)
        self.lbl_doc_size = QLabel("")
        self.lbl_doc_size.setObjectName("PaperCaption")
        info_row.addWidget(self.lbl_doc_size)
        info_row.addStretch()
        self.btn_zoom_out = small_button("zoom_out", "Show the sheet smaller",
                                         lambda: self._step_preview_zoom(-10))
        self.lbl_zoom = QLabel("100%")
        self.lbl_zoom.setObjectName("PreviewNumber")
        self.lbl_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_zoom.setFixedWidth(48)
        self.lbl_zoom.setToolTip("How large the sheet is drawn here. "
                                 "It has no effect on what is printed.")
        self.btn_zoom_in = small_button("zoom_in", "Show the sheet larger",
                                        lambda: self._step_preview_zoom(10))
        self.btn_fit_preview = small_button(
            "expand", "Fit the sheet to the window", self._fit_preview)
        info_row.addWidget(self.btn_zoom_out)
        info_row.addWidget(self.lbl_zoom)
        info_row.addWidget(self.btn_zoom_in)
        info_row.addWidget(self.btn_fit_preview)
        preview_layout.addLayout(info_row)

        # -- the sheet itself --
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("previewScroll")
        self.preview_scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("previewContainer")
        c_layout = QVBoxLayout(container)
        c_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_preview = QLabel()
        self.lbl_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_preview.setObjectName("previewSheet")
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(28)
        shadow.setXOffset(0)
        shadow.setYOffset(6)
        shadow.setColor(QColor(0, 0, 0, 45))
        self.lbl_preview.setGraphicsEffect(shadow)
        c_layout.addWidget(self.lbl_preview)
        self.preview_scroll.setWidget(container)
        preview_layout.addWidget(self.preview_scroll, 1)

        # -- beneath it: which sheet --
        nav_layout = QHBoxLayout()
        nav_layout.setSpacing(2)
        self.btn_first = small_button("first", "First sheet", self._first_sheet)
        self.btn_prev = small_button("chevron_left", "Previous sheet",
                                     self._prev_page)
        self.lbl_page_count = QLabel("Sheet 1 / 1")
        self.lbl_page_count.setObjectName("PreviewNumber")
        self.lbl_page_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_page_count.setMinimumWidth(110)
        self.btn_next = small_button("chevron", "Next sheet", self._next_page)
        self.btn_last = small_button("last", "Last sheet", self._last_sheet)
        nav_layout.addStretch()
        for part in (self.btn_first, self.btn_prev, self.lbl_page_count,
                     self.btn_next, self.btn_last):
            nav_layout.addWidget(part)
        nav_layout.addStretch()
        preview_layout.addLayout(nav_layout)
        return preview_panel

    def _build_footer(self, main_layout, content_layout,
                      settings_panel, preview_panel):
        """The two halves side by side, and the bar with Print beneath them."""
        content_layout.addWidget(settings_panel)
        content_layout.addWidget(preview_panel, 1)
        main_layout.addLayout(content_layout, 1)

        footer = QWidget()
        footer.setObjectName("printFooter")
        footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bottom_layout = QHBoxLayout(footer)
        bottom_layout.setContentsMargins(8, 12, 20, 12)
        bottom_layout.setSpacing(10)

        # A plain sentence saying what is about to happen. A job that puts nine
        # pages on a sheet looks like any other job until it is on the paper,
        # and the preview alone was not enough to notice it.
        self.lbl_job_summary = QLabel("")
        self.lbl_job_summary.setObjectName("JobSummary")
        bottom_layout.addWidget(self.lbl_job_summary)
        bottom_layout.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setFixedSize(100, 42)
        self.btn_print = QPushButton()        # _name_print_button says what
        self.btn_print.setObjectName("printBtn")
        self.btn_print.setIcon(make_icon("print", "#FFFFFF", 19))
        self.btn_print.setIconSize(QSize(19, 19))
        self.btn_print.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_print.setFixedSize(190, 42)
        bottom_layout.addWidget(self.btn_cancel)
        bottom_layout.addWidget(self.btn_print)
        main_layout.addWidget(footer)
