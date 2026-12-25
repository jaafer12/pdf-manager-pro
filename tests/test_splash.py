# -*- coding: utf-8 -*-
"""
The startup screen must not be a QSplashScreen.

On Windows QSplashScreen.show() takes about a second before it paints, which
was roughly three quarters of the program's whole startup time. Measured on
the built exe: 1.39 s to the first pixels with QSplashScreen, 0.42 s without.

Design & development: Jaafer Sabah
"""
import time

from PyQt6.QtWidgets import QSplashScreen, QWidget


def test_splash_is_not_a_qsplashscreen(qapp):
    from ui.splash import StartupSplash
    assert not issubclass(StartupSplash, QSplashScreen), (
        "QSplashScreen.show() costs about a second on Windows; "
        "keep the startup screen a plain widget")
    assert issubclass(StartupSplash, QWidget)


def test_splash_shows_and_paints(qapp):
    from ui.splash import StartupSplash
    splash = StartupSplash(version="9.9")
    try:
        splash.show()
        qapp.processEvents()
        assert splash.isVisible()
        assert (splash.width(), splash.height()) == (560, 320)
    finally:
        splash.close()


def test_showing_the_splash_is_quick(qapp):
    """A guard on the cost, not just the class name."""
    from ui.splash import StartupSplash
    splash = StartupSplash()
    try:
        start = time.perf_counter()
        splash.show()
        qapp.processEvents()
        elapsed = (time.perf_counter() - start) * 1000
        assert elapsed < 500, "splash took %.0f ms to appear" % elapsed
    finally:
        splash.close()


def test_status_updates_the_message(qapp):
    from ui.splash import StartupSplash
    splash = StartupSplash()
    try:
        before = splash._pixmap.cacheKey()
        splash.status("Loading workspace...")
        assert splash._pixmap.cacheKey() != before, "the pixmap was not redrawn"
    finally:
        splash.close()


def test_finish_closes_the_splash(qapp):
    from ui.splash import StartupSplash
    window = QWidget()
    splash = StartupSplash()
    splash.show()
    qapp.processEvents()
    splash.finish(window)
    qapp.processEvents()
    assert not splash.isVisible()
    window.close()


def test_the_authors_name_is_on_it(qapp):
    """The credit is the reason the screen exists, and it stays in English."""
    from ui import splash
    assert splash.DESIGNER_NAME == "Jaafer Sabah"
    assert not any("\u0600" <= ch <= "\u06FF"
                   for ch in splash.DESIGNER_NAME + splash.DESIGNER_ROLE)


def test_main_still_drives_it_the_same_way(qapp):
    """main.py calls show / status / finish_after — all must exist."""
    from ui.splash import StartupSplash
    for name in ("show", "status", "finish_after", "finish"):
        assert callable(getattr(StartupSplash, name, None)), name
