import io
import sys
import tempfile
import tomllib
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from sky_height import DEFAULT_BUNDLE_ID, scan
from sky_height.__main__ import main

if sys.platform == "darwin":
    import Quartz
    from Foundation import NSData

    from sky_height.platforms.macos import capture, qr


class CliTests(unittest.TestCase):
    def test_version_matches_package(self):
        project = Path(__file__).resolve().parents[1] / "pyproject.toml"
        version = tomllib.loads(project.read_text(encoding="utf-8"))["project"][
            "version"
        ]
        with (
            redirect_stdout(io.StringIO()) as out,
            self.assertRaises(SystemExit) as exc,
        ):
            main(["--version"])
        self.assertEqual(exc.exception.code, 0)
        self.assertEqual(out.getvalue(), f"sky-height {version}\n")

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "platform", "darwin"),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            status = main(args)
        return status, out.getvalue(), err.getvalue()

    @patch(
        "sky_height.__main__.scan",
        return_value="https://example.org/?o=eyJoIjoxLjIsInMiOjAuMDV9",
    )
    def test_default_prints_height(self, read):
        expected = (
            "Current height  3.585\n"
            "Tallest         1.185\n"
            "Shortest        13.185\n"
            "Scale           0.05\n"
        )
        self.assertEqual(self.run_cli(), (0, expected, ""))
        read.assert_called_once_with("com.tgc.sky.ios", window_id=None, output=None)

    @patch("sky_height.__main__.scan", return_value="qr text")
    def test_bundle_id_before_or_after_flags(self, read):
        for args in (
            ("test.app", "--raw"),
            ("--raw", "test.app"),
            ("--raw", "--bundle-id", "test.app"),
        ):
            with self.subTest(args=args):
                self.assertEqual(self.run_cli(*args), (0, "qr text\n", ""))
                read.assert_called_with("test.app", window_id=None, output=None)

    def test_conflicting_bundle_ids(self):
        with self.assertRaises(SystemExit) as exc:
            self.run_cli("first.app", "-b", "second.app")
        self.assertEqual(exc.exception.code, 2)

    @patch("sky_height.__main__.scan", return_value="https://example.org/sky")
    def test_raw_prints_only_payload(self, read):
        self.assertEqual(self.run_cli("--raw"), (0, "https://example.org/sky\n", ""))

    @patch("sky_height.__main__.datetime")
    @patch("sky_height.__main__.scan", return_value="qr text")
    def test_screenshot_flags_use_project_directory(self, read, clock):
        clock.now.return_value = datetime(2026, 12, 25, 9, 41, 2, 123456)
        root = Path(__file__).resolve().parents[1]
        expected = root / "screenshots/sky-height-261225-094102-123456.png"
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            for flag in ("-s", "--save-screenshot"):
                with self.subTest(flag=flag):
                    status, out, err = self.run_cli(flag, "--raw")
                    self.assertEqual((status, out), (0, "qr text\n"))
                    self.assertIn(str(expected), err)
                    self.assertEqual(read.call_args.kwargs["output"], expected)

    def test_screenshot_flag_conflicts(self):
        for args in (("--stdin",), ("--list-windows",), ("-o", "sky.png")):
            with self.subTest(args=args), self.assertRaises(SystemExit) as exc:
                self.run_cli("-s", *args)
            self.assertEqual(exc.exception.code, 2)

    @patch("sky_height.__main__.scan", return_value="https://example.org/sky")
    def test_non_height_qr(self, read):
        status, out, err = self.run_cli()
        self.assertEqual((status, out), (4, ""))
        self.assertIn("height QR code", err)

    @patch("sky_height.__main__.scan")
    def test_stdin_bypasses_capture(self, read):
        with patch("sys.stdin", io.StringIO("eyJoIjoxLjIsInMiOjAuMDV9\n")):
            status, out, err = self.run_cli("--stdin")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("3.585", out)
        read.assert_not_called()

    @patch("sky_height.__main__.scan", return_value=None)
    def test_no_qr_and_custom_target(self, read):
        status, out, err = self.run_cli(
            "-b", "test.app", "--window-id", "8", "-o", "a.png"
        )
        self.assertEqual((status, out), (3, ""))
        self.assertIn("QR", err)
        read.assert_called_once_with("test.app", window_id=8, output=Path("a.png"))

    @patch("sky_height.__main__.scan", side_effect=RuntimeError("Window unavailable"))
    def test_error(self, read):
        status, out, err = self.run_cli()
        self.assertEqual((status, out), (1, ""))
        self.assertIn("Window unavailable", err)

    def test_invalid_output(self):
        with self.assertRaises(SystemExit) as exc:
            self.run_cli("-o", "not-an-image.txt")
        self.assertEqual(exc.exception.code, 2)


