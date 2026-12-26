import argparse
import sys
from datetime import datetime
from pathlib import Path

from sky_height import __version__, scan
from sky_height.calculator import decode_and_calculate
from sky_height.platforms import default_app, get_backend

SCREENSHOTS_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parents[1]
) / "screenshots"


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="sky-height",
        description="Calculate a Sky character's height from an in-game QR code.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument(
        "app",
        nargs="?",
        metavar="APP",
        help=f"macOS bundle ID or Windows executable name (default: {default_app()})",
    )
    target.add_argument(
        "-b",
        "--bundle-id",
        "--process",
        dest="target",
        metavar="APP",
        help="Alternative to the positional app name",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--list-windows",
        action="store_true",
        help="List matching windows without scanning",
    )
    selection.add_argument(
        "--window-id",
        type=int,
        help="Select a window by ID (default: frontmost matching window)",
    )
    selection.add_argument(
        "--stdin",
        action="store_true",
        help="Read one line of QR text from stdin without capturing a window",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Print the original QR text and skip the calculation",
    )
    screenshot = parser.add_mutually_exclusive_group()
    screenshot.add_argument(
        "-s",
        "--save-screenshot",
        action="store_true",
        help="Save a timestamped PNG in screenshots/ beside the project or executable",
    )
    screenshot.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="FILE.png",
        help="Save the scanned window to a specific PNG file",
    )
    args = parser.parse_args(argv)
    args.target = args.app or args.target or default_app()
    if (args.save_screenshot or args.output) and (args.list_windows or args.stdin):
        parser.error("Saving a screenshot requires a window scan")
    if args.output and args.output.suffix.lower() != ".png":
        parser.error("--output requires a .png path")
    if args.raw and (args.list_windows or args.stdin):
        parser.error("--raw requires a window scan")
    return args


def _output_path(args):
    if args.save_screenshot:
        return SCREENSHOTS_DIR / datetime.now().strftime(
            "sky-height-%y%m%d-%H%M%S-%f.png"
        )
    return args.output


def _format_result(text, args):
    if args.raw:
        # A QR payload can contain terminal control sequences.
        return repr(text) if sys.stdout.isatty() and not text.isprintable() else text

    stats = decode_and_calculate(text)
    return (
        f"Current height  {stats['current']:.3f}\n"
        f"Tallest         {stats['tallest']:.3f}\n"
        f"Shortest        {stats['shortest']:.3f}\n"
        f"Scale           {stats['scale']}"
    )


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        if args.list_windows:
            windows = get_backend().capture.app_windows(args.target)
            for window_id, title in windows.items():
                print(f"{window_id}\t{title}")
            return 0
        if args.stdin:
            text = sys.stdin.readline()
        else:
            output = _output_path(args)
            text = scan(args.target, window_id=args.window_id, output=output)
            if args.save_screenshot:
                print(f"Screenshot saved to {output}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
    except ImportError as exc:
        print(f"Missing dependency ({exc}). Run 'uv run sky-height'.", file=sys.stderr)
        return 1
    except (OSError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if text is None:
        print("No QR code found in the window.", file=sys.stderr)
        return 3
    try:
        print(_format_result(text, args))
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 4

    return 0


if __name__ == "__main__":
    sys.exit(main())
