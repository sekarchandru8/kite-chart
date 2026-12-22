#!/bin/bash
# Monthly security check of the app's libraries (tools/audit.py), with a
# desktop notification. Runs as a systemd *user* timer: only while you're
# logged in, as you, no root.
#
#   ./tools/audit_reminder.sh install   set up the timer (again after moving this folder)
#   ./tools/audit_reminder.sh status    when it last ran, what it found, when it's next due
#   ./tools/audit_reminder.sh now       check right away (ignores the 30 days)
#   ./tools/audit_reminder.sh remove    take the timer away
#
# The timer fires once a day; the check itself runs only when it's due:
#   nothing new         -> due again in 30 days; one quiet "all clear" notice
#   something new       -> an urgent notice listing it; due again in 7 days
#                          (until it's fixed or accepted in tools/audit.py)
#   couldn't check      -> due again tomorrow (offline, a database down...);
#                          a notice only once it has failed for 7 days
# The last report is kept in data/tools/audit_last.txt.
set -u
TOOLS="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
APP_DIR="$(dirname "$TOOLS")"
STATE="$APP_DIR/data/tools"
DUE="$STATE/audit_next_due"          # date (YYYY-MM-DD) the next check is due
FAILING="$STATE/audit_failing_since"  # date of the first failure in a row
REPORT="$STATE/audit_last.txt"
UNITS="$HOME/.config/systemd/user"
NAME="kitechart-audit"
TITLE="Kite Chart security check"

notify() {   # urgency, title, body
    command -v notify-send >/dev/null && notify-send -u "$1" -a "$TITLE" "$2" "$3"
    echo "[$1] $2: $3"
}

days_since() { echo $(( ( $(date +%s) - $(date -d "$1" +%s) ) / 86400 )); }

check() {
    mkdir -p "$STATE"
    if [ "${1:-}" != "now" ] && [ -f "$DUE" ] && [ "$(date +%F)" \< "$(cat "$DUE")" ]; then
        echo "not due until $(cat "$DUE")"
        return 0
    fi
    # pip-audit lives in tools/.venv (./tools/setup.sh); install it if it's gone.
    if [ ! -x "$TOOLS/.venv/bin/python" ] || ! "$TOOLS/.venv/bin/python" -c "import pip_audit" 2>/dev/null; then
        python3 -m venv "$TOOLS/.venv" && "$TOOLS/.venv/bin/python" -m pip install -q -r "$TOOLS/requirements-tools.txt" \
            >"$REPORT" 2>&1
    fi
    { echo "Security check, $(date '+%F %H:%M')"; echo; } >"$REPORT.new"
    nice -n 10 "$APP_DIR/.venv/bin/python" -B "$TOOLS/audit.py" >>"$REPORT.new" 2>&1
    local code=$?
    mv "$REPORT.new" "$REPORT"
    case $code in
    0)
        rm -f "$FAILING"
        date -d "+30 days" +%F >"$DUE"
        notify low "Nothing new" "No new security problems in Kite Chart's libraries. Next check: $(cat "$DUE")." ;;
    1)
        rm -f "$FAILING"
        date -d "+7 days" +%F >"$DUE"
        local found
        found="$(grep '^NEW' "$REPORT" | sed 's/^NEW   //' | head -5)"
        notify critical "$(grep -c '^NEW' "$REPORT") new security advisory(ies)" \
            "$found

Details: $REPORT
Ask Claude to look at them (reminds again in 7 days)." ;;
    *)
        [ -f "$FAILING" ] || date +%F >"$FAILING"
        date -d "+1 day" +%F >"$DUE"
        if [ "$(days_since "$(cat "$FAILING")")" -ge 7 ]; then
            notify normal "Couldn't check for a week" "$(tail -1 "$REPORT" | cut -c1-160) — details: $REPORT"
        else
            echo "couldn't check ($(tail -1 "$REPORT" | cut -c1-160)); trying again tomorrow"
        fi ;;
    esac
}

install() {
    mkdir -p "$UNITS"
    cat >"$UNITS/$NAME.service" <<EOF
[Unit]
Description=Kite Chart: monthly security check of the app's libraries
After=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/bash "$TOOLS/audit_reminder.sh" run
EOF
    cat >"$UNITS/$NAME.timer" <<EOF
[Unit]
Description=Kite Chart: daily look at whether the monthly security check is due

[Timer]
OnCalendar=*-*-* 11:00:00
Persistent=true
RandomizedDelaySec=15min

[Install]
WantedBy=timers.target
EOF
    systemctl --user daemon-reload && systemctl --user enable --now "$NAME.timer" >/dev/null && \
        echo "installed: $(systemctl --user list-timers "$NAME.timer" --no-legend | awk '{print "next look", $1, $2, $3}')"
}

remove() {
    systemctl --user disable --now "$NAME.timer" 2>/dev/null
    rm -f "$UNITS/$NAME.service" "$UNITS/$NAME.timer"
    systemctl --user daemon-reload
    echo "removed (the last report stays in $REPORT)"
}

status() {
    systemctl --user is-enabled "$NAME.timer" >/dev/null 2>&1 && echo "timer: installed" || echo "timer: not installed"
    [ -f "$REPORT" ] && echo "last check: $(head -1 "$REPORT" | sed 's/Security check, //') — $(tail -1 "$REPORT")"
    [ -f "$DUE" ] && echo "next check due: $(cat "$DUE")"
    [ -f "$FAILING" ] && echo "failing since: $(cat "$FAILING")"
    return 0
}

case "${1:-}" in
    run) check ;;
    now) check now ;;
    install) install ;;
    remove) remove ;;
    status) status ;;
    *) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
