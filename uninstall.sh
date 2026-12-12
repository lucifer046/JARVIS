#!/usr/bin/env bash
# Uninstall Jarvis (v1.40, D272): remove the program, keep your data.
#
#   bash ~/.local/share/jarvis/uninstall.sh      (or: jarvis uninstall; `jarvis doctor` shows the command)
#   bash uninstall.sh --dry-run                  show what it would do, change nothing
#
# Removed: the Jarvis service (stopped first), the `jarvis` command, the keys, the no-screen-share rule, the bar
# widget and the app launcher entry (python setup.py --undo-desktop), Chrome's links to the WhatsApp host and to the
# browser-control program, the /dev/uinput rule and its boot module (with sudo), and the code folder with its
# libraries (.venv) and web UI build.
# Kept: ~/.jarvis (your settings, memories, chats, history, logs, learned words, models; JARVIS_HOME if you moved
# it), your API keys in the keyring, the system packages (other programs use them), and you in the `input` group.
# On a Mac (v1.45 part 6): the Jarvis app is quit, taken out of the Login Items and removed with its logs
# (~/Library/Logs/Jarvis), Chrome's link in the Mac's Chrome folder goes, and Jarvis's signing certificate only if
# you say yes; no sudo is needed. Kept there too: ~/.jarvis, the Keychain's keys, Homebrew and its packages.
#
# Only you can run it: in your own terminal (it reads your answer from the keyboard, so a program can't run it),
# never from inside Jarvis's service, after you type "uninstall jarvis", and with your sudo password. Jarvis itself
# is refused too: its shell can't start this file (jarvis/actions/policy.py) and no Jarvis action uninstalls.
# Everything is inside main(), so bash has read the whole script before the folder that holds it is deleted.

set -euo pipefail

