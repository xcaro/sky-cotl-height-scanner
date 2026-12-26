"""Scan a macOS or Windows window for a Sky height QR code."""

from pathlib import Path

from .platforms import DEFAULT_BUNDLE_ID, DEFAULT_PROCESS, default_app, get_backend

__all__ = ["DEFAULT_BUNDLE_ID", "DEFAULT_PROCESS", "scan"]
__version__ = "1.0.0"


def scan(
    bundle_id: str | None = None,
    *,
    window_id: int | None = None,
    output: str | Path | None = None,
) -> str | None:
    """Scan an app by bundle ID on macOS or executable name on Windows."""
    backend = get_backend()
    capture = backend.capture
    target = bundle_id or default_app()

    windows = capture.app_windows(target)
    if window_id is None:
        window_id = next(iter(windows))
    elif window_id not in windows:
        raise RuntimeError(f"Window {window_id} was not found for {target}.")
    image = capture.window_image(target, window_id)
    if output is not None:
        capture.save_png(image, Path(output).expanduser())
    return backend.qr.decode(image)
