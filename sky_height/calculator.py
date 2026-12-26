"""Decode Sky height QR payloads using the rules from sky-height-tool."""

import base64
import re
from urllib.parse import unquote

_BODY = "ImJvZHki"  # Base64 for '"body"'
_NUMBER = re.compile(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?", re.ASCII)
_INVALID = "Cannot read height data. Use the height QR code from Sky."


def calculate_height(height: float, scale: float) -> dict[str, float]:
    """Calculate game units with a normalized scale. Smaller scores mean taller."""
    base = 7.6 - 8.3 * scale
    current = base - 3 * height
    if not -1 <= current <= 15:
        raise ValueError("Current height is outside the supported range [-1, 15].")
    return {
        "current": current,
        "tallest": base - 6,
        "shortest": base + 6,
        "scale": scale,
        "height_raw": height,
    }


def _pick_scale(text: str) -> float | None:
    for match in _NUMBER.finditer(text):
        token = match.group()
        value = float(token)
        if "." in token or "e" in token.lower():
            return value
        if abs(value) >= 1000:
            return value / 1e9
    return None


def _short_fields(text: str) -> tuple[float | None, float | None]:
    # Some payloads contain fragments instead of complete JSON objects.
    height = scale = None
    marker = re.search(r"""["']s""", text, re.IGNORECASE)
    if marker:
        scale = _pick_scale(text[marker.end() :])
        before = text[: marker.start()]
        candidates = re.findall(r"-?\d+\.\d+(?:[eE][-+]?\d+)?", before)
        if not candidates:
            candidates = re.findall(r"-?\d+(?:\.\d+)?", before)
        if candidates:
            height = float(candidates[-1])

    if scale is None:
        key = re.search(r"""["']?s["']?\s*:""", text, re.IGNORECASE)
        if key and (match := _NUMBER.search(text, key.end())):
            value = float(match.group())
            scale = value / 1e9 if abs(value) >= 1000 else value
    if height is None:
        key = re.search(r"""["']?h["']?\s*:""", text, re.IGNORECASE)
        match = _NUMBER.search(text, key.end()) if key else _NUMBER.match(text)
        if match:
            height = float(match.group())
    return height, scale


def decode_and_calculate(raw_data: str) -> dict[str, float]:
    """Read the text returned by the QR scanner. No network access is needed."""
    raw_data = raw_data.strip()
    start = raw_data.find(_BODY)
    if start != -1:
        encoded = raw_data[start:]
    else:
        # A bare Base64 string may itself end in 'o=' padding.
        encoded = raw_data.partition("o=")[2] or raw_data
    encoded = unquote(re.split(r"[&#]", encoded, maxsplit=1)[0])
    encoded += "=" * (-len(encoded) % 4)
    try:
        # Latin-1 keeps byte offsets intact, like JavaScript's atob().
        text = base64.b64decode(encoded, altchars=b"-_", validate=True).decode(
            "latin-1"
        )
    except ValueError as exc:
        raise ValueError(_INVALID) from exc

    if start != -1:
        key = re.search("eigh", text, re.IGNORECASE)
        scale_key = re.search("scale", text, re.IGNORECASE)
        if not key or not scale_key:
            raise ValueError(_INVALID)
        match = re.search(r"-?\d*\.\d+|-?\d+\.?\d*", text[key.end() :])
        height = float(match.group()) if match else None
        scale = _pick_scale(text[scale_key.end() :])
    else:
        height, scale = _short_fields(text)
    if height is None or scale is None:
        raise ValueError(_INVALID)
    return calculate_height(height, scale)
