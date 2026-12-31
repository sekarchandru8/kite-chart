#!/usr/bin/env bash
# Kite 2x2 Charts — Debian launcher.
#
# Double-click "Kite Chart.desktop" (or run this script). On the first run on a
# PC it installs everything the app needs, then opens the app. Later runs skip
# straight to opening the app. Setup runs again when the requirements or the
# Rust sources change, or when the folder was copied to another PC or place.
#
#   1. system packages (apt): python3-venv, python3-gi, GTK3 + WebKit2GTK bindings,
#      git (for the automatic updates)
#   2. a private Python environment in ./.venv with flask, kiteconnect, requests,
#      pywebview
#   3. the Rust core (./kitecore), the `kitecore` Python module
#
# After a successful setup, ./wheels keeps the exact Python libraries and the
# built Rust core. Copied along with the folder, a new PC with the same Python
# version installs them from there: nothing to download from PyPI, no compiler.
# Without a usable ./wheels they are downloaded / compiled as needed.
#
#   KiteChart.sh             open the app (setup first if needed)
#   KiteChart.sh --setup     run setup, then open the app
#   KiteChart.sh --install   run setup only
#   KiteChart.sh --check     only check that no app file is missing or empty
#
# Setup output goes to a terminal window so you can type your password, and to
# ./data/setup.log; app output goes to ./data/kitechart.log.

set -u

# Debian only: stop on any other system before anything is created or installed.
OS_ID="$(. /etc/os-release 2>/dev/null; echo "${ID:-}")"
if [ "$OS_ID" != debian ]; then
    msg="Kite Chart only works on Debian Linux. This system is: ${OS_ID:-unknown}. Nothing was installed."
    command -v notify-send >/dev/null && notify-send -i dialog-error "Kite Chart" "$msg"
    echo "$msg" >&2
    exit 1
fi

# Layout: this script lives in launcher/; APP_DIR is the project folder above it
#   app/ (Python), kitecore/ (Rust), launcher/ (this + icon), data/ (config + log),
#   .venv/, wheels/
SELF="$(readlink -f "${BASH_SOURCE[0]}")"
APP_DIR="$(dirname "$(dirname "$SELF")")"
cd "$APP_DIR" || exit 1

# A copy cut short (a USB stick pulled out too early) leaves files missing or
# empty: say so now, instead of opening an app that only half works.
# launcher/files.txt lists every file the app needs; a test keeps it complete.
damaged_files() {
    [ -s "$APP_DIR/launcher/files.txt" ] || echo "launcher/files.txt"
    local f
    while IFS= read -r f; do
        [ -z "$f" ] || [ -s "$APP_DIR/$f" ] || echo "$f"
    done 2>/dev/null < "$APP_DIR/launcher/files.txt"
}
BAD="$(damaged_files)"
if [ -n "$BAD" ]; then
    n="$(printf '%s\n' "$BAD" | wc -l)"
    msg="This copy of Kite Chart is damaged: $n of its files are missing or empty, for example:
$(printf '%s\n' "$BAD" | head -n 5 | sed 's/^/   /')

The copy was probably cut short. Copy the whole Kite Chart folder again from the other PC. With a USB drive, click Eject and wait until it says it is safe before unplugging.

Nothing was changed. Keep the old PC's copy until this one works."
    echo "$msg" >&2
    # Opened by double-click: nobody sees a terminal, so show a window.
    if [ ! -t 0 ] && [ "${1:-}" != "--check" ]; then
        if command -v kdialog >/dev/null; then kdialog --title "Kite Chart" --error "$msg"
        elif command -v zenity >/dev/null; then zenity --error --no-markup --title="Kite Chart" --text="$msg"
        elif command -v xmessage >/dev/null; then xmessage -center "$msg"
        elif command -v notify-send >/dev/null; then notify-send -u critical -i dialog-error "Kite Chart" "$msg"
        fi
    fi
    exit 1
fi
if [ "${1:-}" = "--check" ]; then echo "All app files are here."; exit 0; fi

mkdir -p "$APP_DIR/data"
chmod 700 "$APP_DIR/data"   # config.json holds the Zerodha login: this user only

