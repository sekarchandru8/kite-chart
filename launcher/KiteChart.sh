#!/usr/bin/env bash
# Kite 2x2 Charts (Kite-own version) — Debian 13 launcher.
# Every stock list comes from Zerodha Kite's own data (no NSE website).
#
# Double-click "Kite Chart.desktop" (or run this script). On the first run it
# installs everything the app needs, then opens the app. Later runs skip
# straight to opening the app (setup only re-runs if requirements.txt changes).
#
#   1. system packages (apt): python3-venv, python3-gi, GTK3 + WebKit2GTK bindings
#   2. a private Python environment in ./.venv with flask, kiteconnect, requests,
#      pywebview
#   3. the Rust core (./kitecore) compiled with cargo + maturin and installed
#      into ./.venv as the `kitecore` Python module (rebuilt whenever its
#      sources change)
#
# Setup output goes to a terminal window so you can type your sudo password;
# app output goes to ./data/kitechart.log.

set -u
# Layout: this script lives in launcher/; APP_DIR is the project folder above it
#   app/ (Python), kitecore/ (Rust), launcher/ (this + icon), data/ (config + log), .venv/
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
APP_DIR="$(dirname "$SCRIPT_DIR")"
cd "$APP_DIR"
mkdir -p "$APP_DIR/data"
chmod 700 "$APP_DIR/data"   # config.json holds the Zerodha login: this user only

# rustup installs cargo in ~/.cargo/bin, which a double-click launch may not have on PATH.
export PATH="$HOME/.cargo/bin:$PATH"

# The launcher finds this script via its own location (%k), but Icon= must be
# absolute -- point it at the current folder so the icon survives a move.
# XFCE trusts a launcher by checksum, so refresh that after editing it.
DESKTOP_FILE="$APP_DIR/Kite Chart.desktop"
if [ -f "$DESKTOP_FILE" ] && ! grep -qxF "Icon=$APP_DIR/launcher/icon.png" "$DESKTOP_FILE"; then
    tmp="$(mktemp)" && \
    awk -v icon="Icon=$APP_DIR/launcher/icon.png" '/^Icon=/{print icon; next} {print}' "$DESKTOP_FILE" > "$tmp" && \
    cat "$tmp" > "$DESKTOP_FILE"; rm -f "$tmp"
    if command -v gio >/dev/null && gio info -a metadata::xfce-exe-checksum "$DESKTOP_FILE" 2>/dev/null | grep -q xfce-exe-checksum; then
        gio set "$DESKTOP_FILE" metadata::xfce-exe-checksum "$(sha256sum "$DESKTOP_FILE" | cut -d' ' -f1)"
    fi
fi

VENV="$APP_DIR/.venv"
STAMP="$VENV/.installed"
LOG="$APP_DIR/data/kitechart.log"
APT_PKGS=(python3 python3-venv python3-pip python3-gi python3-gi-cairo
          gir1.2-gtk-3.0 gir1.2-webkit2-4.1 libwebkit2gtk-4.1-0
          build-essential)
# Rust toolchain: an existing rustup install is used; otherwise Debian's.
command -v cargo >/dev/null || APT_PKGS+=(cargo rustc)

