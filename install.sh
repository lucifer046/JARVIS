#!/usr/bin/env bash
# Install Jarvis on an Omarchy (Arch Linux) laptop or a Mac with one command (v1.29, D239; the Mac: v1.45 part 6):
#
#   curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
#   bash install.sh [--dry-run] [--no-wizard] [--no-models]   (from a clone: uses that clone)
#
# What it does, in order (safe to run again: every step checks first and skips what is already done):
#   1. checks: an Arch-based system (pacman), your own user (not root)
#   2. system packages Jarvis needs, with `sudo pacman -S --needed` (only the missing ones; sudo asks your password)
#      Tailscale is never installed: it is optional (README step 7), only for the phone away from your Wi-Fi
#   3. mouse and keyboard control: /dev/uinput for the `input` group (udev rule), the module at boot, you in `input`
#   4. the code: a git clone of the main branch in ~/.local/share/jarvis (JARVIS_DIR changes it)
#   5. python setup.py: libraries, the voice for this CPU (D237), models, web UI, the systemd service, and on
#      Omarchy the keys and the bar widget
#   6. a `jarvis` command in ~/.local/bin (jarvis doctor, jarvis first-run, jarvis update …)
#   7. the first-run wizard (jarvis first-run): the keys and a mic test, then Jarvis starts (D252: few questions)
# On a Mac (macOS 13 or newer) the same steps, the Mac's way: 1. checks, with Apple's Command Line Tools and
# Homebrew (Jarvis never installs Homebrew itself); 2. `brew install` of every missing tool, and Claude Code with npm
# when it is missing; 3. nothing (macOS needs
# no device rule); 5. setup.py also builds and signs the Jarvis app in ~/Applications; 7. the wizard opens the app
# and the permissions it needs. That part runs under macOS's own bash 3.2: no mapfile or associative arrays there.
# --dry-run prints every command instead of running it; --no-models leaves the speech models for later
# (python setup.py fetches them). Updates later: Jarvis asks by itself (D238).
set -euo pipefail

REPO="${JARVIS_REPO:-https://github.com/lucifer046/JARVIS.git}"
BRANCH="${JARVIS_BRANCH:-main}"
DIR="${JARVIS_DIR:-$HOME/.local/share/jarvis}"
BIN="$HOME/.local/bin"
DRY=0
WIZARD=1
MODELS=1
# 3. the device rule: the `input` group may write /dev/uinput (Jarvis types and clicks through it, never as root).
# F463: uaccess also lets the person logged in at this screen use it at once; the group alone needs a new login
UDEV_RULE=/etc/udev/rules.d/60-jarvis-uinput.rules
UDEV_TEXT='KERNEL=="uinput", GROUP="input", MODE="0660", TAG+="uaccess", OPTIONS+="static_node=uinput"'
MODULES_FILE=/etc/modules-load.d/jarvis-uinput.conf
# 2. the system packages (pacman names). python and uv run Jarvis; nodejs and npm build the web UI; git updates it;
#    the rest are the tools `jarvis doctor` checks (jarvis/core/platform.py TOOLS)
PACKAGES=(git python uv nodejs npm libsecret pipewire wireplumber glib2 power-profiles-daemon networkmanager
          bluez-utils brightnessctl wtype wl-clipboard grim slurp tesseract tesseract-data-eng qrencode)
# a Mac's tools, as "brew package:the command it gives" (the command already there from elsewhere is kept). Every
# tool `jarvis doctor` checks on a Mac that Homebrew has (jarvis/core/platform.py TOOLS_ON_MAC); setup.py installs
# the same list again on every update, so a Mac set up before a tool was added gets it too (F428: qrencode draws
# the phone's pairing code)
MAC_PACKAGES="git:git node:node uv:uv tesseract:tesseract blueutil:blueutil switchaudio-osx:SwitchAudioSource qrencode:qrencode"
MAC=0
if [ "$(uname -s)" = Darwin ]; then MAC=1; fi

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --no-wizard) WIZARD=0 ;;
    --no-models) MODELS=0 ;;
    -h|--help) sed -n '2,23p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