@unittest.skipUnless(sys.platform == "darwin", "Requires macOS")
class WindowTests(unittest.TestCase):
    @patch("sky_height.platforms.macos.capture.NSRunningApplication")
    @patch("sky_height.platforms.macos.capture.Quartz.CGWindowListCopyWindowInfo")
    def test_filter_by_owner_layer_and_visibility(self, get_windows, apps):
        app = Mock()
        app.processIdentifier.return_value = 42
        apps.runningApplicationsWithBundleIdentifier_.return_value = [app]
        window = {
            "kCGWindowOwnerPID": 42,
            "kCGWindowLayer": 0,
            "kCGWindowAlpha": 1,
            "kCGWindowBounds": {"Width": 800, "Height": 600},
            "kCGWindowNumber": 9,
        }
        get_windows.return_value = [
            dict(window, kCGWindowOwnerPID=7, kCGWindowNumber=10),
            dict(window, kCGWindowLayer=1, kCGWindowNumber=11),
            dict(window, kCGWindowAlpha=0, kCGWindowNumber=12),
            window,
            dict(window, kCGWindowNumber=2, kCGWindowName="Sky"),
        ]
        self.assertEqual(
            list(capture.app_windows(DEFAULT_BUNDLE_ID).items()), [(9, ""), (2, "Sky")]
        )

    @patch(
        "sky_height.platforms.macos.capture.app_windows",
        return_value={9: "Sky", 2: "Other"},
    )
    @patch("sky_height.platforms.macos.capture.window_image")
    @patch("sky_height.platforms.macos.capture.save_png")
    @patch("sky_height.platforms.macos.qr.decode", return_value="sky")
    def test_front_window_and_optional_png(self, decode, save, image, windows):
        self.assertEqual(scan(), "sky")
        image.assert_called_once_with(DEFAULT_BUNDLE_ID, 9)
        decode.assert_called_once_with(image.return_value)
        save.assert_not_called()
        scan(window_id=2, output="result.png")
        image.assert_called_with(DEFAULT_BUNDLE_ID, 2)
        save.assert_called_once_with(image.return_value, Path("result.png"))

    @patch("sky_height.platforms.macos.capture.app_windows", return_value={9: "Sky"})
    @patch("sky_height.platforms.macos.capture.window_image")
    def test_reject_foreign_window(self, image, windows):
        with self.assertRaises(RuntimeError):
            scan(window_id=99)
        image.assert_not_called()

    @patch(
        "sky_height.platforms.macos.capture.Quartz.CGPreflightScreenCaptureAccess",
        return_value=False,
    )
    @patch(
        "sky_height.platforms.macos.capture.Quartz.CGRequestScreenCaptureAccess",
        return_value=False,
    )
    def test_permission_denied(self, request, preflight):
        with self.assertRaisesRegex(RuntimeError, "Screen Recording"):
            capture.window_image(DEFAULT_BUNDLE_ID, 123)
        request.assert_called_once()

    def test_png_writer(self):
        context = Quartz.CGBitmapContextCreate(
            None,
            10,
            10,
            8,
            0,
            Quartz.CGColorSpaceCreateDeviceRGB(),
            Quartz.kCGImageAlphaNoneSkipLast,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "image.png"
            capture.save_png(Quartz.CGBitmapContextCreateImage(context), path)
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    @patch("sky_height.platforms.macos.qr.objc.lookUpClass")
    def test_vision_returns_first_readable_qr(self, lookup):
        request, handler, code = Mock(), Mock(), Mock()
        request_class, handler_class = Mock(), Mock()
        request_class.new.return_value = request
        handler_class.alloc.return_value.initWithCGImage_options_.return_value = handler
        lookup.side_effect = {
            "VNDetectBarcodesRequest": request_class,
            "VNImageRequestHandler": handler_class,
        }.__getitem__
        handler.performRequests_error_.return_value = True, None
        code.payloadStringValue.return_value = "https://example.org/sky"
        request.results.return_value = [code]
        self.assertEqual(qr.decode(object()), "https://example.org/sky")
        request.setSymbologies_.assert_called_once_with(["VNBarcodeSymbologyQR"])
        request.results.return_value = []
        self.assertIsNone(qr.decode(object()))

    def test_vision_on_generated_qr(self):
        context = Quartz.CIContext.contextWithOptions_(None)
        if context is None:
            self.skipTest("Core Image rendering is unavailable in this session")
        text = b"https://example.org/sky"
        generator = Quartz.CIFilter.filterWithName_("CIQRCodeGenerator")
        generator.setValue_forKey_(
            NSData.dataWithBytes_length_(text, len(text)), "inputMessage"
        )
        code = generator.outputImage().imageByApplyingTransform_(
            Quartz.CGAffineTransformMakeScale(10, 10)
        )
        image = context.createCGImage_fromRect_(code, code.extent())
        self.assertEqual(qr.decode(image), text.decode())
