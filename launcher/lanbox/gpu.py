"""The GPU that drives a display. gamescope presents its frames to the desktop, which
only takes buffers from the GPU it draws on. On a laptop with two GPUs that is the
integrated one, so gamescope must run on it, while the game can still render on the
other."""

from pathlib import Path

DRM_DIR = Path("/sys/class/drm")


def display_gpu(output: str, drm_dir: Path = DRM_DIR) -> str | None:
    """The Vulkan vendor:device ID, e.g. "1002:150e", of the GPU the output is connected
    to, or None if it cannot be told."""
    if not output:
        return None
    # The kernel names an output <card>-<name>, e.g. card1-eDP-1.
    for connector in sorted(drm_dir.glob(f"card*-{output}")):
        device = connector.parent / connector.name.split("-", 1)[0] / "device"
        try:
            vendor = (device / "vendor").read_text().strip().removeprefix("0x")
            product = (device / "device").read_text().strip().removeprefix("0x")
        except OSError:
            continue
        return f"{vendor}:{product}"
    return None
