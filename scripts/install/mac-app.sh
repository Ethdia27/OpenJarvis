#!/usr/bin/env bash
# mac-app.sh — build the OpenJarvis Mac app from this checkout and install it.
#
# The app runs the Jarvis server from the first checkout it finds, and
# ~/OpenJarvis is one of the places it looks, so keep the checkout there:
#
#   git clone https://github.com/<owner>/OpenJarvis.git ~/OpenJarvis
#   ~/OpenJarvis/scripts/install/mac-app.sh
#
# Safe to run again after `git pull`. Works with the bash 3.2 macOS ships.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APP_NAME="OpenJarvis.app"
APP_DIR="${OPENJARVIS_APP_DIR:-/Applications}"
TARGET_DIR="$ROOT/frontend/src-tauri/target"
BUILT="$TARGET_DIR/release/bundle/macos/$APP_NAME"

say() { printf '\n==> %s\n' "$*"; }
die() {
    printf '\nStopped: %s\n' "$*" >&2
    exit 1
}

# ---- checks, before anything is changed ----
[[ "$(uname -s)" == "Darwin" ]] || die "this script only runs on a Mac."
if ! xcode-select -p >/dev/null 2>&1; then
    xcode-select --install >/dev/null 2>&1 || true
    die "Apple's developer tools are missing. Click Install in the window that opened, wait for it to finish, then run this again."
fi
# Matched by path: macOS cuts long program names short, so a name can miss.
if pgrep -f "$APP_NAME/Contents/MacOS/" >/dev/null 2>&1; then
    die "OpenJarvis is open. Click its icon in the menu bar, choose Quit OpenJarvis, then run this again."
fi

port_owner() { lsof -nP -tiTCP:8000 -sTCP:LISTEN 2>/dev/null | head -n 1; }
pid="$(port_owner || true)"
if [[ -n "$pid" ]]; then
    owner="$(ps -o command= -p "$pid" || true)"
    # Older builds of the app left their server running after they quit.
    if [[ "$owner" != "$ROOT/.venv/"*" serve "* ]]; then
        die "another program is using port 8000: $owner (process $pid). Stop it, then run this again."
    fi
    say "Stopping the Jarvis server the app left running"
    kill "$pid"
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        [[ -n "$(port_owner || true)" ]] || break
        sleep 1
    done
    [[ -z "$(port_owner || true)" ]] ||
        die "the old Jarvis server did not stop. Restart your Mac, then run this again."
fi

export PATH="$PATH:$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin"
command -v uv >/dev/null 2>&1 || die "'uv' is missing. Run the OpenJarvis installer first."

# ---- build tools ----
say "Checking build tools"
bash "$ROOT/scripts/install/install-rust.sh"

node_ok() {
    command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 &&
        node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=22)?0:1)'
}
if ! node_ok; then
    # Kept inside the build folder, so it never replaces a Node you use.
    case "$(uname -m)" in
        arm64) node_arch=arm64 ;;
        *) node_arch=x64 ;;
    esac
    base="https://nodejs.org/dist/latest-v22.x"
    mkdir -p "$TARGET_DIR/node"
    sums="$(curl -fsSL "$base/SHASUMS256.txt")"
    line="$(printf '%s\n' "$sums" | grep "darwin-$node_arch.tar.gz\$")" ||
        die "could not find Node.js for this Mac."
    file="${line##* }"
    curl -fL --progress-bar -o "$TARGET_DIR/node/$file" "$base/$file"
    (cd "$TARGET_DIR/node" && printf '%s\n' "$line" | shasum -a 256 -c - >/dev/null) ||
        die "the Node.js download was damaged. Run this again."
    tar -xzf "$TARGET_DIR/node/$file" -C "$TARGET_DIR/node"
    export PATH="$TARGET_DIR/node/${file%.tar.gz}/bin:$PATH"
    node_ok || die "the downloaded Node.js does not run on this Mac."
fi

# ---- server, with the same packages the app asks for at launch ----
say "Setting up the Jarvis server"
cd "$ROOT"
uv sync --extra desktop --extra inference-cloud --extra inference-google \
    --group desktop-native --inexact

# ---- app ----
say "Building the app (the first time takes a while)"
cd "$ROOT/frontend"
npx -y npm@11.19.0 ci
# The updater follows official releases and would replace this build.
VITE_OPENJARVIS_NO_UPDATER=1 npx tauri build --bundles app
[[ -d "$BUILT" ]] || die "the build finished without producing $APP_NAME."

# ---- settings ----
# The Dock does not pass Terminal's variables to apps, so a hosted model and
# its key are handed over once. The app moves the key into the Mac's Keychain
# and deletes the file when it first opens.
say "Copying your model settings"
cd "$ROOT"
uv run --no-sync python - <<'PY'
import json
import os
from pathlib import Path

from openjarvis.core.config import load_config

home = Path.home() / ".openjarvis"
source = home / "inference.json"
config = load_config()
model = config.intelligence.default_model
if source.exists():
    print("The app already has a model source; left as it is.")
elif config.engine.default != "cloud" or not model:
    print("No hosted model is set up. The app will ask which one to use.")
else:
    home.mkdir(exist_ok=True)
    chosen = {"kind": "custom", "confirmed": True, "engine": "cloud", "model": model}
    source.write_text(json.dumps(chosen, indent=2) + "\n")
    print(f"The app will use {model}.")

names = (
    "OPENROUTER_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "TAVILY_API_KEY",
)
keys = {name: os.environ[name].strip() for name in names if os.environ.get(name)}
if keys:
    home.mkdir(exist_ok=True)
    path = home / "cloud-keys.env"
    old = path.read_text().splitlines() if path.exists() else []
    kept = [line for line in old if line.split("=", 1)[0].strip() not in keys]
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        out.write("\n".join(kept + [f"{k}={v}" for k, v in keys.items()]) + "\n")
    path.chmod(0o600)
    print("Keys handed to the app: " + ", ".join(keys))
elif config.engine.default == "cloud":
    print("No API key found in this Terminal window, so the app may ask for one.")
PY

# ---- install ----
say "Installing"
if [[ ! -w "$APP_DIR" ]]; then
    APP_DIR="$HOME/Applications"
    mkdir -p "$APP_DIR"
fi
if [[ -e "$APP_DIR/$APP_NAME" ]]; then
    previous="$TARGET_DIR/previous-app-$(date +%Y%m%d%H%M%S)"
    mkdir -p "$previous"
    mv "$APP_DIR/$APP_NAME" "$previous/"
    echo "Your previous copy is in $previous"
fi
cp -R "$BUILT" "$APP_DIR/"
open "$APP_DIR/$APP_NAME"

cat <<EOF

Done. OpenJarvis is in $APP_DIR and is opening now.

  Tap  Option+Shift+Space   open or close the panel
  Hold Option+Shift+Space   talk

Your Mac asks for the microphone the first time you talk, and for screen
recording the first time you ask about your screen.
EOF
