# -*- coding: utf-8 -*-
"""
Stylesheets for the windows the program opens.

Split out of styles.py, which had grown to 1,150 lines and was fifty from
the limit the health test enforces. The palette these read lives in
theme.py, so nothing here imports styles and styles is free to re-export
all of it.

Design & development: Jaafer Sabah
"""

from ui.theme import get_current_theme


# --------------------------------------------------------------------------
# Print dialog
# --------------------------------------------------------------------------
def get_print_dialog_stylesheet() -> str:
    """The print window: settings on white, the sheet on grey, Print below.

    Three flat areas that meet at a line, rather than cards floating on a
    third colour. Purple is kept for what is chosen and for Print itself;
    everything that merely opens or moves something is grey.
    """
    t = get_current_theme()
    return f"""
    QDialog {{ background-color: {t['SURFACE_COLOR']}; }}
    QLabel {{ color: {t['TEXT_PRIMARY']}; font-size: 13px; background: transparent; }}
    /* Plain child QWidgets have no background of their own and would fall back
       to the system light palette, leaving light text on a light panel. */
    QWidget#scrollContent, QWidget#previewContainer,
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollArea {{ border: none; background: transparent; }}
    QWidget#settingsPanel {{
        background-color: {t['SURFACE_COLOR']};
        border-right: 1px solid {t['BORDER_COLOR']};
    }}
    QWidget#previewPanel {{ background-color: {t['CANVAS_BG']}; }}
    QWidget#printFooter {{
        background-color: {t['SURFACE_COLOR']};
        border-top: 1px solid {t['BORDER_COLOR']};
    }}
    QFrame#SettingsRule {{
        background-color: {t['BORDER_COLOR']};
        border: none;
        max-height: 1px;
    }}
    QLabel#FieldName {{ color: {t['TEXT_SECONDARY']}; font-weight: 600; }}
    QLabel#FieldHint {{ color: {t['TEXT_MUTED']}; font-size: 12px; }}

    /* ---- what is pressed ---- */
    QPushButton {{
        background-color: {t['SURFACE_COLOR']};
        color: {t['TEXT_PRIMARY']};
        border: 1px solid {t['BORDER_STRONG']};
        padding: 6px 12px;
        border-radius: 8px;
        font-weight: 600;
    }}
    QPushButton:hover {{ background-color: {t['HOVER_COLOR']}; }}
    QPushButton:focus {{ border-color: {t['PRIMARY_COLOR']}; }}
    QPushButton:disabled {{ color: {t['TEXT_MUTED']}; border-color: {t['BORDER_COLOR']}; }}
    QPushButton#printBtn {{
        background-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
        font-size: 15px;
        font-weight: 700;
        border: none;
        border-radius: 9px;
    }}
    QPushButton#printBtn:hover, QPushButton#printBtn:focus {{
        background-color: {t['PRIMARY_FILL_HOVER']};
    }}
    QPushButton#printBtn[both="true"] {{ background-color: {t['BOTH_SIDES']}; }}
    QPushButton#printBtn[both="true"]:hover, QPushButton#printBtn[both="true"]:focus {{
        background-color: {t['BOTH_SIDES_HOVER']};
    }}
    QPushButton#printBtn:disabled, QPushButton#printBtn[both="true"]:disabled {{
        background-color: {t['BORDER_COLOR']};
        color: {t['TEXT_MUTED']};
    }}
    QPushButton#navBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 0;
    }}
    QPushButton#navBtn:hover {{ background-color: {t['BORDER_COLOR']}; }}
    QPushButton#navBtn:focus {{ border-color: {t['PRIMARY_COLOR']}; }}
    /* The printer this program opens on, and the way into its driver. Quiet,
       because neither is part of an ordinary job. */
    QPushButton#DefaultPrinterButton, QPushButton#QuietButton {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 3px 8px;
        font-size: 12px;
        color: {t['TEXT_SECONDARY']};
        text-align: left;
    }}
    QPushButton#DefaultPrinterButton:hover, QPushButton#QuietButton:hover {{
        background-color: {t['HOVER_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}
    QPushButton#DefaultPrinterButton:focus, QPushButton#QuietButton:focus {{
        border-color: {t['PRIMARY_COLOR']};
    }}
    QPushButton#DefaultPrinterButton:checked {{ color: {t['PRIMARY_COLOR']}; }}
    QPushButton#DefaultPrinterButton:disabled {{ color: {t['TEXT_MUTED']}; }}

    /* ---- what is chosen or typed ---- */
    QComboBox#FieldCombo, QLineEdit#FieldEdit, QSpinBox#FieldSpin {{
        border: 1px solid {t['BORDER_STRONG']};
        border-radius: 8px;
        padding: 4px 10px;
        font-size: 13px;
        background: {t['SURFACE_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}
    QSpinBox#FieldSpin {{ padding-right: 22px; }}
    QComboBox#FieldCombo:hover, QLineEdit#FieldEdit:hover {{
        border-color: {t['TEXT_MUTED']};
    }}
    QComboBox#FieldCombo:focus, QLineEdit#FieldEdit:focus,
    QSpinBox#FieldSpin:focus, QSpinBox#StepValue:focus {{
        border-color: {t['PRIMARY_COLOR']};
    }}
    QLineEdit#FieldEdit:disabled {{
        background: {t['BG_DARK']};
        border-color: {t['BORDER_COLOR']};
        color: {t['TEXT_MUTED']};
    }}
    /* Minus, the number and plus: one box in three parts. */
    QSpinBox#StepValue {{
        border: 1px solid {t['BORDER_STRONG']};
        border-radius: 0;
        font-size: 15px;
        font-weight: 700;
        padding: 0;
        background: {t['SURFACE_COLOR']};
        color: {t['TEXT_PRIMARY']};
    }}
    QPushButton#StepLeft {{
        border-top-right-radius: 0; border-bottom-right-radius: 0;
        border-right: none;
        padding: 0;
    }}
    QPushButton#StepRight {{
        border-top-left-radius: 0; border-bottom-left-radius: 0;
        border-left: none;
        padding: 0;
    }}
    QPushButton#StepLeft:hover, QPushButton#StepRight:hover {{
        background-color: {t['PRIMARY_LIGHT']};
    }}
    QCheckBox {{ font-size: 13px; spacing: 8px; }}

    /* ---- the sheet and the words round it ---- */
    QLabel#previewSheet {{ background-color: #FFFFFF; }}
    QLabel#PaperCaption {{ font-size: 14px; font-weight: 700; }}
    QLabel#PreviewNumber {{
        color: {t['TEXT_SECONDARY']};
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#JobSummary {{
        color: {t['TEXT_PRIMARY']};
        font-size: 15px;
        font-weight: 700;
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 6px 11px;
    }}
    QLabel#JobSummary[warn="yes"] {{
        color: {t['TEXT_PRIMARY']};
        background-color: {t['WARNING_LIGHT']};
        border-color: {t['WARNING']};
    }}

    /* ---- advice, shown only when there is some ---- */
    QLabel#ManualDuplexNote {{
        background-color: {t['WARNING_LIGHT']};
        border: 1px solid {t['WARNING']};
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 12px;
        color: {t['TEXT_PRIMARY']};
    }}
    QLabel#DriverNote {{
        background-color: {t['PRIMARY_LIGHT']};
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 12px;
        color: {t['TEXT_PRIMARY']};
    }}
    """


