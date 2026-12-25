# -*- coding: utf-8 -*-
"""
Updating from inside the program. The page asked is a small server on this
machine; nothing here goes to the internet and no installer is ever run.

Design & development: Jaafer Sabah
"""
import hashlib
import http.server
import json
import os
import threading

import pytest
from PyQt6.QtCore import QEventLoop, QTimer

from core import updates

BODY = b"installer " * 200_000


def settle(ms=300):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(true, tries=60):
    for _ in range(tries):
        if true():
            return
        settle(50)
    raise AssertionError("it never happened")


@pytest.fixture
def page(monkeypatch):
    """A stand-in for GitHub. Change .answer or .body to have it misbehave."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            state.asked.append(dict(self.headers))
            body = state.body if self.path.endswith(".exe") else (
                json.dumps(state.answer).encode())
            self.send_response(state.status)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:%d/" % server.server_port

    class state:
        asked, body, status = [], BODY, 200
        answer = {"tag_name": "v99.1", "body": "- New things", "assets": [{
            "name": updates.INSTALLER, "size": len(BODY),
            "digest": "sha256:" + hashlib.sha256(BODY).hexdigest(),
            "browser_download_url": root + "v99.1/" + updates.INSTALLER}]}
    monkeypatch.setattr(updates, "LATEST", root + "latest")
    monkeypatch.setattr(updates, "DOWNLOADS", root)
    yield state
    server.shutdown()
    server.server_close()
    updates.clear()


def test_versions_are_compared_as_numbers():
    assert updates.is_newer("9.10", "9.9") and updates.is_newer("10.0", "9.9")
    assert not updates.is_newer("9.7", "9.7") and not updates.is_newer("9.6", "9.7")


def test_the_installer_arrives_whole(page):
    seen = []
    release = updates.latest()
    path = updates.download(release, lambda got, total: seen.append((got, total)))
    assert release.version == "99.1"
    assert open(path, "rb").read() == BODY
    assert seen[-1] == (len(BODY), len(BODY))


def test_nothing_about_the_person_is_sent(page):
    updates.latest()
    assert set(page.asked[0]) <= {"Accept-Encoding", "Host", "User-Agent",
                                  "Connection"}
    assert page.asked[0]["User-Agent"] == "PDF-Manager-Pro"


@pytest.mark.parametrize("body", [BODY[:-5], b"X" + BODY[1:]],
                         ids=["cut short", "changed"])
def test_a_damaged_download_is_thrown_away(page, body):
    release = updates.latest()
    page.body = body
    with pytest.raises(updates.UpdateError, match="damaged"):
        updates.download(release)
    assert os.listdir(updates._folder()) == []


@pytest.mark.parametrize("change", [
    {"digest": None}, {"name": "other.exe"},
    {"browser_download_url": "https://example.com/" + updates.INSTALLER}])
def test_an_installer_that_cannot_be_trusted_is_refused(page, change):
    page.answer["assets"][0].update(change)
    with pytest.raises(updates.UpdateError):
        updates.latest()


def test_no_internet_is_said_plainly(monkeypatch):
    monkeypatch.setattr(updates, "LATEST", "http://127.0.0.1:1/")
    with pytest.raises(updates.UpdateError, match="internet"):
        updates.latest()


def test_saying_no_to_windows_is_not_an_error(monkeypatch):
    def refuse(_path, arguments):
        raise OSError(22, "cancelled", None, 1223)
    monkeypatch.setattr(os, "startfile", refuse, raising=False)
    assert updates.install("x.exe") is False


def test_the_new_copy_does_not_inherit_this_one(monkeypatch):
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "here")
    seen = []
    monkeypatch.setattr(os, "startfile", lambda path, arguments: seen.append(
        (arguments, "_PYI_APPLICATION_HOME_DIR" in os.environ)), raising=False)
    assert updates.install("x.exe") is True
    assert "/SILENT" in seen[0][0] and "/RELAUNCH=1" in seen[0][0]
    assert seen[0][1] is False


# ============================================================ the window
@pytest.fixture
def dialog(qapp, fresh_window, page, monkeypatch):
    from ui.update_dialog import UpdateDialog
    started = []
    monkeypatch.setattr(updates, "install",
                        lambda path: started.append(path) or True)
    window = UpdateDialog(fresh_window)
    window.started = started
    window.show()
    yield window
    window.close()


def test_one_press_downloads_and_starts_the_installer(dialog):
    until(lambda: dialog.release)
    assert dialog.title.text() == "Version 99.1 is ready"
    assert "New things" in dialog.notes.toPlainText()
    dialog.btn_go.click()
    until(lambda: dialog.started)
    assert dialog.installing and not dialog.isVisible()


def test_it_says_when_there_is_nothing_newer(dialog, page):
    page.answer["tag_name"] = "v1.0"
    dialog.release = None
    dialog.check()
    until(lambda: "newest" in dialog.title.text())
    assert not dialog.btn_go.isVisible()


def test_a_failure_can_be_tried_again(dialog, page):
    until(lambda: dialog.release)
    page.body = b"broken"
    dialog.btn_go.click()
    until(lambda: dialog.btn_go.text() == "Try Again")
    page.body = BODY
    dialog.btn_go.click()
    until(lambda: dialog.started)


def test_unsaved_work_stops_the_update(qapp, fresh_window, dialog, multipage_pdf):
    until(lambda: dialog.release)
    fresh_window.open_file(multipage_pdf)
    settle()
    fresh_window.pdf_doc.rotate_pages([0], 90)
    dialog.btn_go.click()
    until(lambda: dialog.btn_go.isVisible())
    assert not dialog.started and dialog.isVisible()


def test_the_sidebar_lights_up_for_a_new_version(qapp, fresh_window, page):
    button = fresh_window.sidebar.btn_update
    page.answer["tag_name"] = "v1.0"
    fresh_window.look_for_update()
    settle(500)
    assert button.text().strip() == "Check for Updates"
    page.answer["tag_name"] = "v99.1"
    fresh_window.look_for_update()
    until(lambda: button.property("ready"))
    assert button.text().strip() == "Update to 99.1"


def test_the_release_page_gets_this_versions_notes():
    from ui.whats_new_history import notes
    from version import APP_VERSION
    assert "- The program updates itself:" in notes("9.7")
    assert notes(APP_VERSION)
