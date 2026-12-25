"""
General utility functions for the PDF Manager application.
"""

import os
import re
import tempfile


def format_file_size(size_bytes: int) -> str:
    """Convert file size from bytes to readable format."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


def parse_page_range(range_str: str, total_pages: int) -> list[int]:
    """
    
    Args:
    
    Returns:
    
    Raises:
    """
    if not range_str or not range_str.strip():
        raise ValueError("The page range is empty")
    
    pages = set()
    parts = range_str.replace(" ", "").split(",")
    
    for part in parts:
        if not part:
            continue
        if "-" in part:
            match = re.match(r"^(\d+)-(\d+)$", part)
            if not match:
                raise ValueError(f"Invalid scope: {part}")
            start, end = int(match.group(1)), int(match.group(2))
            if start < 1 or end > total_pages or start > end:
                raise ValueError(
                    f"Out of bounds range: {part} (Total Pages: {total_pages})"
                )
            pages.update(range(start - 1, end))  # Convert to 0-indexed
        else:
            if not part.isdigit():
                raise ValueError(f"Invalid page number: {part}")
            page_num = int(part)
            if page_num < 1 or page_num > total_pages:
                raise ValueError(
                    f"Page number out of bounds: {page_num} (Total Pages: {total_pages})"
                )
            pages.add(page_num - 1)  # Convert to 0-indexed
    
    if not pages:
        raise ValueError("The page range contains no valid pages")
    return sorted(pages)


def get_unique_filepath(filepath: str) -> str:
    """
    
    Args:
        filepath: TextPath Text
    
    Returns:
    """
    if not os.path.exists(filepath):
        return filepath
    
    base, ext = os.path.splitext(filepath)
    counter = 1
    while os.path.exists(f"{base} ({counter}){ext}"):
        counter += 1
    return f"{base} ({counter}){ext}"


def beside(path: str, source: str) -> str:
    """Where a save path typed as a bare name really goes: next to `source`.

    A name with no folder was saved into whatever folder the program happened
    to be started from -- not beside the file being worked on, and when a
    PDF is opened from Explorer that can be a system folder.
    """
    path = os.path.expanduser(path.strip())
    if path and not os.path.isabs(path):
        path = os.path.join(os.path.dirname(os.path.abspath(source)), path)
    return path


def name_order(path: str):
    """Sort key: files in the order their names read, as Explorer lists them.

    Numbers count as numbers, so "2.jpg" comes before "10.jpg" -- a plain
    sort puts 10, 11 and 12 between 1 and 2 -- and Arabic-Indic digits count
    too. Case does not matter. Files of one folder stay together.
    """
    folder, name = os.path.split(os.path.abspath(path))
    parts = re.split(r"(\d+)", name)
    key = [int(part) if part.isdigit() else part.casefold() for part in parts]
    # A number and a word never meet at the same place in the key.
    return (folder.casefold(),
            [(0, part, "") if isinstance(part, int) else (1, 0, part)
             for part in key])


def in_name_order(paths):
    """The same files, in the order of their names."""
    return sorted(paths, key=name_order)


def get_temp_filepath(suffix: str = ".pdf") -> str:
    """Create a temporary file path."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return path


def safe_remove(filepath: str) -> None:
    """Securely delete File (without Error if it does not exist)."""
    try:
        if filepath and os.path.exists(filepath):
            os.remove(filepath)
    except OSError as e:
        print(f'OSError: {e}')


def validate_pdf_file(filepath: str) -> tuple[bool, str]:
    """
    
    Returns:
        (is_valid, error_message)
    """
    if not filepath:
        return False, "No file was given"
    if not os.path.exists(filepath):
        return False, f"This file is not there: {filepath}"
    if not filepath.lower().endswith(".pdf"):
        return False, "The file is not in PDF format"
    if os.path.getsize(filepath) == 0:
        return False, "The file is empty"
    
    # Check PDF magic bytes
    try:
        with open(filepath, "rb") as f:
            header = f.read(1024)
            if b"%PDF-" not in header:
                return False, "The file is damaged or is not a valid PDF file"
    except IOError as e:
        return False, f"The file cannot be read: {e}"
    
    return True, ""


def validate_image_file(filepath: str) -> tuple[bool, str]:
    """
    
    Returns:
        (is_valid, error_message)
    """
    supported_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp"}
    
    if not filepath:
        return False, "No file was given"
    if not os.path.exists(filepath):
        return False, f"This file is not there: {filepath}"
    
    ext = os.path.splitext(filepath)[1].lower()
    if ext not in supported_extensions:
        return False, f"Unsupported format: {ext}\nSupported formats: {', '.join(supported_extensions)}"
    
    if os.path.getsize(filepath) == 0:
        return False, "The file is empty"
    
    return True, ""


def get_supported_image_filter() -> str:
    """Gets the Image Files filter for the Open Files dialog."""
    return "Images (*.jpg *.jpeg *.png *.bmp *.tiff *.tif *.gif *.webp);;All Files (*.*)"


def get_pdf_filter() -> str:
    """Get the PDF Files filter for the Open Files dialog."""
    return "PDF Files (*.pdf);;All Files (*.*)"


def inches_to_mm(inches: float) -> float:
    """Convert inches to mm."""
    return inches * 25.4


def mm_to_inches(mm: float) -> float:
    """Convert mm to inches."""
    return mm / 25.4


def points_to_inches(points: float) -> float:
    """Convert PDF points to inches."""
    return points / 72.0


def points_to_mm(points: float) -> float:
    """Convert PDF points to mm."""
    return points / 72.0 * 25.4


def canonical_path(path: str) -> str:
    r"""One spelling for a file, so the same file is recognised as the same.

    os.path.abspath alone is not enough on Windows. The shell hands a path
    over in whatever form it happens to hold, and three of those forms differ
    as strings while naming one file:

        C:\Users\...\Report.pdf      as saved
        c:\users\...\report.pdf      case differs; Windows does not care
        C:\Users\...\REPORT~1.PDF    the short 8.3 name

    Comparing raw strings meant opening a file already open produced a second
    tab of it. realpath resolves the short name to the long one, normcase
    folds the case, and the three become one.
    """
    if not path:
        return ""
    try:
        resolved = os.path.realpath(path)
    except (OSError, ValueError):
        resolved = os.path.abspath(path)
    return os.path.normcase(resolved)


def same_file(first: str, second: str) -> bool:
    """True when two paths, however spelled, name one file."""
    if not first or not second:
        return False
    return canonical_path(first) == canonical_path(second)
