# Sky Height

Sky Height is a Python command-line tool that reads a height QR code from *Sky: Children of the Light*. It reports your character's current height, the tallest and shortest heights possible at the same scale, and the scale itself.

You can [scan a game window on macOS](#scan-a-window-on-macos) or [calculate from QR text](#calculate-from-qr-text) on any platform with Python 3.11 or later. All processing happens locally. Sky Height never opens URLs found in QR codes.

## Scan a window on macOS

1. On **macOS 14 or later**, [install uv](https://docs.astral.sh/uv/getting-started/installation/). If you use Homebrew, run `brew install uv`.
2. Open Sky and display your character's height QR code. Keep the game window visible on the current desktop.
3. Open a terminal in the project directory and run the following command.

   ```sh
   ./run.sh
   ```

On the first run, `uv` sets up Python 3.11 or later and installs the project's dependencies. You can also run the same CLI with `uv run python -m sky_height`.

If macOS asks for screen recording access, allow your terminal or IDE in **System Settings → Privacy & Security → Screen & System Audio Recording**. On some versions this is called **Screen Recording**. Restart the terminal or IDE and run `./run.sh` again.

By default, Sky Height uses ScreenCaptureKit to capture the frontmost visible Sky window (`com.tgc.sky.ios`). Apple's Vision framework reads the first QR code with a text payload. The image stays in memory unless you choose to save it.

## Calculate from QR text

If you already have the text encoded in a QR code, run `python3 -m sky_height --stdin` from the project directory, paste one line, and press Enter. This mode uses only the Python standard library and needs no screen recording permission.

Try this sample with Python 3.11 or later.

```sh
printf '%s\n' 'https://example.org/?o=eyJoIjoxLjIsInMiOjAuMDV9' | python3 -m sky_height --stdin
```

Both a window scan and a text calculation use the same output format.

```text
Current height  3.585
Tallest         1.185
Shortest        13.185
Scale           0.05
```

**Smaller height values mean taller characters.** In this example, the character is 2.400 game units shorter than the tallest possible character at the same scale.

## Watch for changes

Run `./run.sh -w` (or `./run.sh --watch`) to follow the selected window until you press **Ctrl+C**.

```text
[09:41:02] Current height 3.585  Tallest 1.185  Shortest 13.185  Scale 0.05
[09:41:14] Current height 4.185  Tallest 1.185  Shortest 13.185  Scale 0.05
```

Watch mode checks at most once per second and prints a reading when the QR text changes. If the same code disappears and reappears, it prints only once. A change from A to B and back to A produces three readings. Watch mode skips unrelated QR codes unless you use `--raw`. It captures no audio.

## Choose a window or save a screenshot

Run `./run.sh --help` for the full list of options. Replace `123` with an ID from `--list-windows` for the app you want to scan.

| Task | Command |
| --- | --- |
| List visible Sky windows and their IDs | `./run.sh --list-windows` |
| Scan a specific Sky window | `./run.sh --window-id 123` |
| Watch that window for changes | `./run.sh -w --window-id 123` |
| Scan a QR code displayed in Safari | `./run.sh com.apple.Safari` |
| Print the QR text without calculating height | `./run.sh --raw` |
| Save a timestamped PNG for a single scan | `./run.sh -s` |
| Save a separate PNG for each new reading | `./run.sh -w -s` |
| Replace one PNG on each new reading | `./run.sh -w -o latest.png` |

You can pass an app's bundle ID before or after the flags, or specify it with `-b` or `--bundle-id`. For example, run `./run.sh -b com.apple.Safari --list-windows` to find a Safari window.

- `-s` / `--save-screenshot` saves a timestamped PNG in the project's `screenshots/` directory and prints the path to standard error. An example filename is `sky-height-261225-094102-123456.png`.
- `-o` / `--output` takes a path ending in `.png` and overwrites any existing file there. Relative paths start in your current working directory.

Choose one save option per run. A single scan saves the entire selected window before decoding, even when no QR code is found. Watch mode saves only frames that produce output.

## Troubleshooting and exit codes

Sky Height writes results to standard output and diagnostic messages to standard error.

| Code | Meaning | What to do |
| --- | --- | --- |
| 0 | Success | Read the result or window list. |
| 1 | App, capture, or image error | Check the error message, window visibility, and screen recording permission. |
| 2 | Invalid arguments | Run `./run.sh --help`. Options such as `--watch`, `--raw`, and screenshot saving require a window scan. |
| 3 | No QR code found | Run `./run.sh -s` and check that the saved image shows the full QR code. |
| 4 | Invalid height data or a value outside the supported range | Check that you used Sky's height QR code. If several codes are visible, isolate the height code. |
| 130 | Interrupted | Pressing Ctrl+C during a scan or while watching is expected to return this code. |

## Python API

Use `decode_and_calculate()` with QR text, or call `scan()` on macOS to read the text from a window.

```python
from sky_height import scan
from sky_height.calculator import decode_and_calculate

text = scan()
if text is not None:
    stats = decode_and_calculate(text)
    print(f"{stats['current']:.3f}")
```

`scan()` accepts `bundle_id`, `window_id`, and `output`. It returns the first readable QR text or `None` if the window contains no QR code. If you already have the raw height and normalized scale, use `sky_height.calculator.calculate_height(height, scale)`.

### How height is calculated

The decoder extracts the raw height and scale from the Base64 payload using the rules from `sky-height-tool`. It divides large integer scale values by one billion. For example, `50000000` becomes `0.05`.

```text
base     = 7.6 - 8.3 * scale
current  = base - 3 * height_raw
tallest  = base - 6
shortest = base + 6
```

`decode_and_calculate()` raises `ValueError` for invalid data. Both calculation functions reject current heights outside the inclusive range of −1 to 15. The CLI rounds displayed heights to three decimal places.

## Run the tests

```sh
uv run --locked python -m unittest discover -s tests -v
```

The tests never capture live windows. macOS-specific tests are skipped on other platforms. The Vision integration test generates its own QR code and requires a macOS graphics session.
