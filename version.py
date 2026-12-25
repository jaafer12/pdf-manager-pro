# -*- coding: utf-8 -*-
"""
Single source of truth for the application version.

The number lives in version.txt so that both the Python code and the Inno Setup
script read the same value. It used to be duplicated across six files, which is
how the installer ended up shipping new code under an old version number.

Design & development: Jaafer Sabah
"""

import os
import sys

_FALLBACK = "3.1"


def _read_version():
    try:
        base = sys._MEIPASS          # frozen build
    except AttributeError:
        base = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(base, "version.txt"), encoding="utf-8") as f:
            value = f.read().strip()
        if value:
            return value
    except OSError:
        pass
    return _FALLBACK


APP_VERSION = _read_version()
