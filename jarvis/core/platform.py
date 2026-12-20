"""What this machine has: the system, the distribution, the desktop session, PipeWire, and the command-line tools
Jarvis uses (with how to install each on this system's package manager).

Missing things are reported as missing — never guessed. The desktop backend that Jarvis actually uses is chosen
by hands/desktop.py (P0, D301); `session()` here only names what is running, for `doctor`.
"""

import os
import platform as _platform
import shutil
import sys

# Tool -> (which build step first needs it, how to install it per package manager). P0 (D301) gave this its shape;
# pacman's hints for Linux, Homebrew's for a Mac (P3); P1 adds apt's names.
TOOLS_ON_ARCH = {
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
    "qrencode": ("v1.28", "pacman -S qrencode  (draws the phone's pairing code, F428)"),
}
TOOLS = {name: (step, {"pacman": hint}) for name, (step, hint) in TOOLS_ON_ARCH.items()}
# On a Mac (P3, D303) only what Homebrew or Apple adds: osascript, screencapture, pmset, caffeinate and pbcopy come
# with macOS itself, and none of the Linux tools above is used there.
TOOLS_ON_MAC = {
    "uv": ("v1.1", "brew install uv"),
    "claude": ("v1.12", "Claude Code CLI"),
    "tesseract": ("v1.11", "brew install tesseract"),
    "blueutil": ("v1.45", "brew install blueutil  (Bluetooth on and off)"),
    "SwitchAudioSource": ("v1.45", "brew install switchaudio-osx  (headphones or speakers)"),
    "swiftc": ("v1.45", "xcode-select --install  (builds the launcher app)"),
    "qrencode": ("v1.28", "brew install qrencode  (draws the phone's pairing code, F428)"),
}
MAC_TOOLS = {name: (step, {"brew": hint}) for name, (step, hint) in TOOLS_ON_MAC.items()}
MANAGERS = {"arch": "pacman", "debian": "apt", "ubuntu": "apt", "macos": "brew"}  # distro -> its package manager


def system() -> str:
    """linux or macos (what Jarvis supports), else the platform's own name in lower case."""
    return "macos" if sys.platform == "darwin" else _platform.system().lower()


def distro() -> str:
    """The distribution family from /etc/os-release: arch, debian, ubuntu … (ID, else the first of ID_LIKE that
    Jarvis knows); macos on a Mac; '' when it can't be read."""
    if system() == "macos":
        return "macos"
    try:
        found = dict(line.split("=", 1) for line in open("/etc/os-release", encoding="utf-8").read().splitlines()
                     if "=" in line)
    except OSError:
        return ""
    names = [found.get("ID", "").strip('"'), *found.get("ID_LIKE", "").strip('"').split()]
    return next((name for name in names if name in MANAGERS), names[0] if names else "")


def session() -> str:
    """The desktop session running: hyprland, gnome, kde, macos or other (the same rule as desktop.choose())."""
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    current = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "GNOME" in current:
        return "gnome"
    if "KDE" in current:
        return "kde"
    return "macos" if system() == "macos" else "other"


def omarchy() -> bool:
    """Are Omarchy's tools here (its brightness, night light, lock and bar scripts)? Code falls back to plain tools
    without them."""
    return shutil.which("omarchy-shell") is not None


def mac_version() -> str:
    """The macOS version ("14.5"), '' on any other system."""
    return _platform.mac_ver()[0] if system() == "macos" else ""


# a browser's app bundle on a Mac (P3 part 4): its program is <name>.app/Contents/MacOS/<name>
MAC_BROWSERS = {"chrome": "Google Chrome", "chromium": "Chromium", "brave": "Brave Browser"}


def mac_browser(browser: str = "chrome") -> str:
    """The program inside a browser's Mac app (…/Google Chrome.app/Contents/MacOS/Google Chrome), from your own
    ~/Applications first, then /Applications; '' when it isn't installed (or this isn't a Mac). Jarvis starts that
    program itself, the way Linux runs google-chrome-stable: a running Chrome takes the new window over."""
    name = MAC_BROWSERS.get(browser, "")
    if system() != "macos" or not name:
        return ""
    for folder in (os.path.expanduser("~/Applications"), "/Applications"):
        program = os.path.join(folder, f"{name}.app", "Contents", "MacOS", name)
        if os.access(program, os.X_OK):
            return program
    return ""


def wanted() -> dict:
    """The tools Jarvis uses on this system -> (the build step that first needs it, install hints per manager)."""
    return MAC_TOOLS if system() == "macos" else TOOLS


def install_hint(name: str) -> str:
    """How to install the tool `name` on this system's package manager, or a plain sentence when unknown yet."""
    hints = wanted()[name][1]
    return hints.get(MANAGERS.get(distro(), "pacman"), "") or f"install {name} with your package manager"


def detect() -> dict:
    """A plain summary of the machine, used by `doctor`."""
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    return {
        "system": system(),
        "distro": distro(),
        "session": session(),
        "omarchy": omarchy(),
        "os": _platform.system(),
        "kernel": _platform.release(),
        "machine": _platform.machine(),  # x86_64, aarch64; arm64 on Apple Silicon
        "mac_version": mac_version(),
        "python": sys.version.split()[0],
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "") or "unknown",
        "wayland": bool(os.environ.get("WAYLAND_DISPLAY")),
        "hyprland": bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")),
        "pipewire": bool(runtime) and os.path.exists(os.path.join(runtime, "pipewire-0")),
    }


def tools() -> dict[str, str | None]:
    """Each tool this system needs (wanted()) -> its full path, or None if it is not installed."""
    return {name: shutil.which(name) for name in wanted()}


def uinput_writable() -> bool:
    """Can Jarvis create a virtual mouse? Tested by opening /dev/uinput, not by group name (D42)."""
    try:
        os.close(os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK))
        return True
    except OSError:
        return False


def uinput_fix() -> str:
    """What to do when /dev/uinput can't be opened (F463, 12-17 22:07: clicks failed after a fresh install).
    In the `input` group by /etc/group but not in this process's groups = added after this login began, so the
    group only arrives with the next login; otherwise the install step never ran."""
    import grp  # here: no grp module on Windows, and only a failure needs it

    try:
        group = grp.getgrnam("input")
    except KeyError:
        return "run install.sh"
    user = os.environ.get("USER") or ""
    if user in group.gr_mem and group.gr_gid not in os.getgroups():
        return "log out and back in once (you were added to the input group after this login began)"
    return "run install.sh, then log out and back in once"

