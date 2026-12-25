#!/usr/bin/env bash
set -euo pipefail

site=build/site
if [[ -e "$site/v4" || -L "$site/v4" ]]; then
    echo "Unexpected prebuilt typed edition at $site/v4" >&2
    exit 1
fi

commit="$(git rev-parse HEAD)"
revision="$(git rev-list --first-parent --count "$commit")"
sources=(knowledge/v2/records.json knowledge/v3/evidence-scopes.json)
identity=(--revision "$revision" --trusted-commit "$commit")

PYTHONPATH=build/consumer-v2/src:cache "$RUNNER_TEMP/records-venv/bin/python" \
    cache/shards_v3.py "${sources[@]}" "$site" "${identity[@]}" &
legacy_pid=$!

typed_pid=
if [[ -f ci/typed-reader-release.json ]]; then
    (
        unset PYTHONPATH
        cmp ci/typed-reader-release.json ci/mcp-release.json
        "${TYPED_PYTHON:?}" -m venv "$RUNNER_TEMP/typed-release"
        py="$RUNNER_TEMP/typed-release/bin/python"
        "$py" -m pip install --only-binary=:all: --require-hashes -r bin/posix-requirements.txt
        "$py" -c 'from ci.installed_release_guard import check_installed; check_installed("ci/mcp-release.json"); from deploom_mcp import shared_records_v4'
        "$py" cache/shards_v4.py "${sources[@]}" knowledge/v4/predicates.json "$site" "${identity[@]}"
    ) &
    typed_pid=$!
fi

status=0
if ! wait "$legacy_pid"; then
    echo "Knowledge v2/v3 build failed" >&2
    status=1
fi
if [[ -n "$typed_pid" ]] && ! wait "$typed_pid"; then
    echo "Knowledge v4 build failed" >&2
    status=1
fi
exit "$status"
