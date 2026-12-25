# -*- coding: utf-8 -*-
"""
New versions of the program, from its page on GitHub.

latest() asks which version is the newest, download() fetches its installer
and checks it, install() starts it. Nothing about the person or their files
is sent: the question is the same from everybody.

Design & development: Jaafer Sabah
"""
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from typing import NamedTuple

from core import app_settings
from version import APP_VERSION

REPOSITORY = "jaafer12/pdf-manager-pro"
LATEST = "https://api.github.com/repos/%s/releases/latest" % REPOSITORY
DOWNLOADS = "https://github.com/%s/releases/download/" % REPOSITORY
INSTALLER = "PDF_Manager_Pro_Installer.exe"
TIMEOUT = 15                        # seconds without an answer


class UpdateError(Exception):
    """Something to tell the person, in words meant for them."""


class Cancelled(Exception):
    pass


class Release(NamedTuple):
    version: str
    notes: str
    url: str
    size: int
    sha256: str


def as_numbers(version):
    """'9.10' as (9, 10), so that it comes after 9.9."""
    return tuple(int(part) for part in re.findall(r"\d+", version))


def is_newer(version, than=APP_VERSION):
    return as_numbers(version) > as_numbers(than)


def _open(url):
    request = urllib.request.Request(url, headers={
        "User-Agent": "PDF-Manager-Pro"})
    try:
        return urllib.request.urlopen(request, timeout=TIMEOUT)
    except urllib.error.HTTPError as e:
        raise UpdateError("The update page answered with error %d. "
                          "Try again later." % e.code) from e
    except OSError as e:
        raise UpdateError("The update page could not be reached. "
                          "Check the internet connection.") from e


def read_release(answer):
    """The release GitHub described, or UpdateError when it has no installer
    that could be checked."""
    for asset in answer.get("assets", ()):
        digest = asset.get("digest") or ""
        if (asset.get("name") == INSTALLER and digest.startswith("sha256:")
                and asset["browser_download_url"].startswith(DOWNLOADS)):
            return Release(answer["tag_name"].lstrip("v"),
                           (answer.get("body") or "").replace("\r", "").strip(),
                           asset["browser_download_url"], asset["size"],
                           digest[len("sha256:"):].lower())
    raise UpdateError("The newest version has no installer yet. Try again later.")


def latest():
    with _open(LATEST) as answer:
        try:
            return read_release(json.load(answer))
        except (ValueError, KeyError, OSError) as e:
            raise UpdateError("The update page gave an answer that could not "
                              "be read. Try again later.") from e


def _folder():
    return os.path.join(app_settings.data_folder(), "updates")


def clear():
    """Take away an installer left from an earlier update."""
    for name in (INSTALLER, INSTALLER + ".part"):
        try:
            os.remove(os.path.join(_folder(), name))
        except OSError:
            pass        # not there, or still finishing; next time will do


def download(release, progress=None, cancelled=lambda: False):
    """Fetch the installer; its path, once it is known to be whole."""
    os.makedirs(_folder(), exist_ok=True)
    clear()
    path = os.path.join(_folder(), INSTALLER)
    part = path + ".part"
    check, got = hashlib.sha256(), 0
    with _open(release.url) as answer, open(part, "wb") as out:
        while True:
            if cancelled():
                raise Cancelled()
            try:
                block = answer.read(256 * 1024)
            except OSError as e:
                raise UpdateError("The connection was lost. Try again.") from e
            if not block:
                break
            out.write(block)
            check.update(block)
            got += len(block)
            if progress:
                progress(got, release.size)
    if got != release.size or check.hexdigest() != release.sha256:
        os.remove(part)
        raise UpdateError("The download arrived damaged and was thrown away. "
                          "Try again.")
    os.replace(part, path)
    return path


def install(path):
    """Start the installer. Windows asks for permission first; False when the
    person says no. /RELAUNCH has it open the program again at the end."""
    # The program it opens must not take itself for a part of this one.
    kept = {name: os.environ.pop(name) for name in list(os.environ)
            if name.startswith("_PYI_")}
    try:
        os.startfile(path, arguments="/SILENT /SUPPRESSMSGBOXES /NORESTART "
                                     "/RELAUNCH=1")
    except OSError as e:
        if getattr(e, "winerror", None) == 1223:    # refused in Windows' window
            os.environ.update(kept)
            return False
        raise UpdateError("The installer could not be started: %s" % e) from e
    return True
