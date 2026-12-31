#!/usr/bin/env bash
# Kite 2x2 Charts — automatic updates from GitHub.
#
#   update.sh            check GitHub now, and update this folder if there is news
#   update.sh --on       check by itself every 5 minutes (a systemd user timer)
#   update.sh --off      stop doing that, also when the app is opened again
#   update.sh --auto     what the launcher runs each time the app opens: --on for
#                        this folder, unless it is on already or was turned off
#   update.sh --status   is it on, and what did it do last
#
# So a moved folder, or a copy on another PC, updates itself once it is opened.
# One folder per user: with several copies, the one opened last.
#
# Only moves forward to GitHub's main branch, file by file as Git knows them.
# It never touches data/ (settings, login), never overwrites a file you changed,
# and waits while Kite Chart is open. If an update needs new libraries, the
# launcher runs setup by itself the next time the app is opened.
# What it did is in ./data/update.log.

set -u

SELF="$(readlink -f "${BASH_SOURCE[0]}")"
APP_DIR="$(dirname "$(dirname "$SELF")")"
cd "$APP_DIR" || exit 1

BRANCH=main
UNIT=kite-chart-update
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
LOG="$APP_DIR/data/update.log"
TOLD="$APP_DIR/data/.update-told"      # the last message shown, so it isn't repeated every 5 minutes
OFF="$APP_DIR/data/.updates-off"       # exists: turned off with --off
DESKTOP="Kite Chart.desktop"

export GIT_TERMINAL_PROMPT=0           # never wait for a password in the background

# A copy by USB stick (FAT / exFAT) changes which files are executable: that
# must not count as "you changed this file" and stop every update.
git() { command git -c core.fileMode=false "$@"; }

log() { echo "$(date '+%F %T') $1" | tee -a "$LOG"; }
tell() {            # tell KEY MESSAGE: log and show it, once per KEY
    [ "$(cat "$TOLD" 2>/dev/null)" = "$1" ] && { echo "$2"; return; }
    log "$2"
    command -v notify-send >/dev/null && notify-send -i "$APP_DIR/launcher/icon.png" "Kite Chart" "$2"
    echo "$1" > "$TOLD"
}

app_open() {        # this folder's app or its setup is running
    local pid
    for pid in $(pgrep -f 'app/kitedesktop\.py|launcher/KiteChart\.sh'); do
        [ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" = "$APP_DIR" ] && return 0
    done
    return 1
}

turn_on() {
    mkdir -p "$UNIT_DIR" || return 1
    cat > "$UNIT_DIR/$UNIT.service" <<EOF
[Unit]
Description=Update Kite Chart from GitHub

[Service]
Type=oneshot
ExecStart=/bin/bash "$SELF"
EOF
    cat > "$UNIT_DIR/$UNIT.timer" <<EOF
[Unit]
Description=Check GitHub for Kite Chart updates every 5 minutes

[Timer]
OnActiveSec=10s
OnUnitInactiveSec=5min

[Install]
WantedBy=timers.target
EOF
    systemctl --user daemon-reload && systemctl --user enable "$UNIT.timer" &&
        systemctl --user restart "$UNIT.timer" && echo "Automatic updates are ON for $APP_DIR"
}

turn_on_auto() {
    [ -e "$OFF" ] && return 0
    # Only a Git copy can update itself (not a ZIP download).
    [ -e "$APP_DIR/.git" ] && git remote get-url origin >/dev/null 2>&1 || return 0
    command -v systemctl >/dev/null || return 0
    grep -qsxF "ExecStart=/bin/bash \"$SELF\"" "$UNIT_DIR/$UNIT.service" &&
        systemctl --user is-enabled --quiet "$UNIT.timer" &&
        systemctl --user is-active --quiet "$UNIT.timer" && return 0
    if turn_on >/dev/null; then
        log "Automatic updates turned on for $APP_DIR"
    else
        log "Automatic updates could not be turned on"
        return 1
    fi
}

turn_off() {
    touch "$OFF"
    systemctl --user disable --now "$UNIT.timer"
    rm -f "$UNIT_DIR/$UNIT.service" "$UNIT_DIR/$UNIT.timer"
    systemctl --user daemon-reload
    echo "Automatic updates are OFF"
}

update() {
    local old new changed out icon_only=0
    if [ "$(git symbolic-ref --short -q HEAD)" != "$BRANCH" ]; then
        tell "branch" "No automatic update: this folder is not on the $BRANCH branch."
        return 1
    fi
    # Offline is normal on a laptop: no message, the next check tries again.
    if ! out="$(timeout 120 git fetch --quiet origin "$BRANCH" 2>&1)"; then
        echo "Could not reach GitHub: $out"
        return 0
    fi
    old="$(git rev-parse HEAD)" && new="$(git rev-parse "refs/remotes/origin/$BRANCH")" || return 1
    if git merge-base --is-ancestor "$new" "$old"; then
        echo "Up to date ($(git rev-parse --short HEAD))"
        return 0
    fi
    if ! git merge-base --is-ancestor "$old" "$new"; then
        tell "diverged $new" "Update not installed: this folder has commits that GitHub doesn't. Merge them by hand."
        return 1
    fi
    changed="$(git -c core.quotePath=false diff --name-only "$old" "$new")"
    if grep -q '^data/' <<< "$changed"; then
        tell "data $new" "Update not installed: it would overwrite your settings folder (data)."
        return 1
    fi
    if app_open; then
        tell "open $new" "An update is ready. It installs within 5 minutes of closing Kite Chart."
        return 0
    fi

    # The launcher writes this folder's icon path into its .desktop file. That
    # one line mustn't stop an update: undo it, and put it back afterwards.
    if grep -qxF "$DESKTOP" <<< "$changed" && ! git diff --quiet -- "$DESKTOP" &&
       [ "$(git show "HEAD:$DESKTOP" | grep -v '^Icon=')" = "$(grep -v '^Icon=' "$DESKTOP")" ]; then
        icon_only=1
        git checkout --quiet -- "$DESKTOP"
    fi
    # Git refuses, changing nothing, if this would overwrite a file you changed.
    out="$(git merge --ff-only --quiet "$new" 2>&1)"
    local rc=$?
    [ "$icon_only" = 1 ] && sed -i "s|^Icon=.*|Icon=$APP_DIR/launcher/icon.png|" "$DESKTOP"
    if [ "$rc" -ne 0 ]; then
        echo "$out" | tee -a "$LOG"
        tell "failed $new" "Update not installed: files changed on this PC are in the way. See data/update.log"
        return 1
    fi
    tell "done $new" "Updated to $(git log -1 --format='%h: %s')"
    git diff --name-status "$old" "$new" >> "$LOG"
}

mkdir -p "$APP_DIR/data" && chmod 700 "$APP_DIR/data"
case "${1:-}" in
    --on)     rm -f "$OFF"; turn_on; exit ;;
    --auto)   turn_on_auto; exit ;;
    --off)    turn_off; exit ;;
    --status) systemctl --user list-timers --all "$UNIT.timer" --no-pager
              echo; tail -n 15 "$LOG" 2>/dev/null || echo "No updates yet."
              exit 0 ;;
    "")       ;;
    *)        sed -n '4,9s/^# *//p' "$SELF"; exit 2 ;;
esac

exec 9> "$APP_DIR/data/.update.lock"
flock -n 9 || { echo "Another update check is running."; exit 0; }
if [ -f "$LOG" ] && [ "$(stat -c %s "$LOG")" -gt 262144 ]; then
    tail -n 1000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi
update
