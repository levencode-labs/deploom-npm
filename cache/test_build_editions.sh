#!/usr/bin/env bash
set -euo pipefail

builder="$(cd -- "$(dirname -- "$0")" && pwd -P)/build-editions.sh"
temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"' EXIT
export TEST_COMMIT=0123456789abcdef0123456789abcdef01234567
export PATH="$temp:$PATH"

cat > "$temp/git" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
case "$*" in
    "rev-parse HEAD") echo "$TEST_COMMIT" ;;
    "rev-list --first-parent --count $TEST_COMMIT") echo 123 ;;
    *) exit 2 ;;
esac
STUB

cat > "$temp/python" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
case "$1 $2" in
    "-m venv")
        [[ "$0" == "$TYPED_PYTHON" && ! -v PYTHONPATH ]]
        mkdir -p "$3/bin"
        cp "$0" "$3/bin/python"
        exit 0
        ;;
    "-m pip" | "-c "*)
        [[ "$0" == "$RUNNER_TEMP/typed-release/bin/python" && ! -v PYTHONPATH ]]
        exit 0
        ;;
esac

case "$1" in
    cache/shards_v3.py)
        [[ "$0" == "$RUNNER_TEMP/records-venv/bin/python" && "$PYTHONPATH" == build/consumer-v2/src:cache ]]
        lane=legacy peer=typed site="$4"
        ;;
    cache/shards_v4.py)
        [[ "$0" == "$RUNNER_TEMP/typed-release/bin/python" && ! -v PYTHONPATH ]]
        lane=typed peer=legacy site="$5"
        ;;
    *) exit 2 ;;
esac
[[ "$site" == build/site && "${*: -4}" == "--revision 123 --trusted-commit $TEST_COMMIT" ]]

touch "$lane.started"
if [[ "$BUILD_CASE" != legacy-only ]]; then
    until [[ -e "$peer.started" ]]; do sleep 0.02; done
fi
if [[ "$BUILD_CASE" == "$lane-fails" ]]; then
    exit 3
fi
touch "$lane.done"
STUB
chmod +x "$temp/git" "$temp/python"

wait() {
    local status=0
    builtin wait "$@" || status=$?
    printf '%s\n' "$status" >> joined
    return "$status"
}
export -f wait

run_case() (
    export BUILD_CASE="$1"
    echo "$BUILD_CASE"
    mkdir "$temp/$BUILD_CASE"
    cd "$temp/$BUILD_CASE"
    export RUNNER_TEMP="$PWD/runtime" PYTHONPATH=unexpected
    mkdir -p "$RUNNER_TEMP/records-venv/bin" ci build/site
    cp "$temp/python" "$RUNNER_TEMP/records-venv/bin/python"
    unset TYPED_PYTHON
    if [[ "$BUILD_CASE" != legacy-only ]]; then
        export TYPED_PYTHON="$temp/python"
        touch ci/typed-reader-release.json ci/mcp-release.json
    fi
    if [[ "$BUILD_CASE" == prebuilt ]]; then
        mkdir build/site/v4
    fi

    trap 'result=$?; if (( result != 0 )); then cat build.log; fi' EXIT
    result=0
    timeout 10 bash "$builder" > build.log 2>&1 || result=$?
    [[ "$result" == "$2" ]]
    case "$BUILD_CASE" in
        both) [[ "$(cat joined)" == $'0\n0' && -e legacy.done && -e typed.done ]] ;;
        legacy-fails) [[ "$(cat joined)" == $'3\n0' && ! -e legacy.done && -e typed.done ]] ;;
        typed-fails) [[ "$(cat joined)" == $'0\n3' && -e legacy.done && ! -e typed.done ]] ;;
        legacy-only) [[ "$(cat joined)" == 0 && -e legacy.done && ! -e typed.started ]] ;;
        prebuilt) [[ ! -e joined && ! -e legacy.started && ! -e typed.started ]] ;;
    esac
)

run_case both 0
run_case legacy-fails 1
run_case typed-fails 1
run_case legacy-only 0
run_case prebuilt 1