# --------------------------------------------------------------------------
# Convert dialog
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Convert dialog
# --------------------------------------------------------------------------
def get_price_dialog_stylesheet() -> str:
    """The Job price window: the figure loud, everything else quiet."""
    t = get_current_theme()
    return f"""
    QDialog {{ background-color: {t['SURFACE_COLOR']}; }}
    QLabel {{ color: {t['TEXT_PRIMARY']}; background: transparent; }}

    QWidget#PriceBanner {{
        background-color: {t['PRIMARY_LIGHT']};
        border-bottom: 1px solid {t['BORDER_COLOR']};
    }}
    QLabel#PriceBannerCaption {{
        color: {t['PRIMARY_COLOR']};
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 2px;
        padding-bottom: 4px;
    }}
    QLabel#PriceAmount {{
        color: {t['PRIMARY_COLOR']};
        font-size: 40px;
        font-weight: 800;
    }}
    QLabel#PriceCurrency {{
        color: {t['PRIMARY_COLOR']};
        font-size: 13px;
        font-weight: 600;
        padding-top: 2px;
    }}

    QLabel#PriceRowName {{ color: {t['TEXT_SECONDARY']}; font-size: 13px; }}
    QLabel#PriceRowValue {{ font-size: 13px; font-weight: 800; }}
    QLabel#PriceFormula {{
        font-family: Consolas, monospace;
        font-size: 13px;
        color: {t['TEXT_PRIMARY']};
    }}
    QLabel#PriceRate {{
        color: {t['TEXT_MUTED']};
        font-size: 12px;
        padding-top: 4px;
    }}
    QFrame#PriceRule {{ background-color: {t['BORDER_COLOR']}; border: none; }}

    QPushButton {{
        background-color: {t['SURFACE_ALT']};
        color: {t['TEXT_PRIMARY']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {t['HOVER_COLOR']};
        border-color: {t['BORDER_STRONG']};
    }}
    QPushButton#PriceClose {{
        background-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
        border: none;
    }}
    QPushButton#PriceClose:hover {{ background-color: {t['PRIMARY_FILL_HOVER']}; }}
    """

