import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sky_height import scan
from sky_height.__main__ import main
from sky_height.platforms import windows
from sky_height.platforms.windows import capture, qr


class PlatformTests(unittest.TestCase):
    def run_cli(self, platform, *argv):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "platform", platform),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            status = main(argv)
        return status, out.getvalue(), err.getvalue()

    @patch("sky_height.__main__.scan", return_value="eyJoIjoxLjIsInMiOjAuMDV9")
    def test_windows_default_and_override(self, read):
        status, out, err = self.run_cli("win32")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("3.585", out)
        read.assert_called_once_with("Sky.exe", window_id=None, output=None)
        self.run_cli("win32", "--process", "Other.exe", "--window-id", "82")
        read.assert_called_with("Other.exe", window_id=82, output=None)

    def test_list_windows_without_capture(self):
        with patch.object(capture, "app_windows", return_value={34: "Sky"}) as listing:
            result = self.run_cli("win32", "--list-windows")
        listing.assert_called_once_with("Sky.exe")
        self.assertEqual(result, (0, "34\tSky\n", ""))

    def test_unsupported_platform_still_accepts_text(self):
        self.assertIn("--stdin", self.run_cli("linux")[2])
        with patch("sys.stdin", io.StringIO("eyJoIjoxLjIsInMiOjAuMDV9\n")):
            status, out, err = self.run_cli("linux", "--stdin")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("3.585", out)


class WindowsCaptureTests(unittest.TestCase):
    def setUp(self):
        self.win32 = Mock()
        self.win32.windows.return_value = [
            (1, "NotSky.exe"),
            (42, "SKY.EXE"),
            (55, "Sky.exe"),
        ]
        self.win32.title.side_effect = lambda hwnd: f"Window {hwnd}"
        self.win32.owner.return_value = "sky.exe"
        self.enterContext(patch.object(windows, "win32", self.win32, create=True))
        self.enterContext(patch.object(sys, "platform", "win32"))
        self.factory = Mock()
        self.enterContext(
            patch.dict(
                sys.modules,
                {"windows_capture": SimpleNamespace(WindowsCapture=self.factory)},
            )
        )
        self.session = self.factory.return_value
        self.callbacks = {}
        self.session.event.side_effect = self.register
        self.control = Mock()
        self.control.is_finished.return_value = False
        self.session.start_free_threaded.return_value = self.control

    def register(self, function):
        self.callbacks[function.__name__] = function
        return function

    def test_match_by_exact_executable_and_recheck_handle(self):
        self.assertEqual(
            capture.app_windows("Sky.exe"), {42: "Window 42", 55: "Window 55"}
        )
        self.assertRaisesRegex(RuntimeError, "--process", capture.app_windows, "Sky")
        self.assertRaisesRegex(RuntimeError, "not found", scan, window_id=1)
        self.win32.owner.return_value = "Other.exe"
        self.assertRaisesRegex(RuntimeError, "no longer available", scan, window_id=55)
        self.factory.assert_not_called()

    def test_first_frame_is_copied_and_session_stopped_before_decoding(self):
        pixels = bytearray(b"first")

        def start():
            for data in (pixels, bytearray(b"next")):
                self.callbacks["on_frame_arrived"](
                    SimpleNamespace(frame_buffer=data), None
                )
            pixels.clear()
            return self.control

        self.session.start_free_threaded.side_effect = start
        with (
            patch.object(qr, "decode", return_value="payload") as decode,
            patch.object(capture, "save_png") as save,
        ):
            self.assertEqual(scan(output="sky.png"), "payload")
        self.factory.assert_called_once_with(window_hwnd=42, cursor_capture=False)
        self.control.stop.assert_called_once()
        save.assert_called_once_with(b"first", Path("sky.png"))
        decode.assert_called_once_with(b"first")

    def test_closed_window_stops_capture(self):
        def start():
            self.callbacks["on_closed"]()
            return self.control

        self.session.start_free_threaded.side_effect = start
        with self.assertRaisesRegex(RuntimeError, "closed"):
            scan(window_id=55)
        self.factory.assert_called_once_with(window_hwnd=55, cursor_capture=False)
        self.control.stop.assert_called_once()

    def test_timeout_stops_capture(self):
        with (
            patch.object(capture.time, "monotonic", side_effect=[0, 11]),
            self.assertRaisesRegex(TimeoutError, "10 seconds"),
        ):
            scan()
        self.control.stop.assert_called_once()

    def test_interrupt_stops_capture(self):
        self.control.is_finished.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            scan()
        self.control.stop.assert_called_once()


@unittest.skipUnless(sys.platform == "win32", "Requires Windows")
class NativeWindowsTests(unittest.TestCase):
    def test_load_window_apis_without_capturing(self):
        from windows_capture import WindowsCapture

        from sky_height.platforms.windows import win32

        # Construction configures the HWND. Only start_free_threaded captures it.
        self.assertIsNotNone(WindowsCapture(window_hwnd=1, cursor_capture=False))
        self.assertIsNone(win32.owner(0))
        self.assertIsInstance(list(win32.windows()), list)

    def test_generated_qr_and_unicode_screenshot(self):
        import cv2
        import numpy as np

        text = "https://example.org/?o=eyJoIjoxLjIsInMiOjAuMDV9"
        qr_image = cv2.QRCodeEncoder_create().encode(text)
        gray = cv2.resize(qr_image, None, fx=10, fy=10, interpolation=cv2.INTER_NEAREST)
        image = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGRA)
        self.assertEqual(qr.decode(image), text)
        self.assertIsNone(qr.decode(np.zeros_like(image)))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ảnh" / "sky.png"
            capture.save_png(image, path)
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
