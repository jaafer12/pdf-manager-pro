# -*- coding: utf-8 -*-
"""
Entry point for the PDF Manager application.

Design & development: Jaafer Sabah
"""

import os
import sys

project_dir = os.path.dirname(os.path.abspath(__file__))
if project_dir not in sys.path:
    sys.path.insert(0, project_dir)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtCore import QObject, Qt, pyqtSignal, QTimer, QElapsedTimer

# ui.main_window pulls in PyMuPDF and the whole widget tree. Importing it lazily
# inside main() lets the splash screen paint first, so startup feels immediate.

from version import APP_VERSION

IPC_NAME = "PDFManagerPro_IPC"
MUTEX_NAME = "PDFManagerPro_SingleInstance_v3"

# Windows launches the shell verb once per selected file, so several processes
# start within milliseconds of each other. Wait this long for the first one to
# publish its IPC server before giving up and becoming a second window.
HANDOFF_TIMEOUT_MS = 12000

# A handed-over message ends with this, and is answered with RECEIVED.
END_OF_MESSAGE = b"\x00"
RECEIVED = b"RECEIVED"
ACK_WAIT_MS = 3000


def get_resource_path(relative_path):
    """Resolve a bundled asset both when frozen and when run from source."""
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


# QtNetwork drives the single-instance IPC. If it is ever missing from a build
# the app must still start, just without the "reuse the running window" feature.
try:
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    HAS_QT_NETWORK = True
except ImportError:
    QLocalServer = QLocalSocket = None
    HAS_QT_NETWORK = False


# ---------------------------------------------------------------------------
# Single instance
# ---------------------------------------------------------------------------
def claim_primary_slot():
    """Atomically decide which process owns the UI.

    Returns the mutex handle when this process is the primary one, or False when
    another process already holds it. A named mutex settles the race that a
    "try to connect to the server" check cannot: at startup no server exists
    yet, so every process would consider itself primary and open its own window.
    """
    if sys.platform != "win32":
        return None  # other platforms fall back to the connect probe below

    import ctypes
    from ctypes import wintypes

    ERROR_ALREADY_EXISTS = 183
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return False
    return handle


def forward_to_primary(args, timeout_ms=HANDOFF_TIMEOUT_MS):
    """Hand our arguments to the already-running window.

    The primary may still be starting up, so keep retrying until its server
    appears instead of assuming it is ready right now.
    """
    if not HAS_QT_NETWORK:
        return False

    payload = "|||".join(args).encode("utf-8") if args else b"WAKEUP"
    clock = QElapsedTimer()
    clock.start()

    # Windows will not let the running window pull itself to the front unless a
    # process that already holds the foreground says it may. We were just
    # launched by the user, so that process is us.
    from core.window_raise import allow_foreground
    allow_foreground()

    # The message ends with END_OF_MESSAGE and the running window answers
    # RECEIVED once it has all of it. Writing and hanging up at once lost the
    # message whenever the window had not yet taken the connection: sixty
    # pictures sent together made a PDF of 41, though every copy had reported
    # its picture handed over. So the copy waits for the answer, and sends
    # again if none comes.
    message = payload + END_OF_MESSAGE
    written = False
    while clock.elapsed() < timeout_ms:
        sock = QLocalSocket()
        sock.connectToServer(IPC_NAME)
        if sock.waitForConnected(300):
            allow_foreground()
            sock.write(message)
            sock.waitForBytesWritten(1000)
            written = True
            answer = b""
            while sock.waitForReadyRead(ACK_WAIT_MS):
                answer += sock.readAll().data()
                if RECEIVED in answer:
                    sock.disconnectFromServer()
                    return True
            sock.abort()
        QThreadSleep(120)
    # Sent but never answered: most likely it did arrive, and opening a second
    # window over the first would be worse than a file that went missing.
    return written


def QThreadSleep(ms):
    """Small blocking pause that does not need a running event loop."""
    from PyQt6.QtCore import QThread

    class _S(QThread):
        @staticmethod
        def nap(msec):
            QThread.msleep(msec)

    _S.nap(ms)