def get_convert_dialog_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QListWidget#ConvertTray {{
        background-color: {t['CANVAS_BG']};
        border: none;
        border-radius: 0;
        padding: 12px;
    }}
    QListWidget#ConvertTray::item {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 10px;
        padding: 6px;
        margin: 4px;
        color: {t['TEXT_SECONDARY']};
        font-size: 11px;
    }}
    QListWidget#ConvertTray::item:selected {{
        border: 2px solid {t['PRIMARY_COLOR']};
        background-color: {t['PRIMARY_LIGHT']};
        color: {t['PRIMARY_COLOR']};
    }}

    QLabel#ConvertHint {{ color: {t['TEXT_MUTED']}; font-size: 13px; }}
    QLabel#ConvertSummary {{
        color: {t['TEXT_SECONDARY']}; font-size: 12px; font-weight: 600;
    }}
    QLabel#ConvertStatus {{
        color: {t['SUCCESS']}; font-size: 12px; font-weight: 600;
    }}
    """


# --------------------------------------------------------------------------
# Merge dialog
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Merge dialog
# --------------------------------------------------------------------------
def get_merge_dialog_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QListWidget#MergeTray {{
        background-color: {t['CANVAS_BG']};
        border: none;
        border-radius: 0;
        padding: 12px;
    }}
    QListWidget#MergeTray::item {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 10px;
        padding: 8px 6px;
        margin: 5px;
        color: {t['TEXT_SECONDARY']};
        font-size: 11px;
    }}
    QListWidget#MergeTray::item:hover {{ border-color: {t['ACCENT']}; }}
    QListWidget#MergeTray::item:selected {{
        border: 2px solid {t['PRIMARY_COLOR']};
        background-color: {t['PRIMARY_LIGHT']};
        color: {t['PRIMARY_COLOR']};
    }}
    QLabel#MergeHint {{ color: {t['TEXT_MUTED']}; font-size: 13px; }}
    QLabel#MergeCaption {{ color: {t['TEXT_SECONDARY']}; font-size: 12px; }}
    QLabel#MergeSummary {{
        color: {t['TEXT_SECONDARY']}; font-size: 12px; font-weight: 600;
    }}
    QLabel#MergeStatus {{
        color: {t['SUCCESS']}; font-size: 12px; font-weight: 600;
    }}
    """


# --------------------------------------------------------------------------
# Split and Watermark
# --------------------------------------------------------------------------
def get_tool_dialog_stylesheet() -> str:
    """The Split and Watermark windows: cards to choose from, not radio lists.

    Both were bare Windows controls on a grey panel -- spin boxes with arrows,
    a blue system slider, a grey Color button that never showed the colour --
    and looked like a different program from the rest of this one.
    """
    t = get_current_theme()
    return get_shell_stylesheet() + f"""
    QDialog {{ background-color: {t['SURFACE_COLOR']}; }}
    QLabel {{ color: {t['TEXT_PRIMARY']}; background: transparent; }}
    QLabel#FieldValue {{ color: {t['PRIMARY_COLOR']}; font-size: 11px; font-weight: 700; }}

    QFrame#FileCard {{
        background-color: {t['BG_DARK']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 12px;
    }}
    QLabel#FileThumb {{
        background-color: #FFFFFF;
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 3px;
    }}
    QLabel#FileName {{ font-size: 14px; font-weight: 700; }}
    QLabel#FileMeta {{ color: {t['TEXT_MUTED']}; font-size: 12px; }}

    QPushButton[cssClass="choiceCard"] {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 12px;
        padding: 0;
        text-align: left;
    }}
    QPushButton[cssClass="choiceCard"]:hover {{ border-color: {t['PRIMARY_COLOR']}; }}
    QPushButton[cssClass="choiceCard"]:checked {{
        background-color: {t['PRIMARY_LIGHT']};
        border: 2px solid {t['PRIMARY_COLOR']};
    }}
    QLabel#ChoiceTitle {{ font-size: 13px; font-weight: 700; }}
    QLabel#ChoiceHint {{ color: {t['TEXT_MUTED']}; font-size: 12px; }}

    QLabel#ToolSummary {{
        border-radius: 8px;
        padding: 7px 12px;
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#ToolSummary[state="ok"] {{
        background-color: {t['SUCCESS_LIGHT']};
        color: {t['SUCCESS']};
    }}
    QLabel#ToolSummary[state="bad"] {{
        background-color: {t['DANGER_LIGHT']};
        color: {t['DANGER']};
    }}

    QSlider::groove:horizontal {{
        height: 6px;
        background: {t['BORDER_COLOR']};
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: {t['PRIMARY_FILL']};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {t['SURFACE_COLOR']};
        border: 3px solid {t['PRIMARY_COLOR']};
        width: 12px;
        height: 12px;
        margin: -6px 0;
        border-radius: 9px;
    }}
    QSlider::handle:horizontal:hover {{ background: {t['PRIMARY_LIGHT']}; }}

    QLabel#PreviewPage {{ background: transparent; border: none; }}
    QLabel#PreviewCaption {{ color: {t['TEXT_MUTED']}; font-size: 12px; }}
    """


