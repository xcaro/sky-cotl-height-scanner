"""Find macOS windows in front-to-back order and capture one CGImage in memory."""

import time
from pathlib import Path

import objc
import Quartz
from AppKit import NSRunningApplication
from Foundation import NSDate, NSMutableData, NSRunLoop


def app_windows(bundle_id: str) -> dict[int, str]:
    options = (
        Quartz.kCGWindowListOptionOnScreenOnly
        | Quartz.kCGWindowListExcludeDesktopElements
    )
    entries = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID)
    if entries is None:
        raise RuntimeError("Cannot access the macOS desktop session.")

    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle_id)
    pids = {app.processIdentifier() for app in apps}
    if not pids:
        raise RuntimeError(f"The app {bundle_id} is not running on this Mac.")

    windows = {}
    for entry in entries:
        if entry["kCGWindowOwnerPID"] not in pids or entry["kCGWindowLayer"] != 0:
            continue
        bounds = entry["kCGWindowBounds"]
        if entry["kCGWindowAlpha"] > 0 and bounds["Width"] > 0 and bounds["Height"] > 0:
            windows[entry["kCGWindowNumber"]] = entry.get("kCGWindowName") or ""
    if not windows:
        raise RuntimeError(f"Open a visible window for {bundle_id} on this desktop.")
    return windows


def register_completion(
    class_name: bytes, selector: bytes, result_type: bytes | None = None
):
    # Objective-C encodes a block as @? without its argument types. The final
    # argument is a completion block with an optional result followed by NSError *.
    types = [b"^v", b"@"] if result_type is None else [b"^v", result_type, b"@"]
    callback = {
        "retval": {"type": b"v"},
        "arguments": {i: {"type": t} for i, t in enumerate(types)},
    }
    index = 1 + selector.count(b":")  # Account for self and _cmd.
    objc.registerMetaDataForSelector(
        class_name, selector, {"arguments": {index: {"callable": callback}}}
    )


def wait_for_capture(method, *args):
    result = []
    method(*args, lambda *values: result.append(values))
    deadline = time.monotonic() + 10
    run_loop = NSRunLoop.currentRunLoop()
    while not result:
        if time.monotonic() >= deadline:
            raise TimeoutError("ScreenCaptureKit timed out after 10 seconds.")
        run_loop.runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.02))
    *values, error = result[0]
    if error is not None:
        raise RuntimeError(f"Window capture failed ({error.domain()} {error.code()}).")
    if not values:
        return None
    if values[0] is None:
        raise RuntimeError("ScreenCaptureKit returned no data.")
    return values[0]


def window_source(bundle_id: str, window_id: int):
    """Build a filter and configuration for one verified window."""
    if not objc.macos_available(14, 0):
        raise RuntimeError("Window capture requires macOS 14 or later.")
    if (
        not Quartz.CGPreflightScreenCaptureAccess()
        and not Quartz.CGRequestScreenCaptureAccess()
    ):
        raise RuntimeError(
            "Grant Screen Recording permission to your terminal or IDE in System Settings "
            "> Privacy & Security > Screen & System Audio Recording, then restart it."
        )

    objc.loadBundle(
        "ScreenCaptureKit",
        {},
        bundle_path="/System/Library/Frameworks/ScreenCaptureKit.framework",
        scan_classes=False,
    )
    register_completion(
        b"SCShareableContent",
        b"getShareableContentExcludingDesktopWindows:onScreenWindowsOnly:completionHandler:",
        b"@",
    )
    content = objc.lookUpClass("SCShareableContent")
    items = wait_for_capture(
        content.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_,
        True,
        True,
    )
    for window in items.windows():
        if window.windowID() == window_id:
            owner = window.owningApplication()
            if owner and owner.bundleIdentifier() == bundle_id:
                break
    else:
        raise RuntimeError(f"Window {window_id} of {bundle_id} is no longer available.")

    target = (
        objc.lookUpClass("SCContentFilter")
        .alloc()
        .initWithDesktopIndependentWindow_(window)
    )
    config = objc.lookUpClass("SCStreamConfiguration").new()
    size = target.contentRect().size
    scale = target.pointPixelScale()
    config.setWidth_(round(size.width * scale))
    config.setHeight_(round(size.height * scale))
    config.setShowsCursor_(False)
    config.setIgnoreShadowsSingleWindow_(True)
    return target, config


def window_image(bundle_id: str, window_id: int):
    target, config = window_source(bundle_id, window_id)
    register_completion(
        b"SCScreenshotManager",
        b"captureImageWithFilter:configuration:completionHandler:",
        b"^{CGImage=}",
    )
    manager = objc.lookUpClass("SCScreenshotManager")
    return wait_for_capture(
        manager.captureImageWithFilter_configuration_completionHandler_, target, config
    )


def save_png(image, path: Path) -> None:
    if path.suffix.lower() != ".png":
        raise ValueError("The image path must end in .png.")
    data = NSMutableData.data()
    destination = Quartz.CGImageDestinationCreateWithData(data, "public.png", 1, None)
    Quartz.CGImageDestinationAddImage(destination, image, None)
    if not Quartz.CGImageDestinationFinalize(destination):
        raise RuntimeError("Could not encode the PNG image.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not data.writeToFile_atomically_(str(path.absolute()), True):
        raise RuntimeError(f"Could not save the image to {path}.")
