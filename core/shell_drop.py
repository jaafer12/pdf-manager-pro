# -*- coding: utf-8 -*-
"""
Take a whole selection from Explorer at once.

A right-click command written the plain way -- a line to run with "%1" in it
-- makes Windows start one copy of the program for every file chosen. Twelve
pictures were twelve copies, each handing over one name; the ones that came
after the work had begun were left out or opened a second window. And with
more than fifteen files chosen Windows does nothing at all.

The commands are therefore registered as a drop target instead. Windows
starts one copy, with --shell-drop and the command's name, and gives it the
list of files the way it would if they had been dragged onto it: all of them,
however many, in one call. That copy then carries on exactly as if it had
been started with those names after it.

Nothing here touches Qt: this runs before anything else is loaded.

Design & development: Jaafer Sabah
"""

import sys
import time

# One class per command, since Windows says which files but not which command.
# They are written into the registry by build_installer.iss.
CLASSES = {
    "combine": "{7E0B3C52-6A0E-4C57-9B1D-3F5D0C9A1E01}",
    "convert": "{7E0B3C52-6A0E-4C57-9B1D-3F5D0C9A1E02}",
}

# Windows asks for the class as soon as the copy is up. If nobody has by now,
# nobody will.
WAIT_SECONDS = 30

# Goes in front of a list that is complete, so nobody waits for more.
WHOLE = "--all"

CF_HDROP = 15


def asked_for(args):
    """The command named by --shell-drop, or None if this is a plain start."""
    if len(args) >= 2 and args[0] == "--shell-drop" and args[1] in CLASSES:
        return args[1]
    return None


def receive(command, wait_seconds=WAIT_SECONDS):
    """Wait for Windows to hand the files over; the list, or [] if it never
    does."""
    import pythoncom
    import pywintypes
    from win32com.server import policy

    received = []
    finished = []

    class Target:
        _com_interfaces_ = [pythoncom.IID_IDropTarget]
        _public_methods_ = ["DragEnter", "DragOver", "DragLeave", "Drop"]

        def DragEnter(self, data, keys, point, effect):
            return 1                    # DROPEFFECT_COPY: yes, all of it

        def DragOver(self, keys, point, effect):
            return 1

        def DragLeave(self):
            pass

        def Drop(self, data, keys, point, effect):
            received.extend(files_in(data))
            finished.append(True)
            return 1

    # pywin32's class factory asks this function for the object, and it would
    # look the class up among those registered for Python scripts. Ours is the
    # only class this copy serves.
    policy.CreateInstance = lambda _clsid, iid: pythoncom.WrapObject(
        policy.DesignatedWrapPolicy(Target()), iid)

    pythoncom.CoInitialize()
    clsid = pywintypes.IID(CLASSES[command])
    token = pythoncom.CoRegisterClassObject(
        clsid, pythoncom.MakePyFactory(clsid),
        pythoncom.CLSCTX_LOCAL_SERVER, pythoncom.REGCLS_SINGLEUSE)
    until = time.monotonic() + wait_seconds
    try:
        while not finished and time.monotonic() < until:
            pythoncom.PumpWaitingMessages()
            time.sleep(0.01)
        # The answer to Drop goes out on this thread too.
        for _ in range(5):
            pythoncom.PumpWaitingMessages()
            time.sleep(0.01)
    finally:
        pythoncom.CoRevokeClassObject(token)
    return received


def files_in(data):
    """Every path in what Windows handed over."""
    import ctypes
    import pythoncom
    medium = data.GetData((CF_HDROP, None, pythoncom.DVASPECT_CONTENT, -1,
                           pythoncom.TYMED_HGLOBAL))
    query = ctypes.windll.shell32.DragQueryFileW
    query.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p,
                      ctypes.c_uint]
    query.restype = ctypes.c_uint
    handle = medium.data_handle
    paths = []
    for index in range(query(handle, 0xFFFFFFFF, None, 0)):
        room = query(handle, index, None, 0) + 1
        name = ctypes.create_unicode_buffer(room)
        query(handle, index, name, room)
        paths.append(name.value)
    return paths


def command_line(args):
    """What the program was asked to do, with the files Windows is holding.

    A plain start comes back as it was. A command that brought no files comes
    back empty, which just opens the program.
    """
    command = asked_for(args)
    if command is None:
        return list(args)
    if sys.platform != "win32":
        return []
    files = receive(command)
    return ["--" + command, WHOLE] + files if files else []