# rustup installs cargo in ~/.cargo/bin, which a double-click launch may not have on PATH.
export PATH="$HOME/.cargo/bin:$PATH:/usr/sbin:/sbin"
# Settings of other Python installs must not leak into the app's own environment.
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
export PIP_USER=0 PIP_DISABLE_PIP_VERSION_CHECK=1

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

PY=/usr/bin/python3         # Debian's own: python3-gi only works with this one
VENV="$APP_DIR/.venv"
VENV_BACKUP="$APP_DIR/.venv.setup-backup"
WHEELS="$APP_DIR/wheels"
STAMP="$VENV/.installed"
LOG="$APP_DIR/data/kitechart.log"
SETUP_LOG="$APP_DIR/data/setup.log"
APT_PKGS=(python3 python3-venv python3-pip python3-gi python3-gi-cairo
          gir1.2-gtk-3.0 gir1.2-webkit2-4.1 libwebkit2gtk-4.1-0 git)
RUST_MIN=1.85               # what pyo3 (kitecore/Cargo.toml) needs

rust_hash() {
    cat "$APP_DIR/kitecore/Cargo.toml" "$APP_DIR/kitecore/Cargo.lock" \
        "$APP_DIR/kitecore/pyproject.toml" "$APP_DIR"/kitecore/src/*.rs | sha256sum | cut -d' ' -f1
}
libs_hash() { sha256sum < "$APP_DIR/app/requirements.txt" | cut -d' ' -f1; }
# Where .venv was made: another PC, folder or Python version needs a new one.
place() { echo "$(cat /etc/machine-id 2>/dev/null) $APP_DIR $("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)"; }
want_stamp() { place; libs_hash; rust_hash; }

missing_apt() {     # missing_apt PACKAGE...: those not installed
    local p out=()
    for p in "$@"; do
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || out+=("$p")
    done
    echo "${out[*]}"
}

needs_setup() {
    [ -n "$(missing_apt "${APT_PKGS[@]}")" ] && return 0
    "$VENV/bin/python" -c '' 2>/dev/null || return 0
    [ "$(cat "$STAMP" 2>/dev/null)" = "$(want_stamp)" ] || return 0
    return 1
}

# ---- system packages ----------------------------------------------------------
# Debian leaves sudo out (or this user out of it) when a root password was set
# during installation: then ask for the root password instead.
ROOT_VIA=""
as_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"; return; fi
    if [ -z "$ROOT_VIA" ]; then
        if command -v sudo >/dev/null && sudo -v; then
            ROOT_VIA=sudo
        else
            echo "   This user can't use sudo: type the ROOT password when asked."
            ROOT_VIA=su
        fi
    fi
    if [ "$ROOT_VIA" = sudo ]; then sudo "$@"; else su - root -c "$(printf '%q ' "$@")"; fi
}

apt_try() {         # apt_try "apt options" PACKAGE...
    local opts="$1"; shift
    # One root command, so a root password is asked for once per try. Waits up
    # to 5 minutes for another installer (a new system updating itself); a
    # failing update of some unrelated source doesn't stop the install.
    as_root sh -c "export DEBIAN_FRONTEND=noninteractive
        dpkg --configure -a
        apt-get -o DPkg::Lock::Timeout=300 -o Acquire::Retries=3 $opts update || echo '   (some package sources failed; trying anyway)'
        apt-get -o DPkg::Lock::Timeout=300 -o Acquire::Retries=3 $opts install -y $*"
}

apt_install() {     # apt_install PACKAGE...
    local miss src
    miss="$(missing_apt "$@")"
    [ -z "$miss" ] && return 0
    echo ">> Installing system packages: $miss"
    echo "   (enter your password if asked)"
    # shellcheck disable=SC2086
    apt_try "" $miss
    miss="$(missing_apt "$@")"
    [ -z "$miss" ] && return 0
    # A PC installed from a USB stick / DVD may list only that disc, and a broken
    # third-party source can block everything: use Debian's own servers directly,
    # for this install only (the system's source list isn't changed).
    if [ "$(. /etc/os-release; echo "$ID")" = debian ] && [ -r /usr/share/keyrings/debian-archive-keyring.gpg ]; then
        echo ">> Trying again directly from Debian's servers"
        src="$(mktemp --suffix=.list)"
        ( . /etc/os-release
          key="[signed-by=/usr/share/keyrings/debian-archive-keyring.gpg]"
          echo "deb $key http://deb.debian.org/debian $VERSION_CODENAME main"
          echo "deb $key http://deb.debian.org/debian $VERSION_CODENAME-updates main"
          echo "deb $key http://security.debian.org/debian-security $VERSION_CODENAME-security main" ) > "$src"
        chmod 644 "$src"
        # shellcheck disable=SC2086
        apt_try "-o Dir::Etc::sourcelist=$src -o Dir::Etc::sourceparts=/dev/null -o APT::Get::List-Cleanup=0" $miss
        rm -f "$src"
    fi
    miss="$(missing_apt "$@")"
    [ -z "$miss" ] && return 0
    echo "!! These system packages could not be installed: $miss"
    echo "   Check the internet connection and the password, then open Kite Chart again."
    return 1
}

# ---- keyring --------------------------------------------------------------------
# The app keeps the API secret and Zerodha password in the desktop's keyring;
# with none they'd sit unencrypted in data/config.json. Light desktops may come
# without one: add GNOME Keyring (works on any desktop). libpam-gnome-keyring
# unlocks it with the normal login password.
KEYRING_PKGS=(gnome-keyring libpam-gnome-keyring)
NEW_KEYRING="$APP_DIR/data/.new-keyring"       # exists: installed, "log out and in" not shown yet
DBUS_SERVICES=/usr/share/dbus-1/services
has_keyring() {     # one that is running, or that starts when asked for
    grep -qsE '^Name=(org\.freedesktop\.secrets|org\.kde\.kwalletd[0-9]*)[[:space:]]*$' "$DBUS_SERVICES"/*.service && return 0
    busctl --user list 2>/dev/null | grep -qE '^(org\.freedesktop\.secrets|org\.kde\.kwalletd[0-9]*) '
}

install_system() {  # the packages the app needs, plus a keyring if there is none
    if has_keyring; then apt_install "${APT_PKGS[@]}"; return; fi
    echo ">> No keyring found: adding one, to keep your Zerodha login encrypted"
    if apt_install "${APT_PKGS[@]}" "${KEYRING_PKGS[@]}"; then
        touch "$NEW_KEYRING"
        return 0
    fi
    # The app works without a keyring; it doesn't without the others.
    apt_install "${APT_PKGS[@]}" || return 1
    echo "   No keyring installed: the login will be kept in data/config.json (readable by you only)."
}

# ---- Python libraries -----------------------------------------------------------
retry() {           # the network on a new PC can be flaky: 3 tries
    local n
    for n in 1 2 3; do
        "$@" && return 0
        [ "$n" -lt 3 ] && { echo "   Failed; trying again in $((n * 5)) s..."; sleep $((n * 5)); }
    done
    return 1
}
pip() { "$VENV/bin/python" -m pip "$@"; }

runtime_reqs() { grep -vi '^maturin==' "$APP_DIR/app/requirements.txt"; }   # maturin: only to compile

install_libs() {
    local reqs="$APP_DIR/data/.requirements.tmp" rc
    runtime_reqs > "$reqs"
    echo ">> Installing Python libraries"
    if [ -d "$WHEELS/libs" ] && pip install --no-index --find-links "$WHEELS/libs" -r "$reqs"; then
        echo "   (from ./wheels: nothing downloaded)"
        rc=0
    else
        [ -d "$WHEELS/libs" ] && echo "   ./wheels doesn't fit this PC: downloading instead"
        retry pip install --retries 5 --timeout 60 --prefer-binary -r "$reqs"
        rc=$?
    fi
    rm -f "$reqs"
    return $rc
}

# ---- the Rust core ----------------------------------------------------------------
kitecore_ok() { (cd / && "$VENV/bin/python" -c 'import kitecore; kitecore.brokerage_report([])') >/dev/null 2>&1; }
rust_ok() {
    local v
    v="$(cargo --version 2>/dev/null | cut -d' ' -f2)"
    [ -n "$v" ] && rustc --version >/dev/null 2>&1 && [ "$(printf '%s\n' "$RUST_MIN" "$v" | sort -V | head -1)" = "$RUST_MIN" ]
}

install_kitecore() {
    local whl=("$WHEELS"/kitecore/*.whl) out built
    if [ -f "${whl[0]}" ] && [ "$(cat "$WHEELS/kitecore/source.sha256" 2>/dev/null)" = "$(rust_hash)" ]; then
        echo ">> Installing the ready-built Rust core from ./wheels"
        pip install --no-index --no-deps --force-reinstall "${whl[0]}" && kitecore_ok && return 0
        echo "   It doesn't fit this PC: compiling it instead"
    fi
    echo ">> Building the Rust core (kitecore) — takes a minute or two"
    command -v cc >/dev/null || apt_install build-essential || return 1
    rust_ok || apt_install cargo rustc || return 1
    if ! rust_ok; then
        echo "!! The Rust compiler here is too old ($(cargo --version 2>&1); $RUST_MIN or newer is needed)."
        echo "   Either copy the 'wheels' folder over from a PC where Kite Chart works,"
        echo "   or install a current Rust from https://rustup.rs, then open Kite Chart again."
        return 1
    fi
    retry pip install --retries 5 --timeout 60 "$(grep -i '^maturin==' "$APP_DIR/app/requirements.txt" | cut -d' ' -f1)" || return 1
    out="$WHEELS/kitecore.new"
    rm -rf "$out"; mkdir -p "$out"
    CARGO_NET_RETRY=10 PATH="$VENV/bin:$PATH" retry pip wheel --no-deps --no-build-isolation -w "$out" "$APP_DIR/kitecore"
    built=$?
    # The compiler's working files (kitecore/target, about 1 GB) aren't used
    # once the module is built: delete them, built or not. The next build
    # starts from scratch (a minute or two instead of seconds).
    rm -rf "$APP_DIR/kitecore/target"
    [ "$built" -eq 0 ] || { rm -rf "$out"; return 1; }
    pip install --no-index --no-deps --force-reinstall "$out"/*.whl && kitecore_ok || { rm -rf "$out"; return 1; }
    rust_hash > "$out/source.sha256"
    rm -rf "$WHEELS/kitecore"; mv "$out" "$WHEELS/kitecore"
}

# Keep the libraries for the next PC. Only a convenience: a failure is no problem.
save_libs() {
    local want reqs="$APP_DIR/data/.requirements.tmp" out="$WHEELS/libs.new"
    want="$(libs_hash) $("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
    [ "$(cat "$WHEELS/libs/source.sha256" 2>/dev/null)" = "$want" ] && return 0
    echo ">> Saving the libraries in ./wheels, for moving to another PC"
    runtime_reqs > "$reqs"
    rm -rf "$out"; mkdir -p "$out"
    if pip wheel --quiet --prefer-binary -r "$reqs" -w "$out"; then
        echo "$want" > "$out/source.sha256"
        rm -rf "$WHEELS/libs"; mv "$out" "$WHEELS/libs"
    else
        rm -rf "$out"
        echo "   (not saved; a new PC will download them)"
    fi
    rm -f "$reqs"
}

# ---- setup ------------------------------------------------------------------------
install_all() {
    if [ ! -d "$VENV" ]; then
        echo ">> Creating Python environment in $VENV"
        # --system-site-packages so the venv sees Debian's python3-gi (GTK bindings)
        "$PY" -m venv --system-site-packages "$VENV" || return 1
    fi
    install_libs || return 1
    install_kitecore || return 1
    echo ">> Checking that everything loads"
    (cd / && "$VENV/bin/python" -c "import gi; gi.require_version('Gtk','3.0'); gi.require_version('WebKit2','4.1'); from gi.repository import Gtk, WebKit2; import webview, flask, kiteconnect, keyring, cryptography, kitecore") || return 1
    want_stamp > "$STAMP"
}

do_setup() {
    local t="$APP_DIR/data/.link-test"
    echo "=== Kite Chart — setup, $(date) ==="
    # A USB stick (FAT / exFAT) can't hold a Python environment.
    if ! ln -sfn x "$t" 2>/dev/null; then
        echo "!! This folder is on a drive that can't run the app (a USB stick?)."
        echo "   Copy the whole folder to your home folder and open it from there."
        return 1
    fi
    rm -f "$t"
    install_system || return 1

    # An environment from another PC, folder or Python version, or a broken one,
    # is replaced by a new one; the old one comes back if that fails.
    if [ -d "$VENV_BACKUP" ] && [ ! -f "$STAMP" ]; then     # an interrupted setup
        rm -rf "$VENV"; mv "$VENV_BACKUP" "$VENV"
    fi
    if [ -d "$VENV" ] && { [ "$(head -1 "$STAMP" 2>/dev/null)" != "$(place)" ] || ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; }; then
        rm -rf "$VENV_BACKUP"; mv "$VENV" "$VENV_BACKUP" || return 1
    fi
    if ! install_all; then
        if [ -d "$VENV_BACKUP" ]; then rm -rf "$VENV"; mv "$VENV_BACKUP" "$VENV"; fi
        return 1
    fi
    rm -rf "$VENV_BACKUP"
    save_libs
    echo "=== Setup complete ==="
}
logged_setup() {    # on screen and in data/setup.log
    do_setup 2>&1 | tee "$SETUP_LOG"
    return "${PIPESTATUS[0]}"
}

notify() { command -v notify-send >/dev/null && notify-send -i dialog-error "Kite Chart" "$1"; echo "$1" >&2; }

if [ "${1:-}" = "--install" ]; then
    logged_setup
    exit
fi

if [ "${1:-}" = "--setup" ]; then
    # Running inside the terminal window opened below.
    if logged_setup; then
        if [ -f "$NEW_KEYRING" ]; then
            rm -f "$NEW_KEYRING"
            echo
            echo ">> A keyring was installed. LOG OUT of the desktop and back in once, then open"
            echo "   Kite Chart: your normal login password then unlocks the keyring by itself."
            echo "   Press Enter to close."
            read -r _
            exit 0
        fi
        echo "Starting Kite Chart..."
        setsid bash "$SELF" --run >/dev/null 2>&1 < /dev/null &
        sleep 2
        exit 0
    fi
    echo
    echo "!!! Setup FAILED — see the messages above (also in data/setup.log)."
    echo "    Opening Kite Chart again retries it. Press Enter to close."
    read -r _
    exit 1
fi

if [ "${1:-}" != "--run" ] && needs_setup; then
    if [ -t 0 ]; then
        exec bash "$SELF" --setup
    fi
    # Launched by double-click: open a terminal so the user can see progress
    # and type the password.
    if command -v xfce4-terminal >/dev/null; then
        exec xfce4-terminal --title="Kite Chart setup" -x bash "$SELF" --setup
    elif command -v gnome-terminal >/dev/null; then
        exec gnome-terminal -- bash "$SELF" --setup
    fi
    for term in konsole mate-terminal lxterminal qterminal xterm x-terminal-emulator; do
        command -v "$term" >/dev/null || continue
        if [ "$term" = mate-terminal ]; then exec mate-terminal -x bash "$SELF" --setup; fi
        exec "$term" -e bash "$SELF" --setup
    done
    for term in kgx ptyxis; do
        command -v "$term" >/dev/null && exec "$term" -- bash "$SELF" --setup
    done
    notify "No terminal found to run setup. Run: $SELF --setup"
    exit 1
fi

# Already running? The backend port is taken -> just tell the user.
PORT="$(python3 -c "import json;print(json.load(open('data/config.json')).get('server',{}).get('port',5000))" 2>/dev/null || echo 5000)"
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
    notify "Kite Chart is already running (port $PORT in use). Close the other Kite Chart window first."
    exit 0
fi

# Automatic updates from GitHub, for this PC and this folder (unless turned off
# with update.sh --off). In the background: the app doesn't wait for it.
bash "$APP_DIR/launcher/update.sh" --auto >/dev/null 2>&1 < /dev/null &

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