main() {
  local dir dry=0 me data mac=0 chrome_dir
  dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [ "$(uname -s)" = Darwin ]; then mac=1; fi
  chrome_dir="$HOME/.config/google-chrome"
  if [ "$mac" = 1 ]; then chrome_dir="$HOME/Library/Application Support/Google/Chrome"; fi
  me="${USER:-$(id -un)}"
  data="${JARVIS_HOME:-$HOME/.jarvis}"
  for arg in "$@"; do
    case "$arg" in
      --dry-run) dry=1 ;;
      -h|--help) sed -n '2,23p' "$0"; return 0 ;;
      *) echo "unknown option: $arg (try --help)" >&2; return 2 ;;
    esac
  done

  # ---------- helpers ----------
  say() { printf '\n==> %s\n' "$*"; }
  run() { printf '  $ %s\n' "$*"; if [ "$dry" = 0 ]; then "$@"; fi; }
  # a step that may find nothing to do (no service, no Chrome): say so and go on
  try() { run "$@" || echo "  (nothing to undo there)"; }
  # remove a file only when it is Jarvis's: it must contain the marker text
  remove_ours() {
    local file="$1" marker="$2"
    if [ -f "$file" ] && grep -qF "$marker" "$file"; then run rm -f "$file"; fi
  }

  # ---------- 1. only you, in your own terminal ----------
  [ "$(id -u)" -ne 0 ] || { echo "Run it as your own user, not as root (it asks for sudo itself)." >&2; return 1; }
  [ -f "$dir/setup.py" ] && [ -f "$dir/run.py" ] || { echo "This isn't a Jarvis folder: $dir" >&2; return 1; }
  # Jarvis's own processes: its service on Linux, the Jarvis app's child on a Mac (JARVIS_LAUNCHER, D305)
  if grep -qE 'jarvis(-update)?\.service' /proc/self/cgroup 2>/dev/null || [ -n "${JARVIS_LAUNCHER:-}" ]; then
    echo "Refused: Jarvis can't uninstall itself. Run this yourself, in a terminal." >&2
    return 1
  fi
  if ! [ -t 0 ] || ! [ -r /dev/tty ]; then
    echo "Refused: run this yourself in a terminal (it needs your answer from the keyboard)." >&2
    return 1
  fi

  # ---------- 2. what happens, and your yes ----------
  echo "This removes Jarvis from this computer:"
  if [ "$mac" = 1 ]; then
    echo "  - the Jarvis app (quit first, out of the Login Items) and its logs, the jarvis command"
    echo "  - Chrome's links to the WhatsApp host and the browser-control program"
    echo "  - Jarvis's signing certificate, if you say yes at the end"
  else
    echo "  - the Jarvis service, the jarvis command, its keys, bar widget and launcher entry"
    echo "  - Chrome's links to the WhatsApp host and the browser-control program"
    echo "  - the /dev/uinput rule (sudo)"
  fi
  echo "  - the code folder: $dir"
  echo "It keeps: $data (settings, memories, chats, logs, models) and your API keys."
  # a development folder: changes that were never pushed would be lost with it
  local unsaved=""
  if [ -d "$dir/.git" ]; then
    if [ -n "$(git -C "$dir" status --porcelain 2>/dev/null)" ] || [ -n "$(git -C "$dir" log --oneline '@{u}..' 2>/dev/null)" ]; then
      unsaved=1
      echo
      echo "  WARNING: $dir has changes that are not on GitHub (unsaved or unpushed work). They will be deleted too."
    fi
  fi
  echo
  local answer
  read -r -p 'Type "uninstall jarvis" to go on (anything else stops): ' answer < /dev/tty
  [ "$answer" = "uninstall jarvis" ] || { echo "Stopped: nothing was changed."; return 1; }
  if [ -n "$unsaved" ]; then
    read -r -p 'Your unsaved work in that folder goes too. Type "delete my changes" to go on: ' answer < /dev/tty
    [ "$answer" = "delete my changes" ] || { echo "Stopped: nothing was changed."; return 1; }
  fi
  # setup.py needs a newer Python than a Mac's own python3: the .venv's, while it is still there
  local py="python3"
  if [ -x "$dir/.venv/bin/python" ]; then py="$dir/.venv/bin/python"; fi
  if [ "$mac" = 0 ]; then
    say "Your password, for the system files (sudo)"
    if [ "$dry" = 0 ]; then sudo -v || { echo "Stopped: sudo was refused, nothing was changed."; return 1; }; fi
  fi

  # ---------- 3. the service (a Mac: the Jarvis app) ----------
  if [ "$mac" = 1 ]; then
    say "Quitting the Jarvis app"
    local app="$HOME/Applications/Jarvis.app"
    # quitting the app stops Jarvis cleanly; then the app itself leaves the Login Items (only it can)
    try osascript -e 'tell application id "local.jarvis.launcher" to quit'
    if [ -x "$app/Contents/MacOS/Jarvis" ]; then try "$app/Contents/MacOS/Jarvis" --forget-login; fi
  else
    say "Stopping the Jarvis service"
    try systemctl --user disable --now jarvis.service
    remove_ours "$HOME/.config/systemd/user/jarvis.service" "run.py"
    try systemctl --user daemon-reload
  fi

  # ---------- 4. the desktop: keys, the share rule, the bar widget, the launcher entry ----------
  say "The keys, the bar widget and the launcher entry"
  if [ "$mac" = 0 ]; then try "$py" "$dir/setup.py" --undo-desktop; fi  # a Mac has no Hyprland keys or bar
  try "$py" "$dir/setup.py" --undo-whatsapp

  # ---------- 5. Chrome's link to the browser-control program (only the one Jarvis set up) ----------
  say "Chrome's link to the browser-control program"
  remove_ours "$chrome_dir/NativeMessagingHosts/com.ifuryst.open_browser_use.extension.json" \
              "(set up by Jarvis)"

  # ---------- 6. the jarvis command ----------
  say "The jarvis command"
  remove_ours "$HOME/.local/bin/jarvis" "Jarvis's command"

  # ---------- 7. the /dev/uinput rule (Linux, sudo); a Mac: the app, its logs and its certificate ----------
  if [ "$mac" = 1 ]; then
    say "The Jarvis app and its logs"
    case "$app" in */Applications/Jarvis.app) run rm -rf "$app" ;; esac
    run rm -rf "$HOME/Library/Logs/Jarvis"
    read -r -p 'Remove Jarvis'"'"'s signing certificate too? A new install makes another, and macOS asks for the permissions again (y/N): ' answer < /dev/tty
    case "$answer" in
      y|Y|yes) try security delete-identity -c "Jarvis Local Signing" ;;
      *) echo "  kept: the certificate \"Jarvis Local Signing\" in your login keychain" ;;
    esac
  else
    say "The /dev/uinput rule"
    local file
    for file in /etc/udev/rules.d/60-jarvis-uinput.rules /etc/modules-load.d/jarvis-uinput.conf; do
      if [ -f "$file" ]; then run sudo rm -f "$file"; fi
    done
    try sudo udevadm control --reload-rules
  fi

  # ---------- 8. the code folder (last: this script lives in it) ----------
  say "The code folder"
  case "$dir" in
    "$HOME"|"$HOME/"|"/"|"$data"|"$data"/*) echo "Refused to delete $dir: it isn't only Jarvis's code." >&2; return 1 ;;
  esac
  run rm -rf "$dir"

  say "Jarvis is uninstalled"
  if [ "$mac" = 1 ]; then
    echo "  Kept: $data (delete it yourself to remove your data too), your keys in the Keychain and Homebrew."
    echo "  In System Settings > Privacy & Security, remove Jarvis from Accessibility and Screen Recording (-)."
  else
    echo "  Kept: $data (delete it yourself to remove your data too) and your API keys in the keyring."
    echo "  Still in the input group, $me can type and click through /dev/uinput; to undo:  sudo gpasswd -d $me input"
  fi
  echo "  Remove the Open Browser Use and Jarvis WhatsApp extensions in chrome://extensions if you like."
  echo "  To install again:  curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash"
}

main "$@"