# --------------------------------------------------------------------------
# Find bar
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Find bar
# --------------------------------------------------------------------------
def get_search_bar_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QWidget#SearchBar {{
        background-color: {t['SURFACE_COLOR']};
        border-bottom: 1px solid {t['BORDER_COLOR']};
    }}
    QWidget#SearchBar QLineEdit {{
        background-color: {t['SURFACE_ALT']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 8px;
        padding: 6px 10px;
        color: {t['TEXT_PRIMARY']};
    }}
    QWidget#SearchBar QLineEdit:focus {{ border: 1px solid {t['PRIMARY_COLOR']}; }}
    QLabel#SearchCount {{ color: {t['TEXT_SECONDARY']}; font-size: 12px; font-weight: 600; }}
    QWidget#SearchBar QCheckBox {{ color: {t['TEXT_SECONDARY']}; font-size: 12px; }}
    """


# --------------------------------------------------------------------------
# Thumbnails
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Thumbnails
# --------------------------------------------------------------------------
def get_thumbnail_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QListWidget {{
        background-color: {t['BG_DARK']};
        border: none;
        border-right: 1px solid {t['BORDER_COLOR']};
        padding: 8px 4px;
        outline: none;
    }}
    QListWidget::item {{
        background-color: {t['SURFACE_COLOR']};
        border: 1px solid {t['BORDER_COLOR']};
        border-radius: 10px;
        padding: 6px;
        margin: 4px;
        color: {t['TEXT_SECONDARY']};
        font-size: 11px;
        font-weight: 600;
    }}
    QListWidget::item:hover {{ border-color: {t['ACCENT']}; }}
    QListWidget::item:selected {{
        border: 2px solid {t['PRIMARY_COLOR']};
        background-color: {t['PRIMARY_LIGHT']};
        color: {t['PRIMARY_COLOR']};
    }}
    """


