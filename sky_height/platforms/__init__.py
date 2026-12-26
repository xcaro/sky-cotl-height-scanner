"""Native window capture backends, loaded only when a window is requested."""

import sys

DEFAULT_BUNDLE_ID = "com.tgc.sky.ios"
DEFAULT_PROCESS = "Sky.exe"


def default_app() -> str:
    return DEFAULT_PROCESS if sys.platform == "win32" else DEFAULT_BUNDLE_ID


def get_backend():
    if sys.platform == "darwin":
        from . import macos

        return macos
    if sys.platform == "win32":
        from . import windows

        return windows
    raise RuntimeError(
        "Window capture requires macOS 14+ or Windows 10/11. "
        "Use --stdin to calculate from QR text on this platform."
    )