class SingleInstanceReceiver(QObject):
    files_received = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.server = QLocalServer() if HAS_QT_NETWORK else None
        if self.server:
            self.server.newConnection.connect(self.handle_connection)

    def start(self):
        if not self.server:
            return
        QLocalServer.removeServer(IPC_NAME)
        self.server.listen(IPC_NAME)

    def stop(self):
        if self.server:
            self.server.close()

    def handle_connection(self):
        """Take every copy that has connected, and read each to the end.

        Measured with sixty copies started together, as Explorer starts them
        for sixty pictures: every one reported its picture handed over, and
        the PDF had 39 pages. Twenty times the copy had written its picture
        and gone before it was read, and waiting for data on a connection
        already closed says there is none -- so it was never read, though it
        was there. Three more times, several copies connected at once and the
        server was told once, and only one of them was taken.
        """
        while self.server.hasPendingConnections():
            conn = self.server.nextPendingConnection()
            if conn is None:
                break
            self._read_to_the_end(conn)

    def _read_to_the_end(self, conn):
        """Collect one copy's message, answer it, and pass it on once."""
        data = bytearray()
        finished = []

        def deliver():
            if finished:
                return
            finished.append(True)
            message = bytes(data).split(END_OF_MESSAGE)[0]
            decoded = message.decode("utf-8", "replace")
            if decoded:
                self.files_received.emit(decoded.split("|||"))

        def read():
            data.extend(conn.readAll().data())
            if END_OF_MESSAGE in data and not finished:
                # All of it is here: say so, so the copy can go.
                conn.write(RECEIVED)
                conn.flush()
                deliver()

        def gone():
            read()
            deliver()           # a copy of an older version sends no ending
            conn.deleteLater()

        conn.readyRead.connect(read)
        conn.disconnected.connect(gone)
        read()                  # what arrived before anything was connected
        if conn.state() != QLocalSocket.LocalSocketState.ConnectedState:
            gone()              # and the copy may already have gone


IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp")

DRIVE_REMOTE = 4

# How long to wait after the last file arrives before acting on the batch.
OPEN_WAIT_MS = 700
VERB_WAIT_MS = 1600


def link_path_is_safe(path: str) -> bool:
    """Whether a pdfmanager:// link may open this path.

    The link is there for the Chrome extension, which sends the PDF it has
    just downloaded. Any web page can send one too, though, and a link to
    \\\\server\\share\\x.pdf made Windows reach out to that server -- handing
    it the user's sign-in -- the moment the path was looked at. So a link is
    only taken for a PDF on a drive of this computer, and that is settled
    from the text alone, before anything touches the path.
    """
    if not path or not path.lower().endswith(".pdf"):
        return False
    normal = path.replace("/", "\\")
    if normal.startswith("\\\\"):              # \\server\share, \\?\, \\.\
        return False
    if len(normal) < 3 or normal[1] != ":" or normal[2] != "\\" \
            or not normal[0].isalpha():
        return False                           # not C:\... -- relative, odd
    if ".." in normal.split("\\"):
        return False
    if sys.platform == "win32":
        try:
            import ctypes
            kind = ctypes.windll.kernel32.GetDriveTypeW(normal[:3])
        except Exception:
            return False
        if kind == DRIVE_REMOTE:               # a mapped network drive
            return False
    return True


