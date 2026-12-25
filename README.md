# PDF Manager Pro

A PDF tool for Windows: view, rearrange, merge, split, convert, compress,
protect, watermark, number and print PDF files, with the price of a print job worked
out as you go.

Design & development: **Jaafer Sabah**

## Setting up

Python 3.13 on Windows, then the exact library versions the program is tested
with:

    python -m pip install -r requirements.txt

They are pinned on purpose; see the note at the top of `requirements.txt`
before moving any of them.

## Running

    python main.py

Opened with files (`python main.py file.pdf`), or with `--convert` /
`--combine` followed by files, as the Explorer menu entries do.

## Tests

    python -m pytest tests/

About eight minutes. Some tests ask the printers installed on this machine and
are skipped where there are none; nothing is ever printed. Any script run by
hand against the program should set `PDFMANAGER_SANDBOX` to a folder of its
own, or it writes the real settings and error log.

## Building a release

1. Raise the number in `version.txt`.
2. Add a What's New entry at the top of `RELEASES` in `ui/whats_new_history.py`.
3. Run the tests.
4. Build the program:

       python -m PyInstaller PDF_Manager_Pro.spec --noconfirm --clean

5. Build the installer (Inno Setup 6):

       "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build_installer.iss

   The installer is written to `Output\PDF_Manager_Pro_Installer.exe`.
6. Commit, and tag the version: `git tag -a vX.Y`.
7. Publish the installer as a release named after the tag. The Update button
   in every installed copy looks at the newest release, and needs the installer
   under exactly this name:

       gh release create vX.Y Output/PDF_Manager_Pro_Installer.exe --repo jaafer12/pdf-manager-pro

## Libraries

PyMuPDF is used under the AGPL and PyQt6 under the GPL.

## Where things are

| Folder | What is in it |
|---|---|
| `core/` | The work itself: PDF operations, printing, pricing, conversion, password-protected files, backups |
| `ui/` | The windows. `main_window.py` is split into `window_*.py` parts; the print window into `print_*.py` |
| `tests/` | The test suite |

Settings, the error log (`crash.log`) and the backups of files saved over live
in `%LOCALAPPDATA%\PDFManagerPro`.
