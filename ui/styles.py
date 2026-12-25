# -*- coding: utf-8 -*-
"""
The stylesheet for the main window, its sidebar and its home screen.

The palette is in theme.py and the dialog stylesheets are in
styles_dialogs.py. Both are re-exported here, so every call that
said styles.something still works.

Design & development: Jaafer Sabah
"""

from ui.theme import (LIGHT_THEME, DARK_THEME, THEME_MODES,
                      get_current_theme, is_dark, system_prefers_dark,
                      get_theme_mode, set_theme_mode, load_saved_theme,
                      toggle_theme)
from ui.styles_dialogs import (
    get_shell_stylesheet, get_whats_new_stylesheet,
    get_print_dialog_stylesheet, get_price_dialog_stylesheet,
    get_convert_dialog_stylesheet, get_merge_dialog_stylesheet,
    get_search_bar_stylesheet, get_thumbnail_stylesheet,
    get_drop_zone_stylesheet, get_drop_zone_active_stylesheet,
    get_tool_dialog_stylesheet,
)


def _marks(t) -> str:
    """The arrow on drop-down lists, the tick and the dot. See icons.mark_file."""
    from ui.icons import mark_file
    arrow = mark_file("arrow", t['TEXT_SECONDARY'])
    arrow_off = mark_file("arrow", t['TEXT_MUTED'])
    up = mark_file("up", t['TEXT_SECONDARY'])
    tick = mark_file("tick", "#FFFFFF")
    dot = mark_file("dot", "#FFFFFF")
    rules = []
    if arrow:
        rules.append('QComboBox::down-arrow {{ image: url("%s"); '
                     'width: 12px; height: 12px; }}' % arrow)
    if arrow_off:
        rules.append('QComboBox::down-arrow:disabled {{ image: url("%s"); }}'
                     % arrow_off)
    # A styled number box loses the arrows Windows draws and is given a pair
    # of raised grey ones from another age. Without the drawings, it keeps them.
    if arrow and up:
        rules.append(
            'QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ '
            'subcontrol-origin: border; width: 22px; border: none; '
            'background: transparent; }} '
            'QAbstractSpinBox::up-button {{ subcontrol-position: top right; '
            'margin-top: 3px; }} '
            'QAbstractSpinBox::down-button {{ '
            'subcontrol-position: bottom right; margin-bottom: 3px; }} '
            'QAbstractSpinBox::up-arrow {{ image: url("%s"); '
            'width: 10px; height: 10px; }} '
            'QAbstractSpinBox::down-arrow {{ image: url("%s"); '
            'width: 10px; height: 10px; }}' % (up, arrow))
    if tick:
        rules.append('QCheckBox::indicator:checked {{ image: url("%s"); }}'
                     % tick)
    if dot:
        rules.append('QRadioButton::indicator:checked {{ image: url("%s"); }}'
                     % dot)
    return "\n    ".join(rules).replace("{{", "{").replace("}}", "}")