# ---------- helpers ----------

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'Jarvis install stopped: %s\n' "$*" >&2; exit 1; }
# run a command, or only print it with --dry-run
run() {
  printf '  $ %s\n' "$*"
  if [ "$DRY" = 0 ]; then "$@"; fi
}
# a step that may fail without harm (udev not running yet, a module built into the kernel): say so, go on
try_run() {
  run "$@" || echo "  (that didn't work here; it takes effect after the next restart of the computer)"
}
# write a root-owned file through sudo when its text differs (or print what it would write)
write_root() {
  local file="$1" text="$2"
  if [ -f "$file" ] && [ "$(cat "$file")" = "$text" ]; then
    echo "  $file is already in place"
    return 1
  fi
  printf '  $ sudo tee %s  <<< %s\n' "$file" "$text"
  if [ "$DRY" = 0 ]; then printf '%s\n' "$text" | sudo tee "$file" >/dev/null; fi
}

# ---------- 1. checks ----------

say "Checking this computer"
[ "$(id -u)" -ne 0 ] || die "run it as your own user, not as root (it asks for sudo when it needs to)"
if [ "$MAC" = 1 ]; then
  MAC_MAJOR="$(sw_vers -productVersion | cut -d. -f1)"
  [ "$MAC_MAJOR" -ge 13 ] || die "Jarvis needs macOS 13 or newer (this Mac has $(sw_vers -productVersion))"
  if ! xcode-select -p >/dev/null 2>&1; then
    # Apple's Command Line Tools build the Jarvis app (swiftc) and give git: their installer is a window of its own
    run xcode-select --install || true
    die "Apple's Command Line Tools are installing in their own window: run this again when they finish"
  fi
  # Homebrew on Apple Silicon lives in /opt/homebrew, which a fresh shell may not have on its PATH yet
  if ! command -v brew >/dev/null && [ -x /opt/homebrew/bin/brew ]; then eval "$(/opt/homebrew/bin/brew shellenv)"; fi
  command -v brew >/dev/null || die "Jarvis needs Homebrew. Install it with the command on https://brew.sh:
  /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\"
then run this again"
else
  command -v pacman >/dev/null || die "Jarvis is made for Omarchy and other Arch-based systems (pacman not found)"
fi

# ---------- 2. system packages ----------

say "System packages"
if [ "$MAC" = 1 ]; then
  MAC_MISSING=""
  for pair in $MAC_PACKAGES; do
    command -v "${pair#*:}" >/dev/null || MAC_MISSING="$MAC_MISSING ${pair%%:*}"
  done
  if [ -n "$MAC_MISSING" ]; then
    run brew install $MAC_MISSING
  else
    echo "  all there"
  fi
  # Claude Code is Jarvis's brain: installed with npm (Homebrew's node, so no sudo). A failure is said, not fatal:
  # the first-run wizard checks it again and says how
  if ! command -v claude >/dev/null; then
    run npm install -g @anthropic-ai/claude-code || echo "  (Claude Code didn't install: the first-run wizard says how)"
  fi
else  # Arch Linux: as before the Mac path
# pacman -T prints the packages that aren't installed (and exits non-zero when there are some)
mapfile -t MISSING < <(pacman -T "${PACKAGES[@]}" || true)
# a program already there from elsewhere (npm from mise or nvm, uv from its own installer) is not installed twice
KEPT=()
for package in ${MISSING[@]+"${MISSING[@]}"}; do
  case "$package" in
    nodejs) command -v node >/dev/null || KEPT+=("$package") ;;
    npm|uv|git|python) command -v "$package" >/dev/null || KEPT+=("$package") ;;
    *) KEPT+=("$package") ;;
  esac
done
MISSING=(${KEPT[@]+"${KEPT[@]}"})
if [ "${#MISSING[@]}" -gt 0 ]; then
  run sudo pacman -S --needed --noconfirm "${MISSING[@]}"
else
  echo "  all there"
fi
fi

# ---------- 3. mouse and keyboard control (/dev/uinput; a Mac needs nothing here) ----------

if [ "$MAC" = 0 ]; then  # Arch Linux only
say "Mouse and keyboard control (/dev/uinput)"
if write_root "$UDEV_RULE" "$UDEV_TEXT"; then
  try_run sudo udevadm control --reload-rules
  try_run sudo udevadm trigger --sysname-match=uinput
