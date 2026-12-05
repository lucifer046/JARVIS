#!/usr/bin/env bash
# Install Jarvis on an Omarchy (Arch Linux) laptop with one command (v1.29, D239):
#
#   curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
#   bash install.sh [--dry-run] [--no-wizard] [--no-models]   (from a clone: uses that clone)
#
# What it does, in order (safe to run again: every step checks first and skips what is already done):
#   1. checks: an Arch-based system (pacman), your own user (not root)
#   2. system packages Jarvis needs, with `sudo pacman -S --needed` (only the missing ones; sudo asks your password)
#   3. mouse and keyboard control: /dev/uinput for the `input` group (udev rule), the module at boot, you in `input`
#   4. the code: a git clone of the main branch in ~/.local/share/jarvis (JARVIS_DIR changes it)
#   5. python setup.py: libraries, the voice for this CPU (D237), models, web UI, the systemd service, and on
#      Omarchy the keys and the bar widget
#   6. a `jarvis` command in ~/.local/bin (jarvis doctor, jarvis first-run, jarvis update …)
#   7. the first-run wizard (jarvis first-run): keys, mic, voice, safety level, then Jarvis starts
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
# 3. the device rule: the `input` group may write /dev/uinput (Jarvis types and clicks through it, never as root)
UDEV_RULE=/etc/udev/rules.d/60-jarvis-uinput.rules
UDEV_TEXT='KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"'
MODULES_FILE=/etc/modules-load.d/jarvis-uinput.conf
# 2. the system packages (pacman names). python and uv run Jarvis; nodejs and npm build the web UI; git updates it;
#    the rest are the tools `jarvis doctor` checks (jarvis/core/platform.py TOOLS)
PACKAGES=(git python uv nodejs npm libsecret pipewire wireplumber glib2 power-profiles-daemon networkmanager
          bluez-utils brightnessctl wtype wl-clipboard grim slurp tesseract tesseract-data-eng)

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --no-wizard) WIZARD=0 ;;
    --no-models) MODELS=0 ;;
    -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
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
command -v pacman >/dev/null || die "Jarvis is made for Omarchy and other Arch-based systems (pacman not found)"

# ---------- 2. system packages ----------

say "System packages"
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

# ---------- 3. mouse and keyboard control (/dev/uinput) ----------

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
  *) echo "  add $BIN to your PATH to type  jarvis  anywhere (or use $BIN/jarvis)" ;;
esac

# ---------- 7. first run ----------

say "Done installing"
if [ "${RELOGIN:-0}" = 1 ]; then
  echo "  You were added to the input group: log out and back in once so Jarvis can type and click."
fi
if [ "$WIZARD" = 1 ] && [ "$DRY" = 0 ] && [ -r /dev/tty ]; then
  # the wizard reads your answers from the terminal (stdin may be this script, when piped from curl)
  "$BIN/jarvis" first-run < /dev/tty
else
  echo "  Next: jarvis first-run   (your keys, the microphone, the voice, the safety level; then Jarvis starts)"
fi
