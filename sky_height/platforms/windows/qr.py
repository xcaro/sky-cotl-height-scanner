"""Decode only QR codes from a Windows Graphics Capture BGRA frame."""


def decode(image) -> str | None:
    import cv2
    import zxingcpp

    try:
        gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        code = zxingcpp.read_barcode(gray, formats=zxingcpp.BarcodeFormat.QRCode)
    except (cv2.error, ValueError) as exc:
        raise RuntimeError(f"Could not read QR code: {exc}") from exc
    return code.text if code is not None else None
