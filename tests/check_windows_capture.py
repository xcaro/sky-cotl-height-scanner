"""Exercise the Windows executable against a QR window owned by this process."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2

from sky_height.platforms.windows import win32


def check_scan(exe: Path, hwnd: int, screenshot: Path):
    command = [
        str(exe),
        "--process",
        Path(sys.executable).name,
        "--window-id",
        str(hwnd),
        "-o",
        str(screenshot),
    ]
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as cli:
        deadline = time.monotonic() + 40
        while cli.poll() is None:
            cv2.waitKey(50)  # Keep the window responsive during executable startup.
            if time.monotonic() > deadline:
                cli.kill()
                raise TimeoutError("The packaged Windows scan timed out.")
        out, err = cli.communicate()
        if cli.returncode != 0:
            raise RuntimeError(f"Exit {cli.returncode}: {err.decode(errors='replace')}")
    if b"Current height  3.585" not in out or not screenshot.is_file():
        raise RuntimeError("Expected height 3.585 and a saved window screenshot.")
    print("Captured the test window and decoded the correct height.")


def main():
    title = f"Sky Height QR test {os.getpid()}"
    code = cv2.QRCodeEncoder_create().encode("eyJoIjoxLjIsInMiOjAuMDV9")
    code = cv2.copyMakeBorder(code, 5, 5, 5, 5, cv2.BORDER_CONSTANT, value=255)
    image = cv2.resize(code, None, fx=10, fy=10, interpolation=cv2.INTER_NEAREST)
    cv2.imshow(title, image)
    try:
        cv2.waitKey(500)
        for hwnd, name in win32.windows():
            if name == Path(sys.executable).name and win32.title(hwnd) == title:
                with tempfile.TemporaryDirectory() as folder:
                    check_scan(
                        Path(sys.argv[1]).resolve(), hwnd, Path(folder) / "sky.png"
                    )
                return
        raise RuntimeError("The test window was not visible on the Windows desktop.")
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
