#!/usr/bin/env bats

setup() {
    TEST_TMPDIR=$(mktemp -d)
    export HOME="$TEST_TMPDIR/home"
    export LOG="$TEST_TMPDIR/calls.log"
    export OPENJARVIS_APP_DIR="$TEST_TMPDIR/Applications"
    mkdir -p "$HOME" "$OPENJARVIS_APP_DIR" "$TEST_TMPDIR/stubs"
    : > "$LOG"

    # A throwaway checkout, so the build never lands in the real one.
    export ROOT="$TEST_TMPDIR/OpenJarvis"
    mkdir -p "$ROOT/scripts/install" "$ROOT/frontend/src-tauri"
    cp "$BATS_TEST_DIRNAME"/../../../scripts/install/{mac-app,install-rust}.sh "$ROOT/scripts/install/"
    export SCRIPT="$ROOT/scripts/install/mac-app.sh"

    export PY="${OPENJARVIS_TEST_PYTHON:-$(command -v python3)}"
    export PYTHONPATH="$BATS_TEST_DIRNAME/../../../src"
    unset OPENROUTER_API_KEY OPENAI_API_KEY ANTHROPIC_API_KEY GEMINI_API_KEY
    unset TAVILY_API_KEY OPENJARVIS_HOME OPENJARVIS_CONFIG

    stub uname 'case "$1" in -m) echo arm64 ;; *) echo "${FAKE_OS:-Darwin}" ;; esac'
    stub xcode-select 'exit "${XCODE_EXIT:-0}"'
    stub pgrep 'exit "${APP_RUNNING:-1}"'
    stub curl 'exit 0'
    # The port stays busy until the process holding it is killed.
    stub lsof '[[ -z "$SERVER_PID" ]] || ! kill -0 "$SERVER_PID" 2>/dev/null || echo "$SERVER_PID"'
    stub ps 'echo "$SERVER_COMMAND"'
    stub cargo 'exit 0'
    stub node 'exit 0'
    stub npm 'exit 0'
    stub open 'exit 0'
    stub npx 'if [[ "$1 $2" == "tauri build" ]]; then
        echo "updater=$VITE_OPENJARVIS_NO_UPDATER" >> "$LOG"
        mkdir -p src-tauri/target/release/bundle/macos/OpenJarvis.app
        echo new > src-tauri/target/release/bundle/macos/OpenJarvis.app/version
    fi'
    stub uv 'if [[ "$1" == run ]]; then exec "$PY" -; fi'
    export PATH="$TEST_TMPDIR/stubs:/usr/bin:/bin"
}

stub() {
    printf '#!/usr/bin/env bash\necho "%s $*" >> "$LOG"\n%s\n' "$1" "$2" > "$TEST_TMPDIR/stubs/$1"
    chmod +x "$TEST_TMPDIR/stubs/$1"
}

hosted_config() {
    mkdir -p "$HOME/.openjarvis"
    printf '[engine]\ndefault = "cloud"\n[intelligence]\ndefault_model = "openrouter/a/b"\n' \
        > "$HOME/.openjarvis/config.toml"
}

teardown() {
    [[ -n "${TEST_TMPDIR:-}" ]] && rm -rf "$TEST_TMPDIR"
}

@test "builds, hands over a hosted model and its key, and installs" {
    hosted_config
    OPENROUTER_API_KEY=example-value run bash "$SCRIPT"
    echo "$output"
    [ "$status" -eq 0 ]
    [ -d "$OPENJARVIS_APP_DIR/OpenJarvis.app" ]
    grep -q "updater=1" "$LOG"
    grep -q "^open $OPENJARVIS_APP_DIR/OpenJarvis.app" "$LOG"
    grep -q '"model": "openrouter/a/b"' "$HOME/.openjarvis/inference.json"
    grep -q '^OPENROUTER_API_KEY=example-value$' "$HOME/.openjarvis/cloud-keys.env"
    [ "$(stat -c %a "$HOME/.openjarvis/cloud-keys.env" 2>/dev/null || stat -f %Lp "$HOME/.openjarvis/cloud-keys.env")" = 600 ]
    [[ "$output" != *example-value* ]]
}

@test "keeps an existing model source and the previous app" {
    hosted_config
    echo '{"kind":"ollama"}' > "$HOME/.openjarvis/inference.json"
    mkdir -p "$OPENJARVIS_APP_DIR/OpenJarvis.app"
    echo old > "$OPENJARVIS_APP_DIR/OpenJarvis.app/version"
    run bash "$SCRIPT"
    echo "$output"
    [ "$status" -eq 0 ]
    [ "$(cat "$HOME/.openjarvis/inference.json")" = '{"kind":"ollama"}' ]
    [ "$(cat "$OPENJARVIS_APP_DIR/OpenJarvis.app/version")" = new ]
    [ "$(cat "$ROOT"/frontend/src-tauri/target/previous-app-*/OpenJarvis.app/version)" = old ]
}

@test "stops a server the app left running, and carries on" {
    sleep 60 3>&- &
    left=$!
    SERVER_PID=$left SERVER_COMMAND="$ROOT/.venv/bin/python $ROOT/.venv/bin/jarvis serve --port 8000" \
        run bash "$SCRIPT"
    echo "$output"
    [ "$status" -eq 0 ]
    ! kill -0 "$left" 2>/dev/null
    [ -d "$OPENJARVIS_APP_DIR/OpenJarvis.app" ]
}

@test "stops before changing anything when it cannot continue" {
    FAKE_OS=Linux run bash "$SCRIPT"
    [ "$status" -eq 1 ]
    XCODE_EXIT=1 run bash "$SCRIPT"
    [ "$status" -eq 1 ]
    [[ "$output" == *"developer tools"* ]]
    APP_RUNNING=0 run bash "$SCRIPT"
    [ "$status" -eq 1 ]
    [[ "$output" == *"OpenJarvis is open"* ]]
    sleep 60 3>&- &
    SERVER_PID=$! SERVER_COMMAND="python other.py serve " run bash "$SCRIPT"
    [ "$status" -eq 1 ]
    [[ "$output" == *"port 8000: python other.py"* ]]
    kill "$!"
    ! grep -q "^uv\|^npx" "$LOG"
}
