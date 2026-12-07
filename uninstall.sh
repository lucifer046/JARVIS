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
#
# Only you can run it: in your own terminal (it reads your answer from the keyboard, so a program can't run it),
# never from inside Jarvis's service, after you type "uninstall jarvis", and with your sudo password. Jarvis itself
# is refused too: its shell can't start this file (jarvis/actions/policy.py) and no Jarvis action uninstalls.
# Everything is inside main(), so bash has read the whole script before the folder that holds it is deleted.

set -euo pipefail

main() {
  local dir dry=0 me data
  dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  me="${USER:-$(id -un)}"
  data="${JARVIS_HOME:-$HOME/.jarvis}"
  for arg in "$@"; do
    case "$arg" in
      --dry-run) dry=1 ;;
      -h|--help) sed -n '2,19p' "$0"; return 0 ;;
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
  if grep -qE 'jarvis(-update)?\.service' /proc/self/cgroup 2>/dev/null; then
    echo "Refused: Jarvis can't uninstall itself. Run this yourself, in a terminal." >&2
    return 1
  fi
  if ! [ -t 0 ] || ! [ -r /dev/tty ]; then
    echo "Refused: run this yourself in a terminal (it needs your answer from the keyboard)." >&2
    return 1
  fi

  # ---------- 2. what happens, and your yes ----------
  echo "This removes Jarvis from this computer:"
  echo "  - the Jarvis service, the jarvis command, its keys, bar widget and launcher entry"
  echo "  - Chrome's links to the WhatsApp host and the browser-control program"
  echo "  - the /dev/uinput rule (sudo)"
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
  say "Your password, for the system files (sudo)"
  if [ "$dry" = 0 ]; then sudo -v || { echo "Stopped: sudo was refused, nothing was changed."; return 1; }; fi

  # ---------- 3. the service ----------
  say "Stopping the Jarvis service"
  try systemctl --user disable --now jarvis.service
  remove_ours "$HOME/.config/systemd/user/jarvis.service" "run.py"
  try systemctl --user daemon-reload

  # ---------- 4. the desktop: keys, the share rule, the bar widget, the launcher entry ----------
  say "The keys, the bar widget and the launcher entry"
  try python3 "$dir/setup.py" --undo-desktop
  try python3 "$dir/setup.py" --undo-whatsapp

  # ---------- 5. Chrome's link to the browser-control program (only the one Jarvis set up) ----------
  say "Chrome's link to the browser-control program"
  remove_ours "$HOME/.config/google-chrome/NativeMessagingHosts/com.ifuryst.open_browser_use.extension.json" \
              "(set up by Jarvis)"

  # ---------- 6. the jarvis command ----------
  say "The jarvis command"
  remove_ours "$HOME/.local/bin/jarvis" "Jarvis's command"

  # ---------- 7. the /dev/uinput rule and its boot module (sudo) ----------
  say "The /dev/uinput rule"
  local file
  for file in /etc/udev/rules.d/60-jarvis-uinput.rules /etc/modules-load.d/jarvis-uinput.conf; do
    if [ -f "$file" ]; then run sudo rm -f "$file"; fi
  done
  try sudo udevadm control --reload-rules

  # ---------- 8. the code folder (last: this script lives in it) ----------
  say "The code folder"
  case "$dir" in
    "$HOME"|"$HOME/"|"/"|"$data"|"$data"/*) echo "Refused to delete $dir: it isn't only Jarvis's code." >&2; return 1 ;;
  esac
  run rm -rf "$dir"

  say "Jarvis is uninstalled"
  echo "  Kept: $data (delete it yourself to remove your data too) and your API keys in the keyring."
  echo "  Still in the input group, $me can type and click through /dev/uinput; to undo:  sudo gpasswd -d $me input"
  echo "  Remove the Open Browser Use and Jarvis WhatsApp extensions in chrome://extensions if you like."
  echo "  To install again:  curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash"
}

main "$@"