# --------------------------------------------------------------------------
# Drop zone (legacy tab placeholder)
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Drop zone (legacy tab placeholder)
# --------------------------------------------------------------------------
def get_drop_zone_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QLabel {{
        background-color: {t['SURFACE_COLOR']};
        border: 2px dashed {t['BORDER_STRONG']};
        border-radius: 16px;
        color: {t['TEXT_SECONDARY']};
        font-size: 15px;
        font-weight: 600;
        padding: 40px;
    }}
    """

def get_drop_zone_active_stylesheet() -> str:
    t = get_current_theme()
    return f"""
    QLabel {{
        background-color: {t['PRIMARY_LIGHT']};
        border: 2px dashed {t['PRIMARY_COLOR']};
        border-radius: 16px;
        color: {t['PRIMARY_COLOR']};
        font-size: 15px;
        font-weight: 700;
        padding: 40px;
    }}
    """


# --------------------------------------------------------------------------
# What every tool window shares
# --------------------------------------------------------------------------
def get_shell_stylesheet() -> str:
    """The strips of a tool window, and the buttons of small message boxes."""
    t = get_current_theme()
    return f"""
    QFrame#ToolHead, QFrame#ToolForm, QFrame#ToolFoot {{
        background-color: {t['SURFACE_COLOR']};
        border: none;
    }}
    QFrame#ToolHead {{ border-bottom: 1px solid {t['BORDER_COLOR']}; }}
    QFrame#ToolFoot, QFrame#ToolForm[under="tray"] {{
        border-top: 1px solid {t['BORDER_COLOR']};
    }}
    QFrame#ToolCanvas {{
        background-color: {t['CANVAS_BG']};
        border: none;
        border-left: 1px solid {t['BORDER_COLOR']};
    }}
    QLabel#RowName, QLabel#FieldLabel {{
        color: {t['TEXT_SECONDARY']};
        font-size: 13px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#TrayHint {{
        background-color: {t['CANVAS_BG']};
        color: {t['TEXT_SECONDARY']};
        border-bottom: 1px solid {t['BORDER_COLOR']};
        font-size: 12px;
        padding: 7px;
    }}
    QLabel#FootSummary {{
        color: {t['TEXT_PRIMARY']};
        font-size: 14px;
        font-weight: 700;
        background: transparent;
    }}
    QPushButton[cssClass="tool"], QPushButton[cssClass="toolDanger"] {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 7px 9px;
        font-weight: 600;
        color: {t['TEXT_PRIMARY']};
    }}
    QPushButton[cssClass="tool"]:hover {{ background-color: {t['HOVER_COLOR']}; }}
    QPushButton[cssClass="tool"]:focus {{ border-color: {t['PRIMARY_COLOR']}; }}
    QPushButton[cssClass="toolDanger"] {{ color: {t['DANGER']}; }}
    QPushButton[cssClass="toolDanger"]:hover {{ background-color: {t['DANGER_LIGHT']}; }}
    QPushButton[cssClass="toolDanger"]:focus {{ border-color: {t['DANGER']}; }}

    QInputDialog {{ background-color: {t['SURFACE_COLOR']}; }}
    QMessageBox QPushButton, QInputDialog QPushButton {{
        min-width: 76px;
        padding: 8px 16px;
    }}
    QMessageBox QPushButton:default, QInputDialog QPushButton:default {{
        background-color: {t['PRIMARY_FILL']};
        border-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
    }}
    QMessageBox QPushButton:default:hover, QInputDialog QPushButton:default:hover {{
        background-color: {t['PRIMARY_FILL_HOVER']};
    }}
    """


# --------------------------------------------------------------------------
# What's New
# --------------------------------------------------------------------------
def get_whats_new_stylesheet() -> str:
    t = get_current_theme()
    badges = "".join(f"""
    QLabel#Badge[kind="{kind}"] {{
        color: {t[ink]}; background-color: {t[wash]};
    }}""" for kind, ink, wash in (
        ("new", "PRIMARY_COLOR", "PRIMARY_LIGHT"),
        ("better", "SUCCESS", "SUCCESS_LIGHT"),
        ("fixed", "WARNING_TEXT", "WARNING_LIGHT")))
    return get_shell_stylesheet() + f"""
    QDialog {{ background-color: {t['SURFACE_COLOR']}; }}
    QListWidget#VersionList {{
        background-color: {t['BG_DARK']};
        border: none;
        border-radius: 0;
        border-right: 1px solid {t['BORDER_COLOR']};
        padding: 10px 0;
        outline: none;
    }}
    QScrollArea#ReleasePage {{ background: transparent; border: none; }}
    QWidget#ReleaseCanvas {{ background-color: {t['SURFACE_COLOR']}; }}
    QLabel {{ background: transparent; }}
    QLabel#ReleaseDate {{
        color: {t['TEXT_SECONDARY']}; font-size: 13px; font-weight: 600;
    }}
    QLabel#ReleaseTitle {{
        color: {t['TEXT_PRIMARY']}; font-size: 22px; font-weight: 700;
    }}
    QLabel#Badge {{
        border-radius: 10px;
        padding: 3px 11px;
        font-size: 12px;
        font-weight: 700;
    }}{badges}
    QLabel#ChangeTitle {{
        color: {t['TEXT_PRIMARY']}; font-size: 14px; font-weight: 700;
    }}
    QLabel#ChangeText {{ color: {t['TEXT_SECONDARY']}; font-size: 13px; }}
    QPushButton#GotIt {{
        background-color: {t['PRIMARY_FILL']};
        color: #FFFFFF;
        border: none;
        border-radius: 9px;
        font-size: 14px;
        font-weight: 700;
    }}
    QPushButton#GotIt:hover {{ background-color: {t['PRIMARY_FILL_HOVER']}; }}
    """
