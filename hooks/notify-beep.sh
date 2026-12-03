#!/usr/bin/env bash
# notify-beep.sh — a short system sound when Claude Code needs you, finishes, or fails.
# Wired by the grymmjack-skills plugin's hooks/hooks.json. Called as:
#   notify-beep.sh <event>     event = needs | done | fail
#
# Plays one of macOS's built-in sounds (/System/Library/Sounds), so there is
# nothing to install. On Linux it tries the freedesktop sound theme via
# canberra-gtk-play or paplay. Anywhere else, and in cloud sessions, it is silent.
# It never blocks the session: the sound plays detached and the hook exits 0.
#
#   CLAUDE_NOTIFY_BEEP=0          turn it off
#   CLAUDE_NOTIFY_BEEP_VOLUME=0.4 macOS afplay volume, 0.0 .. 1.0

[ "${CLAUDE_CODE_REMOTE:-}" = true ] && exit 0
[ "${CLAUDE_NOTIFY_BEEP:-1}" = 0 ] && exit 0
cat >/dev/null 2>&1   # drain the hook payload; it is not needed

event="${1:-done}"
vol="${CLAUDE_NOTIFY_BEEP_VOLUME:-0.4}"

play() { ( "$@" >/dev/null 2>&1 & ) ; }

case "$(uname -s 2>/dev/null)" in
  Darwin)
    case "$event" in
      needs) snd=Ping ;;
      fail)  snd=Basso ;;
      *)     snd=Glass ;;
    esac
    f="/System/Library/Sounds/$snd.aiff"
    [ -r "$f" ] && command -v afplay >/dev/null 2>&1 && play afplay -v "$vol" "$f"
    ;;
  Linux)
    case "$event" in
      needs) id=message-new-instant ;;
      fail)  id=dialog-error ;;
      *)     id=complete ;;
    esac
    if command -v canberra-gtk-play >/dev/null 2>&1; then
      play canberra-gtk-play -i "$id"
    elif command -v paplay >/dev/null 2>&1; then
      for d in /usr/share/sounds/freedesktop/stereo; do
        for ext in oga ogg wav; do
          [ -r "$d/$id.$ext" ] && { play paplay "$d/$id.$ext"; break 2; }
        done
      done
    fi
    ;;
esac
exit 0
