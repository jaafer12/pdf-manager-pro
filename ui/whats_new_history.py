# -*- coding: utf-8 -*-
"""
What changed in every version, newest first, for the What's New window.

Each release is (version, date, in one line, changes) and each change is
(kind, title, text). Which version a change came in was taken from the git
tags from 7.5 on, and before that from the record of the work itself.

A new release goes at the top; the window needs nothing else.

Design & development: Jaafer Sabah
"""

NEW, BETTER, FIXED = "new", "better", "fixed"

RELEASES = [
    ("9.8", "2026-12-25", "Both sides cannot be missed", [
        (BETTER, "Both sides has a color of its own",
         "In the print window, Both sides turns solid teal when chosen, and so does the Print button."),
        (BETTER, "The Print button says what it will do",
         "It reads Print one side or Print both sides, and is always in view."),
    ]),
    ("9.7", "2026-12-25", "Page numbers, blank pages, and updates by a button", [
        (NEW, "The program updates itself",
         "Check for Updates is in the sidebar and turns purple when a new version is out. One press downloads it, installs it and opens the program again."),
        (NEW, "Page Numbers",
         "A new tool in the sidebar (Ctrl+H). Choose the place, style and size, the page to start on and the first number, and see it on the page. The numbers go in a new file; yours stays as it is."),
        (NEW, "Numbers on the outside edge",
         "Right on odd pages and left on even ones, for books printed on both sides."),
        (NEW, "Blank Page in Rearrange",
         "Adds an empty page of the same size after the selected one. The Insert key does it too, and right-click can put it before."),
    ]),
    ("9.6", "2026-12-24", "Moving pages in long documents", [
        (NEW, "Move pages as far as you like in Rearrange",
         "To Start, To End, Row Up and Row Down, beside Left and Right. They work on all the selected pages together."),
        (NEW, "Move to a position",
         "Select pages, type the number of the place, and press Enter."),
        (NEW, "Keys and right-click",
         "Alt with the arrows, Home or End moves the selected pages. Right-click a page for the same choices."),
        (BETTER, "Dragging scrolls sooner and faster",
         "Hold a page near the top or bottom edge. The nearer the edge, the faster it goes."),
        (FIXED, "A page dropped between two others goes there",
         "The gap between two pages did not count, and the page could end up last."),
    ]),
    ("9.5", "2026-12-24", "Copied pages stay in order", [
        (FIXED, "Copy Page keeps the order in Rearrange",
         "Copying pages 1, 2 and 3 gave 1 1 2 2 3 3. The copies now go in together after the last page you chose: 1 2 3 1 2 3. They are left selected, so you can move them at once."),
        (FIXED, "Dragging with Ctrl makes a real copy",
         "The page looked copied, but Apply Changes stopped with an error."),
        (FIXED, "Reset All takes the copies away",
         "Copied and added pages were left at the end of the list."),
    ]),
    ("9.4", "2026-12-24", "Right-click takes every file, and every window redrawn", [
        (FIXED, "Right-click takes all the files you chose",
         "Combine and Convert to PDF, chosen by right-click in Windows, could leave files out, open two windows, or do nothing with more than 15 files. Now they take the whole selection at once, however many there are."),
        (NEW, "Right-click Convert to PDF for more pictures",
         "It is there for BMP, WEBP, TIFF and GIF too, not only JPG and PNG."),
        (NEW, "What changed in each version",
         "This window lists every version with its date. Choose one on the left to see what it brought."),
        (BETTER, "Every window in one style",
         "Merge, Convert, Split, Watermark, Protect, Compress, Rearrange, Price and About now look like the print window: tools at the top, your files in the middle, the main button at the bottom right."),
        (FIXED, "Protect shows its boxes again",
         "The password boxes were squeezed flat and the button had no words on it. The window now also shows the file, says when the two passwords differ, and can show what you typed."),
        (FIXED, "Changing the theme can no longer close the program",
         "It could end without a word if a window had been closed a moment before."),
        (FIXED, "Enter presses the main button",
         "In Merge, Convert, Rearrange and others it pressed the first button of the window, such as Add Files."),
        (BETTER, "Compress explains the choices",
         "The three levels are cards that say what each one does."),
        (BETTER, "Choose Pages has clear ticks",
         "A purple tick sits on each page you keep, and the others are faded."),
    ]),
    ("9.3", "2026-12-24", "A new print window and sharper drawing", [
        (BETTER, "A new print window",
         "Every setting is in view on one page, with the chosen answer lit. Color or black and white is asked outright."),
        (FIXED, "The line beside Print is right",
         "It follows the number of copies as you change it, and counts real sheets when printing on both sides."),
        (BETTER, "Sharp on every screen",
         "Pages, thumbnails and icons are drawn at the screen's own resolution instead of being stretched."),
        (BETTER, "A tidier main window",
         "The place you are in is lit in the sidebar, and recent files fill the width with larger pictures."),
    ]),
    ("9.2", "2026-12-23", "A5 from the right tray, and no crash on closing", [
        (FIXED, "A5 comes from the tray that holds A5",
         "On HP PageWide printers, choosing A5 still pulled A4 from Tray 2. Paper is now taken from whichever tray holds it."),
        (FIXED, "No more crash on closing",
         "Closing the program often ended in a Windows crash report. It now ends cleanly."),
        (FIXED, "Printer Settings leaves the orientation alone",
         "One visit there switched Auto to Portrait for the files that followed. Pressing Print twice no longer prints twice."),
        (FIXED, "Pictures to PDF come out upright",
         "WEBP, TIFF and gray JPEG photos no longer lie on their side, and one bad picture no longer stops the rest."),
        (BETTER, "Compress makes scans smaller",
         "Choose Lossless, Balanced or Smallest. A 3.0 MB scan became 1.8 or 0.4 MB."),
        (BETTER, "Clearer windows and plainer words",
         "About forty messages were rewritten in plain English, and large drawings use far less memory."),
    ]),
    ("9.1", "2026-10-14", "Several pages to a sheet start in the usual order", [
        (BETTER, "Multiple starts with Page order: Vertical",
         "Down the first column, then the next. Horizontal is still there, and your own choice is remembered."),
    ]),
    ("9.0", "2026-10-13", "A3 and A5 at the right size", [
        (FIXED, "A3 and A5 print at the right size",
         "A3 came out small and A5 was cut off, because the page was fitted to the paper chosen before. Every paper now uses its own printable area."),
    ]),
    ("8.9", "2026-10-09", "Saving to other drives", [
        (FIXED, "Files on a USB stick or drive D: save again",
         "Save failed for every file that was not on drive C:."),
    ]),
    ("8.8", "2026-09-29", "Pictures in order, and a true print preview", [
        (FIXED, "Pictures turned into a PDF stay in order",
         "Pictures chosen in Windows came out in a random order. They now follow their names, with 2 before 10."),
        (FIXED, "Reverse pages keeps every sheet right",
         "It also works on both sides and with several pages to a sheet."),
        (FIXED, "The preview shows what the paper will get",
         "Actual size, Shrink, Custom and Landscape now match the printed page."),
        (FIXED, "A page that cannot be drawn no longer closes the program",
         "The preview says what went wrong and everything else carries on."),
    ]),
    ("8.7", "2026-09-29", "Tidier saving", [
        (BETTER, "No more .bak files beside your PDFs",
         "Backups are kept in the program's own folder. Open them with File > Open Backups Folder."),
        (FIXED, "The status bar tells the truth after saving",
         "Page count and size follow every edit and every save."),
        (BETTER, "Save As starts at your file",
         "It opens beside the file, under its name, and Find then searches the new file."),
    ]),
    ("8.6", "2026-09-28", "Faster Rearrange and Merge", [
        (BETTER, "Rearrange opens at once",
         "Pictures fill in while you work. Rotate and Reset All are instant, and the Delete key works."),
        (FIXED, "Rearrange keeps the document safe",
         "The main window can no longer change the file behind it."),
        (NEW, "Merge keeps bookmarks",
         "They point to the right pages, and each file can have a bookmark of its own."),
        (NEW, "Choose Pages shows the pages",
         "Click a page to leave it out or put it back, or use All, None, Odd and Even."),
    ]),
    ("8.5", "2026-09-28", "Fixes across the tools", [
        (FIXED, "Convert: drag pictures into order",
         "Dragging a picture to a new place did nothing before."),
        (FIXED, "Watermarks are sharp, and right on turned pages",
         "Text is four times sharper and sits exactly where the preview shows it."),
        (FIXED, "Search highlights on turned pages",
         "The yellow mark now sits on the word."),
        (BETTER, "Protect saves beside your file",
         "It suggests a name and asks before replacing a file."),
    ]),
    ("8.4", "2026-09-28", "Merge and Rearrange fixes", [
        (FIXED, "Merge: drag a card to change the order",
         "Cards now move to where you drop them."),
        (BETTER, "Merge says at once when a file cannot be used",
         "The card says Password protected or Cannot be read, and Cancel really stops a merge."),
        (FIXED, "Undo takes back everything done in Rearrange",
         "Added and copied pages are included, in one step."),
        (FIXED, "Photos added in Rearrange fit the page",
         "A photo no longer becomes a page a meter wide."),
    ]),
    ("8.3", "2026-09-28", "Files with a password", [
        (FIXED, "A protected file keeps its password when saved",
         "Saving used to remove it without saying so."),
        (BETTER, "Every tool works on a file opened with its password",
         "Split, Merge, Convert, Compress and the rest used to stop with an error."),
        (FIXED, "Extract Text and Convert use what is on screen",
         "Pages you had deleted were still included."),
    ]),
    ("8.2", "2026-09-27", "Print window fixes", [
        (FIXED, "Current page prints the page you are on",
         "It always printed page 1."),
        (FIXED, "Two sides by hand with an odd number of sheets",
         "Every back now lands on its own sheet."),
        (FIXED, "Landscape from Page Setup is kept",
         "It was undone when the job was sent."),
    ]),
    ("8.1", "2026-09-26", "Recent files never hold you up", [
        (FIXED, "No more freeze from a file on another computer",
         "A shared folder that was switched off could hold the program for 48 seconds at start."),
        (FIXED, "Recent files on a USB stick are kept",
         "They stay in the list, marked Not found, until the stick is back."),
    ]),
    ("8.0", "2026-09-26", "Printer Settings are really used", [
        (FIXED, "Printer Settings are really used",
         "Paper type, quality and tray chosen there now reach the printer."),
        (BETTER, "Follows the printer's Windows preferences",
         "The print window opens on the color, sides and paper set there."),
    ]),
    ("7.9", "2026-09-23", "A cleaner home screen", [
        (BETTER, "A cleaner home screen",
         "Recent files are cards showing the first page, and the tools are in the sidebar alone."),
        (NEW, "Watermark with a live preview",
         "See the page with your watermark on it as you type."),
        (BETTER, "Split says what it will make",
         "How many files, and their names, before anything is written."),
        (BETTER, "Selected pages stay readable",
         "A purple frame instead of a blue wash over the page."),
        (BETTER, "Print window: pages come first",
         "The paper is named the same way everywhere: A4 · 210 × 297 mm."),
        (BETTER, "Smaller touches",
         "Every tool fits in the sidebar, and Merge says Move Left and Move Right."),
    ]),
    ("7.8", "2026-09-23", "Shortcuts on the Arabic keyboard", [
        (FIXED, "Every shortcut works on the Arabic keyboard",
         "Ctrl+F, Ctrl+G and Ctrl+Y did nothing there, and Shift was ignored."),
    ]),
    ("7.7", "2026-09-23", "Safer closing, better search", [
        (FIXED, "Closing could still lose your changes",
         "If a save fails, the document now stays open with everything in it."),
        (FIXED, "Search finds pages where they are now",
         "It reads the document on screen, not the saved file."),
        (FIXED, "F3 works while searching",
         "Two parts of the program claimed the same key, so neither answered."),
    ]),
    ("7.6", "2026-09-23", "Tools that use your latest changes", [
        (FIXED, "About and Compress stopped with an error",
         "Every menu item is now tested before each release."),
        (FIXED, "Split, Compress, Protect and Watermark include your changes",
         "They offer to save first instead of quietly using the old file."),
    ]),
    ("7.5", "2026-09-23", "The print window remembers your paper", [
        (FIXED, "Landscape no longer changes which pages print",
         "The two choices were tied together by mistake."),
        (NEW, "The paper you chose is remembered",
         "For each printer, even after the program is closed."),
        (NEW, "The sheet is named under the preview",
         "For example A5 · 148 × 210 mm · Portrait."),
        (BETTER, "Editing a long document is much faster",
         "Turning a page of a 150-page scan went from three seconds to an eighth of one."),
        (NEW, "Help > Open Error Log",
         "Opens the record of anything that went wrong."),
        (FIXED, "Your settings are left alone by the program's own tests",
         "They used to write into your recent files and error log."),
    ]),
    ("7.4", "2026-09-15", "The paper you ask for", [
        (FIXED, "Choosing A3 or A5 and still getting A4",
         "The printer is now asked before printing, and the window says so if it would use another sheet."),
        (FIXED, "A5 was refused on printers that can print it",
         "Windows now decides, not a guess."),
    ]),
    ("7.3", "2026-09-14", "No more sudden closing", [
        (FIXED, "The program closing itself with no message",
         "Editing a long document could end it on the spot."),
        (FIXED, "The document is no longer read and changed at once",
         "Thumbnails and edits now take turns."),
    ]),
    ("7.2", "2026-09-13", "Undo and page numbers", [
        (FIXED, "Undo can take back a deleted page",
         "Everything done in one visit to Rearrange is one step."),
        (FIXED, "Printing a page you did not ask for",
         "A wrong page number used to print page 1. Now the window says what is wrong."),
    ]),
    ("7.1", "2026-09-12", "True landscape", [
        (FIXED, "Landscape came out upright",
         "Four printers ignored the way the sheet was turned. All of them follow it now."),
    ]),
    ("7.0", "2026-09-11", "A3 where the driver hides it", [
        (FIXED, "No A3 on a printer that prints A3",
         "Common sizes a driver leaves out are added to the list and checked when chosen."),
    ]),
    ("6.9", "2026-09-09", "A failed save keeps your work", [
        (FIXED, "A failed save could take your work with it",
         "The document stays open with every edit, and the message says what to do."),
    ]),
    ("6.8", "2026-09-08", "Adding pages in Rearrange", [
        (FIXED, "Adding pages in Rearrange did nothing",
         "Added pages now count as a change and are kept."),
    ]),
    ("6.7", "2026-09-03", "Printing on both sides", [
        (BETTER, "Both sides is much easier to choose",
         "One side or Both sides, right beside Copies."),
        (NEW, "Both sides on a printer that cannot do it itself",
         "The job prints in two passes, with a picture showing how to put the paper back."),
    ]),
    ("6.6", "2026-09-02", "Faster printing", [
        (BETTER, "Printing is four times faster",
         "A 23-page job went from 13 seconds to 3.3, and the button counts the sheets."),
    ]),
    ("6.5", "2026-09-01", "Your own default printer", [
        (NEW, "The program has its own default printer",
         "Every print window opens on it. The Windows default is not touched."),
    ]),
    ("6.4", "2026-09-01", "Clearer errors", [
        (FIXED, "An error box when the print window opens",
         "The preview now waits until the window is ready."),
        (BETTER, "An error says where it happened",
         "The message names the file and the line."),
    ]),
    ("6.3", "2026-09-01", "Full-size pages", [
        (FIXED, "The page printed small in a corner of the sheet",
         "The real cause: the page was measured for the screen, not for the printer."),
    ]),
    ("6.2", "2026-09-01", "The sheet follows the printer", [
        (FIXED, "The sheet follows the printer you pick",
         "An A4 printer could still be sent a photo printer's postcard page."),
    ]),
    ("6.1", "2026-09-01", "Know before you print", [
        (NEW, "The print window says what it is about to do",
         "For example: 2 pages on 1 sheet · 9 to a sheet · 3 copies."),
        (NEW, "Every print job is written down",
         "Printer, paper, pages and copies are kept in the log."),
    ]),
    ("6.0", "2026-09-01", "Inside the program", [
        (BETTER, "The print window's code was put in order",
         "Nothing changes on screen. It makes later fixes safer."),
    ]),
    ("5.9", "2026-09-01", "Inside the program", [
        (BETTER, "The code for colors and styles was divided up",
         "Nothing changes on screen."),
    ]),
    ("5.8", "2026-09-01", "Inside the program", [
        (BETTER, "The two largest code files were divided up",
         "Nothing changes on screen."),
    ]),
    ("5.7", "2026-08-31", "One page to a sheet again", [
        (FIXED, "Pages printing into a corner of the sheet",
         "Multiple stayed on for the jobs that followed. Every print window now opens on Size."),
    ]),
    ("5.6", "2026-08-31", "One file, one tab", [
        (FIXED, "A file no longer opens in two tabs",
         "Its tab is brought forward instead, and its pages are priced once."),
    ]),
    ("5.5", "2026-08-31", "Copies start at one", [
        (FIXED, "The copy count no longer follows the next file",
         "Thirty copies of one file used to mean thirty of the next."),
    ]),
    ("5.4", "2026-08-30", "The price, large and first", [
        (BETTER, "A new look for the price window",
         "The figure fills the top and can be read from across the room."),
    ]),
    ("5.3", "2026-08-30", "Price window and memory", [
        (NEW, "The price has a window of its own",
         "Files, pages and the sum behind the price. It stays open while you work."),
        (FIXED, "Closing files gives the memory back",
         "Closed tabs used to stay in memory until the program was closed."),
    ]),
    ("5.2", "2026-08-29", "No surprises", [
        (FIXED, "The wheel no longer changes print settings",
         "It scrolls the panel and nothing else."),
        (BETTER, "Closing the program closes everything",
         "The next start is an empty window. Unsaved work is still asked about."),
    ]),
    ("5.1", "2026-08-29", "The print window, rebuilt", [
        (BETTER, "The print window, rebuilt",
         "Every setting under its own heading, in the order you decide them."),
        (NEW, "Reverse pages",
         "Prints from the last page to the first."),
        (NEW, "A preview you can steer",
         "Jump to the first or last sheet, and zoom in and out."),
    ]),
    ("5.0", "2026-08-29", "Nothing fails in silence", [
        (BETTER, "A crash in a printer driver leaves a trace",
         "It used to close the window with nothing written down."),
        (BETTER, "The print window stops reloading drivers",
         "Each printer is asked once and the answer kept."),
        (BETTER, "Failures no longer disappear",
         "Problems are written to the log instead of being ignored."),
    ]),
    ("4.9", "2026-08-29", "Find a file in the stack", [
        (NEW, "A red 1 on the first sheet",
         "Marks where a file starts in a printed stack. Off unless you ask for it."),
    ]),
    ("4.8", "2026-08-29", "Sides in the price", [
        (NEW, "One side or both, in the price",
         "One side costs twice as much, because it uses twice the paper."),
        (BETTER, "Collate is always available",
         "It stays on for every printer and every number of copies."),
    ]),
    ("4.7", "2026-08-29", "Collate", [
        (NEW, "Collate, in the print window",
         "Each copy prints as a complete document."),
    ]),
    ("4.6", "2026-08-29", "What the job costs", [
        (NEW, "The price at the top of the window",
         "Choose B/W or Color and see the cost of every open page."),
        (FIXED, "A minimized program comes forward with the file",
         "It used to blink in the taskbar and stay down."),
    ]),
    ("4.5", "2026-08-28", "Quick to start", [
        (BETTER, "The program opens three times faster",
         "From 1.39 seconds to 0.42."),
    ]),
    ("4.4", "2026-08-28", "Pages at a glance", [
        (NEW, "A running total of every open document",
         "Adds up the pages of all open tabs."),
        (BETTER, "Documents open at 100%",
         "Fit width and Fit page are one click away."),
    ]),
    ("4.3", "2026-08-27", "Errors you can see", [
        (FIXED, "The window no longer disappears without a word",
         "A failure shows a message and the program keeps running."),
        (BETTER, "Safer printing",
         "A job cannot be started twice, and a printer that refuses it says so."),
    ]),
    ("4.2", "2026-08-26", "The printer's own paper", [
        (NEW, "Choose the paper",
         "The list shows every size the printer supports, and the preview follows it."),
    ]),
    ("4.1", "2026-08-26", "Whole pages", [
        (FIXED, "Pages printed cropped into a corner",
         "The page is fitted to the area the printer really gives, and turned when it must be."),
    ]),
    ("4.0", "2026-08-26", "A toolbar, and English throughout", [
        (NEW, "A toolbar with real buttons",
         "Save, undo, redo, zoom and print at the top of the window."),
        (NEW, "Unsaved changes are marked",
         "A dot beside the tab's name."),
        (NEW, "The zoom is shown and can be typed",
         "With Fit width and Fit page beside it."),
        (BETTER, "Menus show their shortcuts",
         "You can see which key does what."),
    ]),
    ("3.6", "2026-08-25", "Cards in line", [
        (FIXED, "File cards stay in a row from the left",
         "A dragged card could be left alone on the far side."),
    ]),
    ("3.5", "2026-08-25", "A new Merge window", [
        (BETTER, "Merge, rebuilt",
         "Cards with previews, files dropped in, and only the pages you want from each."),
    ]),
    ("3.4", "2026-08-25", "A new Convert window", [
        (BETTER, "Convert, rebuilt",
         "Cards with previews, and PDF to pictures up to fourteen times faster."),
    ]),
    ("3.3", "2026-08-25", "Back to your file", [
        (FIXED, "Going Home no longer seems to close the file",
         "The open document has its own place in the sidebar."),
    ]),
    ("3.2", "2026-08-25", "Search and undo", [
        (NEW, "Find in the document (Ctrl+F)",
         "Every match is marked, and Enter or F3 goes to the next."),
        (NEW, "Go to a page",
         "A page box with arrows, Ctrl+G, and Page Up and Page Down."),
        (BETTER, "Real undo and redo",
         "Instant, however long the document is."),
    ]),
    ("3.1", "2026-08-25", "One version number", [
        (FIXED, "The version number is the same everywhere",
         "The installer and the program now read it from one place."),
    ]),
    ("3.0", "2026-08-25", "A new beginning", [
        (NEW, "A new design",
         "Light and dark themes, a sidebar and a home screen."),
        (NEW, "Pictures become a PDF when dropped",
         "Drop them on the window and the PDF opens."),
        (NEW, "Shortcuts on any keyboard layout",
         "They work whether the keyboard is in Arabic or English."),
        (NEW, "Designed and developed by Jaafer Sabah",
         "The name is on the start screen, in the sidebar and under About."),
    ]),
]


def notes(version):
    """One release as plain text, for its page on GitHub and the Update
    window."""
    for number, _date, line, changes in RELEASES:
        if number == version:
            return line + "\n\n" + "\n".join(
                "- %s: %s" % (title, text) for _kind, title, text in changes)
    raise KeyError(version)