class FileBuffer(QObject):
    """Collects paths arriving from several shell invocations into one batch."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.buffer = []
        self.mode = None
        self._merge_dialog = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        # Separate process launches can be a few hundred ms apart, so give the
        # batch a moment to fill before acting on it.
        self.timer.setInterval(OPEN_WAIT_MS)
        self.timer.timeout.connect(self.process_buffer)

    def add_files(self, new_args):
        if not new_args:
            return

        # Un-minimise, raise and focus. Doing this by hand rather than through
        # showMaximized() keeps a window the user had restored at its own size.
        # Once per batch: it takes 0.1 to 0.3 s, and with sixty pictures
        # arriving one by one that was most of the time the window spent
        # unable to take the next one.
        from core.window_raise import bring_to_front
        window = self.window
        if not self.timer.isActive():
            bring_to_front(window)

        if new_args == ["WAKEUP"]:
            return

        import urllib.parse
        parsed_files = []
        for arg in new_args:
            if arg.startswith("pdfmanager://"):
                parsed = urllib.parse.urlparse(arg)
                query = urllib.parse.parse_qs(parsed.query)
                if "path" in query and link_path_is_safe(query["path"][0]):
                    parsed_files.append(query["path"][0])
            else:
                parsed_files.append(arg)

        if not parsed_files:
            return

        if parsed_files[0] in ("--combine", "--convert") \
                and parsed_files[1:2] == ["--all"]:
            # The whole selection in one piece (core/shell_drop.py): nothing
            # more is coming, so there is nothing to wait for.
            mode = parsed_files[0]
            files = [f for f in parsed_files[2:] if os.path.exists(f)]
            if files:
                QTimer.singleShot(0, lambda: self._act(files, mode))
            return

        if parsed_files[0] in ("--combine", "--convert"):
            self.mode = parsed_files[0]
            new_files = parsed_files[1:]
        else:
            new_files = parsed_files

        for f in new_files:
            if os.path.exists(f) and f not in self.buffer:
                self.buffer.append(f)

        # Explorer starts one copy of the program per file chosen, and on a
        # busy machine they can come more than 0.7 s apart: sixty pictures
        # would then become two PDFs. A file opened on its own still opens
        # without the longer wait.
        self.timer.setInterval(VERB_WAIT_MS if self.mode else OPEN_WAIT_MS)
        self.timer.start()

    def process_buffer(self):
        if not self.buffer:
            return

        files, mode = self.buffer, self.mode
        self.buffer, self.mode = [], None
        self._act(files, mode)

    def _act(self, files, mode):
        """Do what was asked with these files."""
        # Explorer starts one copy of the program for each file chosen, and
        # the copies hand their files over in whatever order they happen to
        # start. Twelve pictures, 1 to 12, became a PDF of 2, 10, 7, 9, 8, 5,
        # 1, 3, 12, 11, 4, 6. They are taken in the order of their names.
        from utils import in_name_order
        files = in_name_order(files)

        if mode == "--combine":
            self._open_merge_dialog(files)
        elif mode == "--convert":
            # Every selected image becomes ONE PDF, matching what dropping the
            # same files on the window does. Previously this opened a dialog
            # per shell invocation, which produced one window per image.
            images = [f for f in files if f.lower().endswith(IMAGE_EXTS)]
            pdfs = [f for f in files if f.lower().endswith(".pdf")]
            if images:
                self.window.convert_dropped_images(images)
            for f in pdfs:
                self.window.open_file(f)
        else:
            for filepath in files:
                if filepath.lower().endswith(".pdf"):
                    self.window.open_file(filepath)
                elif filepath.lower().endswith(IMAGE_EXTS):
                    self.window.convert_dropped_images([filepath])

    def _open_merge_dialog(self, files):
        from ui.merge_dialog import MergeDialog

        # Merge is already open: these join the cards in it. A second window
        # on top of the first looked like half the files had gone missing.
        if self._merge_dialog is not None:
            self._merge_dialog.add_files(files)
            return

        # Go through the dialog's own API so the cards get thumbnails, page
        # counts and a suggested destination like any other added file.
        dialog = MergeDialog(self.window, initial_files=files)
        self._merge_dialog = dialog
        try:
            dialog.exec()
        finally:
            self._merge_dialog = None
        dialog.deleteLater()


# ---------------------------------------------------------------------------
def main():
    # Explorer's right-click commands: collect the files it is holding, before
    # Qt is loaded, and go on as if they had been on the command line.
    from core import shell_drop
    failed = None
    try:
        args = shell_drop.command_line(sys.argv[1:])
    except Exception as e:
        args, failed = [], e

    # A Qt application must exist before any QLocalSocket is created.
    app = QApplication(sys.argv)
    app.setApplicationName("PDF Manager Pro")
    app.setOrganizationName("PDFManagerPro")
    app.setWindowIcon(QIcon(get_resource_path("icon.ico")))
    app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    # Before anything else: an unhandled exception inside a Qt slot otherwise
    # terminates the process with no message at all, which is what "the window
    # just disappeared" looks like from the outside.
    from core import crash_guard
    crash_guard.install()
    if failed is not None:
        crash_guard.note("taking the files from Explorer", failed)

    owns_slot = claim_primary_slot()
    if owns_slot is False:
        # Another process owns the window; hand our files over and step aside.
        if forward_to_primary(args):
            sys.exit(0)
        # The owner vanished without releasing the mutex — carry on as primary.
    elif owns_slot is None and forward_to_primary(args, timeout_ms=600):
        # No mutex support: fall back to a plain connect probe.
        sys.exit(0)

    # Start listening immediately, long before the window is built, so a sibling
    # process launched microseconds later finds a server to hand its file to.
    receiver = SingleInstanceReceiver()
    receiver.start()
    early = []
    receiver.files_received.connect(early.append)

    font = QFont("Segoe UI", 10)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)

    import ui.styles as styles
    styles.load_saved_theme()
    app.setStyleSheet(styles.get_main_stylesheet())

    from ui.splash import StartupSplash
    splash = StartupSplash(version=APP_VERSION)
    splash.show()
    splash.status("Starting up...")

    from ui.main_window import MainWindow
    splash.status("Loading workspace...")
    window = MainWindow()

    from shortcut_fixer import UniversalShortcutFilter
    shortcut_filter = UniversalShortcutFilter(window)
    app.installEventFilter(shortcut_filter)
    window._shortcut_filter = shortcut_filter  # keep a strong reference

    # Point the guard at the window so its dialogs are parented correctly.
    crash_guard.install(parent_getter=lambda: window)

    # Printer preferences the print window swaps for a moment to hand Qt the
    # choices made in Printer Settings. Should the program have died inside
    # that moment, they are put back now.
    try:
        from core import printer_settings
        printer_settings.recover()
    except Exception as e:
        crash_guard.note("restoring printer preferences", e)

    # The program always starts empty. Anything an older version left behind
    # is cleared rather than reopened.
    if not args:
        try:
            window.forget_session()
        except Exception as e:
            crash_guard.note("clearing the previous session", e)

    splash.status("Ready")
    window.showMaximized()
    splash.finish_after(window, 900)

    from core import app_settings
    settings = app_settings.settings()
    if settings.value("app_version", "1.0") != APP_VERSION:
        def _show_whats_new():
            from ui.whats_new_dialog import WhatsNewDialog
            WhatsNewDialog(window).exec()
            settings.setValue("app_version", APP_VERSION)
        QTimer.singleShot(1100, _show_whats_new)

    # Only the installed program asks; a copy run from the source does not.
    if getattr(sys, "frozen", False):
        QTimer.singleShot(4000, window.look_for_update)

    # Hand everything collected during startup to the real buffer.
    file_buffer = FileBuffer(window)
    try:
        receiver.files_received.disconnect()
    except TypeError:
        pass
    receiver.files_received.connect(file_buffer.add_files)

    # Each as it came: a command with its files must not be mixed up with a
    # file that was merely opened at the same moment.
    for batch in [list(args)] + early:
        file_buffer.add_files(batch)

    ret = app.exec()
    # Taken off before anything is torn down. Left on, Qt still offered it
    # the last events of the program after Python had shut down, and the
    # program ended in an access violation inside sip: 135 of them in two
    # months in this machine's event log, all but a handful at one address.
    app.removeEventFilter(shortcut_filter)
    receiver.stop()
    sys.exit(ret)


if __name__ == "__main__":
    main()
