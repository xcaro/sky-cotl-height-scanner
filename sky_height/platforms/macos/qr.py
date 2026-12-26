"""Decode a single QR payload using Apple's on-device Vision framework."""

from functools import cache

import objc
from Foundation import NSDictionary


class UnreadableQR(RuntimeError):
    """The detected code has no readable text payload."""


@cache
def _load_vision():
    objc.loadBundle(
        "Vision",
        {},
        bundle_path="/System/Library/Frameworks/Vision.framework",
        scan_classes=False,
    )
    # Mark NSError ** as an output so PyObjC returns (success, error).
    objc.registerMetaDataForSelector(
        b"VNImageRequestHandler",
        b"performRequests:error:",
        {"arguments": {3: {"type_modifier": b"o"}}},
    )


def decode(image) -> str | None:
    _load_vision()
    request = objc.lookUpClass("VNDetectBarcodesRequest").new()
    request.setSymbologies_(["VNBarcodeSymbologyQR"])
    handler = (
        objc.lookUpClass("VNImageRequestHandler")
        .alloc()
        .initWithCGImage_options_(image, NSDictionary.dictionary())
    )
    success, error = handler.performRequests_error_([request], None)
    if not success:
        raise RuntimeError(
            f"Vision could not scan the image ({error.domain()} {error.code()})."
        )
    codes = request.results() or ()
    for code in codes:
        text = code.payloadStringValue()
        if text is not None:
            return str(text)
    if codes:
        raise UnreadableQR("A QR code was found, but its text could not be decoded.")
    return None