fi
write_root "$MODULES_FILE" "uinput" || true
if ! lsmod 2>/dev/null | grep -q '^uinput'; then try_run sudo modprobe uinput; fi
# F325: $USER is unset outside a login (a container build, cron), so the name comes from id when it is missing
ME="${USER:-$(id -un)}"
if ! id -nG "$ME" | tr ' ' '\n' | grep -qx input; then
  run sudo usermod -aG input "$ME"
  RELOGIN=1
fi
fi

# ---------- 4. the code ----------

say "Jarvis's code"
# run from a clone (bash install.sh): use that clone; piped from curl: clone into $DIR (or use the one there)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-}")" 2>/dev/null && pwd || true)"
if [ -n "$HERE" ] && [ -f "$HERE/setup.py" ] && [ -d "$HERE/.git" ]; then
  DIR="$HERE"
  echo "  using this clone: $DIR"
elif [ -d "$DIR/.git" ]; then
  echo "  already in $DIR (updates come through Jarvis itself)"
else
  run mkdir -p "$(dirname "$DIR")"
  run git clone --branch "$BRANCH" "$REPO" "$DIR"
fi

# ---------- 5. setup ----------

say "Setting up (libraries, the voice for this computer, models, web UI). This takes a few minutes."
SETUP=()
if [ "$MODELS" = 0 ]; then SETUP+=(--no-models); fi
if [ "$MAC" = 1 ]; then
  # macOS's own python3 is too old for Jarvis: uv brings Python 3.13 for the .venv. setup.py also builds the Jarvis
  # app (macOS asks your login password once, to trust Jarvis's own signing certificate)
  run uv --directory "$DIR" run --python 3.13 python setup.py ${SETUP[@]+"${SETUP[@]}"}
else  # Arch Linux: as before the Mac path
# the systemd service only where there is a user systemd (not in a container or a bare SSH session)
if systemctl --user show-environment >/dev/null 2>&1; then
  SETUP+=(--service)
else
  echo "  (no user systemd here: Jarvis is started with  jarvis  instead of as a service)"
fi
# the keys and the bar widget only on Omarchy with Hyprland (a desktop session is needed for them)
if command -v omarchy >/dev/null && command -v hyprctl >/dev/null && [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
  SETUP+=(--desktop)
else
  echo "  (no Omarchy desktop session here: run  python $DIR/setup.py --desktop  later for the keys and bar)"
fi
run python "$DIR/setup.py" ${SETUP[@]+"${SETUP[@]}"}
fi

# ---------- 6. the jarvis command ----------

say "The jarvis command"
LAUNCHER="#!/bin/sh
# Jarvis's command (install.sh, v1.29): jarvis doctor | first-run | update | ui | ctl … ; jarvis alone starts it
exec \"$DIR/.venv/bin/python\" \"$DIR/run.py\" \"\$@\""
run mkdir -p "$BIN"
printf '  $ write %s\n' "$BIN/jarvis"
if [ "$DRY" = 0 ]; then printf '%s\n' "$LAUNCHER" > "$BIN/jarvis" && chmod 755 "$BIN/jarvis"; fi
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) if [ "$MAC" = 1 ]; then  # a Mac's shell is zsh: its PATH is set in ~/.zshrc
       echo "  to type  jarvis  anywhere:  echo 'export PATH=\"$BIN:\$PATH\"' >> ~/.zshrc  (then open a new Terminal)"
     else
       echo "  add $BIN to your PATH to type  jarvis  anywhere (or use $BIN/jarvis)"
     fi ;;
esac

# ---------- 7. first run ----------

say "Done installing"
if [ "${RELOGIN:-0}" = 1 ]; then
  echo "  You were added to the input group. Jarvis can type and click now while you are logged in at this screen;"
  echo "  log out and back in once so it also can from other sessions (SSH, a second login)."
fi
if [ "$WIZARD" = 1 ] && [ "$DRY" = 0 ] && [ -r /dev/tty ]; then
  # the wizard reads your answers from the terminal (stdin may be this script, when piped from curl)
  "$BIN/jarvis" first-run < /dev/tty
else
  echo "  Next: jarvis first-run   (your keys and a microphone test; then Jarvis starts)"
fi
