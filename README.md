# Sky Height Scanner

Read a height QR code from *Sky: Children of the Light* and see your character's current height, tallest and shortest possible heights, and scale. The CLI detects your operating system, captures **one Sky window**, prints the result, and exits.

All QR processing happens locally. The scanner never opens URLs from QR codes. It keeps the image in memory unless you ask it to save a PNG.

| Platform | Default target | Capture and QR reader |
| --- | --- | --- |
| macOS 14 or later | `com.tgc.sky.ios` | ScreenCaptureKit and Apple Vision |
| Windows 10 (2004+) or 11, x64 | `Sky.exe` | Windows Graphics Capture and ZXing-C++ |
| Any platform with Python 3.11+ | [QR text](#calculate-from-qr-text) | Python standard library |

Windows capture is experimental. The automated tests use generated QR codes. Live capture in Sky still needs verification on Windows.

## Quick start

Open Sky, display your character's **height QR code**, and leave the window visible on the current desktop. Choose one of the following ways to run the scanner.

### Use a standalone build

Open the latest successful [Test and build run](https://github.com/xcaro/sky-cotl-height-scanner/actions/workflows/build.yml) and download the artifact for your platform. GitHub requires you to sign in to download workflow artifacts. Extract the ZIP, then open a terminal in the extracted directory. These builds are unsigned and do not require Python or uv.

**Windows x64** — download `sky-height-windows-x64` and run in PowerShell.

```powershell
.\sky-height.exe
```

**macOS on Apple silicon** — download `sky-height-macos-arm64` and unpack the inner archive to preserve executable permissions.

```sh
tar -xzf sky-height.tar.gz
./sky-height
```

### Run from source

[Install uv](https://docs.astral.sh/uv/getting-started/installation/) and run the following commands. The first run sets up Python and the dependencies for your operating system.

```sh
git clone https://github.com/xcaro/sky-cotl-height-scanner.git
cd sky-cotl-height-scanner
uv run --locked sky-height
```

On macOS, you can also run `./run.sh` from the project directory.

### First scan

- **macOS** — If prompted, allow screen recording for your terminal or IDE under **System Settings → Privacy & Security → Screen & System Audio Recording** (or **Screen Recording**). Restart the terminal or IDE and try again.
- **Windows** — Use windowed or borderless mode and keep the game restored. If the scanner cannot find Sky, check the executable name in **Task Manager → Details** and pass it with `--process`.

A successful scan prints four values.

```text
Current height  3.585
Tallest         1.185
Shortest        13.185
Scale           0.05
```

**Smaller height values mean taller characters.** In this example, the character is 2.400 game units shorter than the tallest possible character at the same scale.

## Choose a window or save a screenshot

The examples below use the source checkout. For a standalone build, replace `uv run sky-height` with `.\sky-height.exe` on Windows or `./sky-height` on macOS.

| Task | Command |
| --- | --- |
| Scan the frontmost visible Sky window | `uv run sky-height` |
| List matching window IDs and titles | `uv run sky-height --list-windows` |
| Scan an ID from that list | `uv run sky-height --window-id 123` |
| Select a Windows executable | `uv run sky-height --process Sky.exe` |
| Read a Sky code displayed in Safari | `uv run sky-height -b com.apple.Safari` |
| Print the first readable QR text | `uv run sky-height --raw` |
| Save a timestamped PNG and calculate height | `uv run sky-height -s` |
| Save to a specific file | `uv run sky-height -o sky.png` |
| Show all options | `uv run sky-height --help` |

You can pass the app name as a positional argument, such as `uv run sky-height Sky.exe --list-windows`. The aliases `-b`, `--bundle-id`, and `--process` accept the same value. The scanner checks that the selected window belongs to that application.

- `-s` / `--save-screenshot` saves a timestamped PNG under `screenshots/` beside the executable or in the source project. It prints the path to standard error.
- `-o` / `--output` takes a path ending in `.png` and replaces any existing file there. Relative paths start in the current working directory.

Choose one save option per run. The PNG contains the **entire selected window** and is written before QR decoding, even when no code is found. Check it for private information before sharing it.

## Calculate from QR text

If you already have the text encoded in a QR code, run `uv run sky-height --stdin`, paste one line, and press Enter. This works without access to a desktop or screen recording permission.

From the project directory, you can also use Python 3.11+ directly, without installing capture dependencies. This sample produces the four values shown above.

```sh
printf '%s\n' 'https://example.org/?o=eyJoIjoxLjIsInMiOjAuMDV9' | python3 -m sky_height --stdin
```

The equivalent PowerShell example uses the standalone executable.

```powershell
'https://example.org/?o=eyJoIjoxLjIsInMiOjAuMDV9' | .\sky-height.exe --stdin
```

## Troubleshooting and exit codes

Results go to standard output. Diagnostics go to standard error.

| Code | Meaning | What to do |
| --- | --- | --- |
| 0 | Success | Read the result or window list. |
| 1 | App, capture, or image error | Check permissions and run `--list-windows`. Restore minimized windows. |
| 2 | Invalid arguments | Run `--help`. The `--raw` and screenshot options require a window scan. |
| 3 | No QR code found | Run with `-s` and check whether the entire code is visible in the saved image. |
| 4 | Invalid height data or unsupported height | Display only the Sky height QR code. The scanner reads the first QR code with text. |
| 130 | Interrupted | Run the command again when ready. |

## Python API

```python
from sky_height import scan
from sky_height.calculator import decode_and_calculate

text = scan()
if text is not None:
    stats = decode_and_calculate(text)
    print(f"{stats['current']:.3f}")
```

`scan()` returns QR text or `None` if no code is found. Its first argument accepts a macOS bundle ID or a Windows executable name. For example, `scan("Sky.exe", window_id=123, output="sky.png")` saves the selected Windows window and reads its QR code.

### How height is calculated

The decoder extracts the raw height and scale from Base64 using the rules from `sky-height-tool`. It normalizes large integer scales by dividing by one billion, so `50000000` becomes `0.05`. If you already have these values, call `sky_height.calculator.calculate_height(height, scale)` with the raw height and normalized scale.

```text
base     = 7.6 - 8.3 * scale
current  = base - 3 * height_raw
tallest  = base - 6
shortest = base + 6
```

Invalid QR data and current heights outside the inclusive range of −1 to 15 raise `ValueError`. The CLI displays heights to three decimal places.

## Test and build

```sh
uv run --locked python -m unittest discover -s tests -v
uv run --locked --with pyinstaller==6.22.3 python -m PyInstaller --onefile --name sky-height sky_height/__main__.py
```

Build on the target OS. PyInstaller writes the executable to `dist/`. [GitHub Actions](.github/workflows/build.yml) tests and packages both platforms, then checks the standalone CLI with sample QR text and a window lookup. The Windows job also opens its own QR test window and runs the executable against it. Tests never capture a live game window.

To verify a Windows build with Sky, run `.\sky-height.exe --list-windows`, then `.\sky-height.exe --window-id 123 -s` with the listed ID. Confirm that the saved PNG shows only the chosen game window and that the CLI prints four values. Run again with the QR code hidden to check exit code 3.