# --------------------------------------------------------------------------
# Main application stylesheet
# --------------------------------------------------------------------------
def get_main_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QWidget {{
        color: {t['TEXT_PRIMARY']};
        font-family: 'Segoe UI', 'Tahoma', Arial, sans-serif;
        font-size: 13px;
    }}
    QMainWindow, QDialog {{
        background-color: {t['BG_DARK']};
    }}

    /* ---------- Menu bar ---------- */
    /* The menu bar, the strip beneath it and the sidebar form one continuous
       piece of chrome, so they must share a single tone. Three different
       shades stacked on top of each other read as seams. */
    QMenuBar {{
        background-color: {t['SIDEBAR_BG']};
        border: none;
        padding: 4px 8px;
        font-weight: 600;
    }}
    QWidget#QuickBar {{ background: transparent; }}
    QFrame#QuickSep {{ background-color: {t['BORDER_COLOR']}; border: none; }}
    QWidget#QuickBar QComboBox {{
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 7px;
        padding: 3px 6px;
        background: {t['SURFACE_ALT']};
        font-size: 12px;
    }}
    QWidget#PageNav QSpinBox {{
        border-radius: 7px;
        padding: 3px 6px;
        background: {t['SURFACE_ALT']};
        font-size: 12px;
    }}
    QWidget#HeaderBar {{
        background-color: {t['SIDEBAR_BG']};
        border-bottom: 1px solid {t['BORDER_COLOR']};
    }}
    QWidget#PriceToggle QPushButton {{
        background-color: {t['SURFACE_ALT']};
        color: {t['TEXT_SECONDARY']};
        border: 1px solid {t['BORDER_COLOR']};
        padding: 0 12px;
        font-size: 12px;
        font-weight: 700;
    }}
    QWidget#PriceToggle QPushButton#SegLeft {{
        border-top-left-radius: 8px;
        border-bottom-left-radius: 8px;
        border-right: none;
    }}
    QWidget#PriceToggle QPushButton#SegRight {{
        border-top-right-radius: 8px;
        border-bottom-right-radius: 8px;
    }}
    QWidget#PriceToggle QPushButton:hover {{
        background-color: {t['HOVER_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}
    QWidget#PriceToggle QPushButton:checked {{
        background-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
        border-color: {t['PRIMARY_COLOR']};
    }}
    QPushButton#PriceChip {{
        background-color: {t['SUCCESS_LIGHT']};
        color: {t['SUCCESS']};
        border: 1px solid {t['SUCCESS']};
        border-radius: 11px;
        padding: 0 12px;
        font-size: 12px;
        font-weight: 800;
        text-align: center;
    }}
    /* The bulk colour rate is cheaper, so it reads as good news: the chip
       fills in rather than turning amber, which would look like a warning. */
    QPushButton#PriceChip[bulk="yes"] {{
        background-color: {t['SUCCESS']};
        color: #FFFFFF;
        border-color: {t['SUCCESS']};
    }}
    QPushButton#PriceChip:hover {{
        background-color: {t['SUCCESS']};
        color: #FFFFFF;
    }}
    QPushButton#PriceChip[bulk="yes"]:hover {{
        background-color: {t['SUCCESS_LIGHT']};
        color: {t['SUCCESS']};
    }}
    /* One joined button: pages on the left, price on the right. */
    QFrame#PriceButton {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['SUCCESS']};
        border-radius: 9px;
    }}
    QFrame#PriceButton:hover {{ border-color: {t['PRIMARY_COLOR']}; }}
    QWidget#PriceButtonLeft {{
        background-color: {t['SURFACE_ALT']};
        border-right: 1px solid {t['SUCCESS']};
        border-top-left-radius: 8px;
        border-bottom-left-radius: 8px;
    }}
    QWidget#PriceButtonRight {{ background: transparent; }}
    QLabel#PriceButtonPages {{
        color: {t['TEXT_SECONDARY']};
        font-size: 12px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#PriceButtonAmount {{
        color: {t['SUCCESS']};
        font-size: 12px;
        font-weight: 800;
        background: transparent;
    }}
    QMenuBar::item {{
        background: transparent;
        padding: 6px 12px;
        border-radius: 6px;
        color: {t['TEXT_SECONDARY']};
    }}
    QMenuBar::item:selected {{
        background-color: {t['HOVER_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}
    QMenu {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 8px 26px 8px 14px;
        border-radius: 6px;
        color: {t['TEXT_PRIMARY']};
    }}
    QMenu::item:selected {{
        background-color: {t['PRIMARY_LIGHT']};
        color: {t['PRIMARY_COLOR']};
    }}
    QMenu::item:disabled {{ color: {t['TEXT_MUTED']}; }}
    QMenu::separator {{
        height: 1px;
        background: {t['BORDER_COLOR']};
        margin: 5px 8px;
    }}

    /* ---------- Buttons ---------- */
    QPushButton {{
        background-color: {t['SURFACE_COLOR']};
        color: {t['TEXT_PRIMARY']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 8px;
        padding: 8px 16px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {t['HOVER_COLOR']};
        border-color: {t['BORDER_STRONG']};
    }}
    QPushButton:pressed {{ background-color: {t['SELECTED_BG']}; }}
    QPushButton:disabled {{
        color: {t['TEXT_MUTED']};
        background-color: {t['SURFACE_ALT']};
        border-color: {t['BORDER_COLOR']};
    }}
    QPushButton[cssClass="primary"], QPushButton#ApplyBtn, QPushButton#printBtn {{
        background-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
        border: none;
        padding: 9px 20px;
    }}
    QPushButton[cssClass="primary"]:hover, QPushButton#ApplyBtn:hover,
    QPushButton#printBtn:hover {{
        background-color: {t['PRIMARY_FILL_HOVER']};
    }}
    QPushButton[cssClass="primary"]:disabled {{
        background-color: {t['BORDER_STRONG']};
        color: {t['TEXT_MUTED']};
    }}
    QPushButton[cssClass="danger"], QPushButton#DeleteBtn {{
        background-color: {t['DANGER_LIGHT']};
        color: {t['DANGER']};
        border: 1px solid {t['DANGER']};
    }}
    QPushButton[cssClass="danger"]:hover, QPushButton#DeleteBtn:hover {{
        background-color: {t['DANGER']};
        color: #FFFFFF;
    }}
    QPushButton[cssClass="secondary"] {{
        background-color: {t['SURFACE_ALT']};
        color: {t['TEXT_PRIMARY']};
        border: 1px solid {t['BORDER_COLOR']};
    }}
    QPushButton[cssClass="secondary"]:hover {{ background-color: {t['HOVER_COLOR']}; }}
    QPushButton[cssClass="ghost"] {{
        background: transparent;
        border: none;
        color: {t['TEXT_SECONDARY']};
        padding: 6px 10px;
    }}
    QPushButton[cssClass="ghost"]:hover {{
        background-color: {t['HOVER_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}

    /* ---------- Inputs ---------- */
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 8px;
        padding: 8px 10px;
        color: {t['TEXT_PRIMARY']};
        selection-background-color: {t['PRIMARY_FILL']};
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus {{
        border: 1px solid {t['PRIMARY_COLOR']};
    }}
    QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
        background-color: {t['SURFACE_ALT']};
        color: {t['TEXT_MUTED']};
    }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    {_marks(t)}
    QComboBox QAbstractItemView {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 8px;
        selection-background-color: {t['PRIMARY_LIGHT']};
        selection-color: {t['PRIMARY_COLOR']};
        padding: 4px;
        outline: none;
    }}

    /* ---------- Checkboxes / radios ---------- */
    QCheckBox, QRadioButton {{ spacing: 8px; color: {t['TEXT_PRIMARY']}; }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 17px; height: 17px;
        border: 1px solid {t['BORDER_STRONG']};
        background-color: {t['SURFACE_COLOR']};
    }}
    QCheckBox::indicator {{ border-radius: 5px; }}
    QRadioButton::indicator {{ border-radius: 9px; }}
    QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
        background-color: {t['PRIMARY_FILL']};
        border-color: {t['PRIMARY_COLOR']};
    }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
        border-color: {t['PRIMARY_COLOR']};
    }}

    /* ---------- Group boxes ---------- */
    QGroupBox {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 12px;
        margin-top: 14px;
        padding: 14px 12px 12px 12px;
        font-weight: 700;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: {t['TEXT_SECONDARY']};
    }}

    /* ---------- Tabs ---------- */
    QTabWidget::pane {{
        border: none;
        background: {t['CANVAS_BG']};
    }}
    QTabBar {{ background: {t['TAB_BAR_BG']}; qproperty-drawBase: 0; }}
    QTabBar::tab {{
        background: {t['TAB_INACTIVE']};
        color: {t['TEXT_SECONDARY']};
        border: none;
        border-radius: 8px;
        padding: 8px 16px;
        margin: 5px 3px 3px 3px;
        min-width: 110px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background: {t['SURFACE_COLOR']};
        color: {t['PRIMARY_COLOR']};
    }}
    QTabBar::tab:hover:!selected {{ background: {t['TAB_HOVER']}; }}
    QTabBar::close-button {{
        subcontrol-position: right;
        margin: 2px;
        border-radius: 7px;
        image: none;
        background: transparent;
    }}
    QTabBar::close-button:hover {{ background: {t['DANGER_LIGHT']}; }}

    /* ---------- Toolbar ---------- */
    QToolBar {{
        background-color: {t['SURFACE_COLOR']};
        border: none;
        border-right: 1px solid {t['BORDER_COLOR']};
        padding: 8px 4px;
        spacing: 3px;
    }}
    QToolBar::separator {{
        background: {t['BORDER_COLOR']};
        height: 1px;
        margin: 7px 10px;
    }}
    QToolButton {{
        background: transparent;
        border: none;
        border-radius: 9px;
        padding: 8px 6px;
        color: {t['TEXT_SECONDARY']};
        font-size: 11px;
        font-weight: 600;
    }}
    QToolButton:hover {{
        background-color: {t['HOVER_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}
    QToolButton:pressed, QToolButton:checked {{
        background-color: {t['PRIMARY_LIGHT']};
        color: {t['PRIMARY_COLOR']};
    }}

    /* ---------- Status bar ---------- */
    QStatusBar {{
        background-color: {t['SURFACE_COLOR']};
        border-top: 1px solid {t['BORDER_COLOR']};
        color: {t['TEXT_SECONDARY']};
        padding: 3px 8px;
    }}
    QStatusBar::item {{ border: none; }}

    /* ---------- Progress ---------- */
    QProgressBar {{
        background-color: {t['SURFACE_ALT']};
        border: none;
        border-radius: 7px;
        height: 8px;
        text-align: center;
        color: {t['TEXT_SECONDARY']};
        font-size: 11px;
    }}
    QProgressBar::chunk {{
        background-color: {t['PRIMARY_FILL']};
        border-radius: 7px;
    }}

    /* ---------- Scrollbars ---------- */
    /* The radius must stay under half the handle's width, or Qt drops it and
       draws a square slab -- which is what these were. */
    QScrollBar:vertical {{
        background: transparent; width: 10px; margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {t['BORDER_STRONG']};
        border-radius: 3px; min-height: 34px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {t['TEXT_MUTED']}; }}
    QScrollBar:horizontal {{
        background: transparent; height: 10px; margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {t['BORDER_STRONG']};
        border-radius: 3px; min-width: 34px;
    }}
    QScrollBar::handle:horizontal:hover {{ background: {t['TEXT_MUTED']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    /* ---------- Lists ---------- */
    QListWidget {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 12px;
        padding: 6px;
        outline: none;
    }}
    QListWidget::item {{
        border-radius: 8px;
        padding: 5px;
        color: {t['TEXT_PRIMARY']};
    }}
    QListWidget::item:hover {{ background-color: {t['HOVER_COLOR']}; }}
    QListWidget::item:selected {{
        background-color: {t['PRIMARY_LIGHT']};
        color: {t['PRIMARY_COLOR']};
    }}

    /* ---------- Splitter ---------- */
    QSplitter::handle {{ background: {t['BORDER_COLOR']}; width: 1px; }}

    /* ---------- Tooltips ---------- */
    QToolTip {{
        background-color: {t['TEXT_PRIMARY']};
        color: {t['BG_COLOR']};
        border: none;
        border-radius: 6px;
        padding: 6px 9px;
        font-size: 12px;
    }}

    /* ---------- Message boxes ---------- */
    QMessageBox {{ background-color: {t['SURFACE_COLOR']}; }}
    QMessageBox QLabel {{ color: {t['TEXT_PRIMARY']}; font-size: 13px; }}
    """ + get_shell_stylesheet()


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
def get_sidebar_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QWidget#Sidebar {{
        background-color: {t['SIDEBAR_BG']};
        border-right: 1px solid {t['BORDER_COLOR']};
    }}
    QScrollArea#RailScroll, QWidget#RailInner {{ background: transparent; }}
    QPushButton#NewPdfBtn {{
        background-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
        border: none;
        border-radius: 10px;
        padding: 10px 14px;
        font-size: 15px;
        font-weight: 700;
        text-align: center;
    }}
    QPushButton#NewPdfBtn:hover {{ background-color: {t['PRIMARY_FILL_HOVER']}; }}
    QPushButton#NewPdfBtn:pressed {{ background-color: {t['PRIMARY_DARK']}; }}

    QPushButton[cssClass="navItem"] {{
        background: transparent;
        border: none;
        border-radius: 9px;
        padding: 6px 12px;
        text-align: left;
        color: {t['TEXT_SECONDARY']};
        font-size: 14px;
        font-weight: 600;
    }}
    QPushButton[cssClass="navItem"]:hover {{
        background-color: {t['HOVER_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}
    QPushButton[cssClass="navItem"]:checked {{
        background-color: {t['SELECTED_BG']};
        color: {t['PRIMARY_COLOR']};
    }}
    QPushButton#UpdateBtn[ready="true"] {{
        background-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
    }}
    QPushButton#UpdateBtn[ready="true"]:hover {{
        background-color: {t['PRIMARY_FILL_HOVER']};
    }}
    QLabel#SectionLabel {{
        color: {t['TEXT_MUTED']};
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 1.2px;
        padding: 8px 12px 2px 12px;
    }}
    QFrame#SidebarSep {{ background-color: {t['BORDER_COLOR']}; max-height: 1px; border: none; }}

    /* Signed at the foot of the rail, under a line. As a purple card it was
       the loudest thing on screen after the New PDF button. */
    QFrame#CreditCard {{
        background: transparent;
        border: none;
        border-top: 1px solid {t['BORDER_COLOR']};
        border-radius: 0;
    }}
    QLabel#CreditTitle {{
        color: {t['TEXT_SECONDARY']};
        font-size: 12px;
        font-weight: 700;
    }}
    QLabel#CreditName {{
        color: {t['TEXT_PRIMARY']};
        font-size: 14px;
        font-weight: 800;
    }}
    QLabel#CreditRole {{ color: {t['TEXT_SECONDARY']}; font-size: 11px; }}
    """


# --------------------------------------------------------------------------
# Home / welcome screen
# --------------------------------------------------------------------------
def get_home_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QWidget#HomeView, QScrollArea#HomeScroll, QWidget#HomeCanvas {{
        background-color: {t['BG_DARK']};
        border: none;
    }}
    QLabel#WelcomeTitle {{
        font-size: 30px;
        font-weight: 800;
        color: {t['TEXT_PRIMARY']};
    }}
    QLabel#WelcomeSubtitle {{
        font-size: 14px;
        color: {t['TEXT_SECONDARY']};
    }}
    QLabel#SectionTitle {{
        font-size: 16px;
        font-weight: 700;
        color: {t['TEXT_PRIMARY']};
    }}
    QLabel#CardTitle {{
        font-size: 14px;
        font-weight: 700;
        color: {t['TEXT_PRIMARY']};
    }}

    QFrame#DropCard {{
        background-color: {t['SURFACE_COLOR']};
        border: 2px dashed {t['BORDER_STRONG']};
        border-radius: 14px;
    }}
    QFrame#DropCard[dragActive="true"] {{
        border: 2px dashed {t['PRIMARY_COLOR']};
        background-color: {t['PRIMARY_LIGHT']};
    }}
    QLabel#DropBadge {{
        background-color: {t['PRIMARY_LIGHT']};
        border-radius: 26px;
    }}
    QLabel#DropTitle {{
        font-size: 16px;
        font-weight: 700;
        color: {t['TEXT_PRIMARY']};
    }}
    QLabel#DropSupports {{ font-size: 12px; color: {t['TEXT_MUTED']}; }}

    QFrame#Panel {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 14px;
    }}

    /* One card per recent file: the top of its first page, its name, and
       when it was last changed. */
    QPushButton[cssClass="recentCard"] {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 12px;
        padding: 0;
        text-align: left;
    }}
    QPushButton[cssClass="recentCard"]:hover {{
        border: 1px solid {t['PRIMARY_COLOR']};
        background-color: {t['SURFACE_ALT']};
    }}
    QLabel#RecentCover {{
        background-color: {t['SURFACE_ALT']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 6px;
    }}
    QLabel#RecentCover[filled="true"] {{ background-color: #FFFFFF; }}
    QLabel#RecentName {{
        font-size: 13px;
        font-weight: 700;
        color: {t['TEXT_PRIMARY']};
    }}
    QLabel#RecentMeta {{ font-size: 11px; color: {t['TEXT_MUTED']}; }}

    QFrame#TipStrip {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 10px;
    }}

    QPushButton[cssClass="link"] {{
        background: transparent;
        border: none;
        color: {t['PRIMARY_COLOR']};
        font-size: 12px;
        font-weight: 600;
        padding: 2px 4px;
    }}
    QPushButton[cssClass="link"]:hover {{ color: {t['PRIMARY_HOVER']}; }}

    QLabel#EmptyStateText {{ color: {t['TEXT_SECONDARY']}; font-size: 13px; font-weight: 600; }}
    QLabel#EmptyStateHint {{ color: {t['TEXT_MUTED']}; font-size: 11px; }}
    QLabel#TipText {{ color: {t['TEXT_SECONDARY']}; font-size: 12px; }}
    """


def get_statusbar_pill_stylesheet(kind: str = "success") -> str:
    t = get_current_theme()
    bg = {"success": t['SUCCESS_LIGHT'], "info": t['INFO_LIGHT']}.get(kind, t['SUCCESS_LIGHT'])
    fg = {"success": t['SUCCESS'], "info": t['INFO']}.get(kind, t['SUCCESS'])
    return f"""
        background-color: {bg};
        color: {fg};
        border-radius: 9px;
        padding: 2px 10px;
        font-size: 11px;
        font-weight: 700;
    """


