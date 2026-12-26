"""Enumerate visible top-level windows and identify their owning executables."""

import ctypes
import ntpath
from ctypes import wintypes as w

_user = ctypes.WinDLL("user32", use_last_error=True)
_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
_ENUM_PROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_DWMWA_CLOAKED = 14


def _bind(function, result, *args):
    # Without explicit HWND/HANDLE types, ctypes truncates pointers on x64.
    function.restype = result
    function.argtypes = args
    return function


_enum = _bind(_user.EnumWindows, w.BOOL, _ENUM_PROC, w.LPARAM)
_visible = _bind(_user.IsWindowVisible, w.BOOL, w.HWND)
_minimized = _bind(_user.IsIconic, w.BOOL, w.HWND)
_bounds = _bind(_user.GetClientRect, w.BOOL, w.HWND, ctypes.POINTER(w.RECT))
_attribute = _bind(
    _dwm.DwmGetWindowAttribute, w.LONG, w.HWND, w.DWORD, w.LPVOID, w.DWORD
)
_title = _bind(_user.GetWindowTextW, ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
_pid = _bind(_user.GetWindowThreadProcessId, w.DWORD, w.HWND, ctypes.POINTER(w.DWORD))
_open = _bind(_kernel.OpenProcess, w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
_close = _bind(_kernel.CloseHandle, w.BOOL, w.HANDLE)
_image_name = _bind(
    _kernel.QueryFullProcessImageNameW,
    w.BOOL,
    w.HANDLE,
    w.DWORD,
    w.LPWSTR,
    ctypes.POINTER(w.DWORD),
)


def owner(hwnd: int) -> str | None:
    """Return the executable basename, ignoring closed or inaccessible processes."""
    pid = w.DWORD()
    if not _pid(hwnd, ctypes.byref(pid)):
        return None
    process = _open(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not process:
        return None
    try:
        size = w.DWORD(32768)
        path = ctypes.create_unicode_buffer(size.value)
        if _image_name(process, 0, path, ctypes.byref(size)):
            return ntpath.basename(path.value)
        return None
    finally:
        _close(process)


def _on_desktop(hwnd: int) -> bool:
    if not _visible(hwnd) or _minimized(hwnd):
        return False
    bounds = w.RECT()
    if not _bounds(hwnd, ctypes.byref(bounds)) or not bounds.right or not bounds.bottom:
        return False
    cloaked = w.DWORD()
    _attribute(hwnd, _DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    return not cloaked.value


def windows():
    handles = []

    @_ENUM_PROC
    def collect(hwnd, _):
        handles.append(hwnd)
        return True

    if not _enum(collect, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    for hwnd in handles:
        if _on_desktop(hwnd) and (name := owner(hwnd)):
            yield hwnd, name


def title(hwnd: int) -> str:
    text = ctypes.create_unicode_buffer(1024)
    _title(hwnd, text, len(text))
    return text.value
