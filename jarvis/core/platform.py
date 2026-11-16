"""What this machine has: Linux, Wayland, Hyprland, PipeWire, and the command-line tools Jarvis uses.

Missing things are reported as missing — never guessed.
"""

import os
import platform as _platform
import shutil
import sys

# Tool -> (which build step first needs it, how to install on Arch).
TOOLS = {
    "uv": ("v1.1", "already used to run Jarvis"),
    "secret-tool": ("v1.1", "pacman -S libsecret  (stores API keys in the keyring)"),
    "pw-cli": ("v1.5", "pacman -S pipewire"),
    "wpctl": ("v1.10", "pacman -S wireplumber"),
    "hyprctl": ("v1.7", "comes with Hyprland"),
    "qs": ("v1.7", "quickshell (already used by the Omarchy shell)"),
    "claude": ("v1.12", "Claude Code CLI"),
    "gdbus": ("v1.10", "pacman -S glib2  (media players over MPRIS; playerctl isn't needed, D42)"),
    "powerprofilesctl": ("v1.10", "pacman -S power-profiles-daemon"),
    "nmcli": ("v1.10", "pacman -S networkmanager"),
    "bluetoothctl": ("v1.10", "pacman -S bluez-utils"),
    "brightnessctl": ("v1.10", "pacman -S brightnessctl"),
    "wtype": ("v1.10", "pacman -S wtype"),
    "wl-copy": ("v1.10", "pacman -S wl-clipboard"),
    "grim": ("v1.11", "pacman -S grim"),
    "slurp": ("v1.11", "pacman -S slurp"),
    "tesseract": ("v1.11", "pacman -S tesseract tesseract-data-eng"),
}


def detect() -> dict:
    """A plain summary of the machine, used by `doctor`."""
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    return {
        "os": _platform.system(),
        "kernel": _platform.release(),
        "python": sys.version.split()[0],
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "") or "unknown",
        "wayland": bool(os.environ.get("WAYLAND_DISPLAY")),
        "hyprland": bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")),
        "pipewire": bool(runtime) and os.path.exists(os.path.join(runtime, "pipewire-0")),
    }


def tools() -> dict[str, str | None]:
    """Each tool in TOOLS -> its full path, or None if it is not installed."""
    return {name: shutil.which(name) for name in TOOLS}


def uinput_writable() -> bool:
    """Can Jarvis create a virtual mouse? Tested by opening /dev/uinput, not by group name (D42)."""
    try:
        os.close(os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK))
        return True
    except OSError:
        return False
