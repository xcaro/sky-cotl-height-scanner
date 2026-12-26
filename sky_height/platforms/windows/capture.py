"""Select a window by process name, then capture only that HWND."""

import time
from pathlib import Path
from threading import Event


def app_windows(process: str) -> dict[int, str]:
    from . import win32

    windows = {
        hwnd: win32.title(hwnd)
        for hwnd, name in win32.windows()
        if name.casefold() == process.casefold()
    }
    if not windows:
        raise RuntimeError(
            f"No visible window for {process}. Restore the game on this desktop "
            "or use --process with its executable name."
        )
    return windows


def window_image(process: str, window_id: int):
    from windows_capture import WindowsCapture

    from . import win32

    # The selected window could have closed or its handle been reused.
    if (win32.owner(window_id) or "").casefold() != process.casefold():
        raise RuntimeError(f"Window {window_id} of {process} is no longer available.")

    try:
        session = WindowsCapture(window_hwnd=window_id, cursor_capture=False)
        return _first_frame(session)
    except (RuntimeError, TimeoutError):
        raise
    except Exception as exc:
        # The native extension uses plain Exception for WinRT failures.
        raise RuntimeError(f"Windows Graphics Capture failed: {exc}") from exc


def _first_frame(session):
    ready = Event()
    image = None

    @session.event
    def on_frame_arrived(frame, capture_control):
        nonlocal image
        if not ready.is_set():
            # Own the pixels before the capture thread releases its buffer.
            image = frame.frame_buffer.copy()
            ready.set()

    @session.event
    def on_closed():
        ready.set()

    control = session.start_free_threaded()
    try:
        deadline = time.monotonic() + 10
        # Bounded waits allow Ctrl+C to interrupt an idle capture on Windows.
        while not ready.wait(0.1):
            if control.is_finished():
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    "No frame received in 10 seconds. Restore the window "
                    "and try windowed or borderless mode."
                )
        if image is None:
            raise RuntimeError("The window closed before an image could be captured.")
        return image
    finally:
        control.stop()


def save_png(image, path: Path) -> None:
    import cv2

    if path.suffix.lower() != ".png":
        raise ValueError("The image path must end in .png.")
    try:
        success, data = cv2.imencode(".png", image)
    except cv2.error as exc:
        raise RuntimeError(f"Could not encode the PNG image: {exc}") from exc
    if not success:
        raise RuntimeError("Could not encode the PNG image.")
    # pathlib supports Unicode paths on Windows, including non-ASCII usernames.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.tobytes())