# Setup re-runs when the Python requirements or any Rust source changes.
req_hash() {
    cat "$APP_DIR/app/requirements.txt" "$APP_DIR/kitecore/Cargo.toml" \
        "$APP_DIR/kitecore/pyproject.toml" "$APP_DIR"/kitecore/src/*.rs | sha256sum | cut -d' ' -f1
}

missing_apt() {
    local p out=()
    for p in "${APT_PKGS[@]}"; do
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || out+=("$p")
    done
    echo "${out[@]}"
}

needs_setup() {
    [ -n "$(missing_apt)" ] && return 0
    [ -x "$VENV/bin/python" ] || return 0
    [ -f "$STAMP" ] && [ "$(cat "$STAMP")" = "$(req_hash)" ] || return 0
    return 1
}

do_setup() {
    echo "=== Kite Chart (Kite-own version) — first-time setup ==="
    local miss
    miss="$(missing_apt)"
    if [ -n "$miss" ]; then
        echo ">> Installing system packages: $miss"
        echo "   (enter your password if asked)"
        sudo apt-get update && sudo apt-get install -y $miss || return 1
    fi
    if [ ! -x "$VENV/bin/python" ]; then
        echo ">> Creating Python environment in $VENV"
        # --system-site-packages so the venv sees Debian's python3-gi (GTK bindings)
        python3 -m venv --system-site-packages "$VENV" || return 1
    fi
    echo ">> Installing Python libraries"
    "$VENV/bin/python" -m pip install --upgrade pip || return 1
    "$VENV/bin/python" -m pip install -r "$APP_DIR/app/requirements.txt" || return 1
    echo ">> Building the Rust core (kitecore) — the first build takes a minute"
    PATH="$VENV/bin:$PATH" "$VENV/bin/python" -m pip install --force-reinstall --no-deps --no-build-isolation \
        "$APP_DIR/kitecore"
    local built=$?
    # The compiler's working files (kitecore/target, about 1 GB) aren't used
    # once the module is installed in .venv: delete them, built or not. The
    # next build starts from scratch (a minute or two instead of seconds).
    rm -rf "$APP_DIR/kitecore/target"
    [ "$built" -eq 0 ] || return 1
    echo ">> Checking GTK/WebKit bindings"
    "$VENV/bin/python" -c "import gi; gi.require_version('Gtk','3.0'); gi.require_version('WebKit2','4.1'); from gi.repository import Gtk, WebKit2; import webview, flask, kiteconnect, kitecore" || return 1
    req_hash > "$STAMP"
    echo "=== Setup complete ==="
}

notify() { command -v notify-send >/dev/null && notify-send -i dialog-error "Kite Chart" "$1"; echo "$1" >&2; }

if [ "${1:-}" = "--setup" ]; then
    # Running inside the terminal window opened below.
    if do_setup; then
        echo "Starting Kite Chart..."
        setsid "$0" --run >/dev/null 2>&1 < /dev/null &
        sleep 2
        exit 0
    fi
    echo
    echo "!!! Setup FAILED — see messages above. Press Enter to close."
    read -r _
    exit 1
fi

if [ "${1:-}" != "--run" ] && needs_setup; then
    if [ -t 0 ]; then
        exec "$0" --setup
    fi
    # Launched by double-click: open a terminal so the user can see progress
    # and type the sudo password.
    if command -v xfce4-terminal >/dev/null; then
        exec xfce4-terminal --title="Kite Chart setup" -x "$0" --setup
    elif command -v gnome-terminal >/dev/null; then
        exec gnome-terminal -- "$0" --setup
    elif command -v konsole >/dev/null; then
        exec konsole -e "$0" --setup
    elif command -v xterm >/dev/null; then
        exec xterm -e "$0" --setup
    fi
    notify "No terminal found to run setup. Run: $0 --setup"
    exit 1
fi

# Already running? The backend port is taken -> just tell the user.
PORT="$(python3 -c "import json;print(json.load(open('data/config.json')).get('server',{}).get('port',5000))" 2>/dev/null || echo 5000)"
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
    notify "Kite Chart is already running (port $PORT in use). Close the other Kite Chart (v7 or this Kite-own version) first."
    exit 0
fi

# Avoid WebKitGTK blank-window issues on some GPUs / VMs.
export WEBKIT_DISABLE_COMPOSITING_MODE=1
export WEBKIT_DISABLE_DMABUF_RENDERER=1

# Keep the log small: once it passes 2 MB, keep only its last 5,000 lines.
if [ -f "$LOG" ] && [ "$(stat -c %s "$LOG")" -gt 2097152 ]; then
    tail -n 5000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi
echo "--- $(date) ---" >> "$LOG"
"$VENV/bin/python" "$APP_DIR/app/kitedesktop.py" >> "$LOG" 2>&1
rc=$?
[ $rc -ne 0 ] && notify "Kite Chart exited with an error (code $rc). See $LOG"
exit $rc
