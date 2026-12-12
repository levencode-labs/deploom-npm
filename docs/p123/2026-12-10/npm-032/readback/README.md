# Public npm readback

The historical rehearsal on 2026-12-10 verified npm 0.2.31, the retained Stage A
source and its original MCP 0.2.34 lock. All four public archives matched the
286 files under `deploom_mcp/` in that published wheel. The npm registry
tarball matched the independently downloaded Windows asset byte for byte.
The CLI validated the signed GitHub subjects for the upstream contract and
all four tarballs, plus the signed npm SHA-512 subject.

The separate 0.2.32 observation at 10:52 UTC recorded HTTP 404 at the exact
registry version, Git tag and release endpoints. Its `commit` is the proposed
source supplied to the check. No published commit was established. Preserve
both observations and collect a new receipt after publication.

## Reproduction

Run from the repository root with Python 3.11 or later and GitHub CLI supporting
`gh attestation trusted-root`, `--source-digest` and `--signer-digest`.
The rehearsal used Python 3.13 and GitHub CLI 2.106.1. Public endpoints need
no GitHub token. The command writes JSON to stdout and uses a temporary
directory for the assets. No package code is installed or executed.

```sh
python -B -m unittest discover -s qualification/p123 -p test_read_npm.py
python -B qualification/p123/read_npm.py --version 0.2.31 --commit a000d33d72aa47fd734cc627a30bbf5c76d7a37d
python -B qualification/p123/read_npm.py --commit "$ACCEPTED_NPM_SHA"
```

For the last command supply the independently accepted full npm main SHA
at tag creation. The default check requires `latest` to point to 0.2.32 and
uses the 0.2.35 publication pin. Both modes follow the annotated tag, check
ancestry on main and validate the signed publication workflow and source.
Exit 0 means PASS, 1 means FAIL and 2 means BLOCKED. An unavailable endpoint,
unfinished workflow or unavailable trusted root cannot qualify a publication.
This readback complements the installed-client and rollback workflows.

## Second wave / Вторая волна

The PR-head observation is historical. The accepted npm commit is
`bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8`. Read both publications before
changing any runtime input. These examples use a POSIX shell with Python 3.12+
and a recent gh CLI. Retain failed observations separately.

```sh
python -B qualification/p123/read_npm.py --commit bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8 > ../npm-032.json
python -B qualification/p123/read_components.py --channel wave2 > ../wave2-components.json
python -B qualification/p123/prepare_wave2.py --npm-readback ../npm-032.json --mcp-readback ../wave2-components.json
```

The last command checks the live identities, then tests a separate native
qualification suite in a temporary directory. Pass `--output ../review-033`
to keep six proposed files outside this checkout. Review them before use.
The current locks and all historical qualification sources stay unchanged.
Review the full set of release inputs separately, run the four native targets
and keep signed v4 publication gated until a compatible release is installed.

Первая команда сверяет реальный npm 0.2.32 с принятым коммитом, вторая
проверяет выпущенные Core и MCP второй волны. Третья заново сверяет публичные
данные и проверяет подготовку отдельного набора тестов. При отсутствии релизов
она завершится с кодом 2 без изменений в проекте. Чтобы сохранить шесть файлов
для ревью, добавьте к ней `--output ../review-033`. Этот шаг не меняет
производственные зависимости и не создаёт теги. Для публикации по-прежнему
нужны полная проверка четырёх платформ и отдельная проверка совместимости
установленного читателя с подписанными данными.
