# Component readback / Проверка опубликованных компонентов

From this repository root / Из корня репозитория (Python 3.12+, stdlib):

```sh
python -B qualification/p123/read_components.py
python -B qualification/p123/read_components.py --component core
python -B qualification/p123/read_components.py --component mcp
python -B qualification/p123/read_components.py --channel historical
python -B qualification/p123/read_components.py --channel wave2
```

**EN.** Default: verify both public wave 1 releases. A single-component run
only covers that component. The historical control checks Core 0.1.22 and
MCP 0.2.34 against the frozen Stage A receipt; it cannot accept wave 1.
The verifier uses anonymous HTTPS GETs, reads archives in memory and
prints JSON. Exit 0 = PASS, 1 = FAIL (including mismatches), 2 = BLOCKED
(e.g. release HTTP 404, network unavailable, unfinished workflow).
Treat a successful readback as an observation at the reported time.
`hostImmutable` records GitHub's flag independently of SHA-256 checks;
null means unobserved. The command never installs code, writes locks,
publishes or establishes that clients loaded the bundled Skill.

**RU.** По умолчанию проверяются оба опубликованных компонента первой
волны. Запуск с `--component` проверяет только выбранный компонент.
Контроль `historical` сверяет Core 0.1.22 и MCP 0.2.34 с зафиксированным
отчётом Stage A и не подтверждает первую волну. Анонимные HTTPS GET,
чтение архивов в памяти, JSON в stdout. Коды выхода: 0 = PASS,
1 = FAIL (включая несовпадение данных), 2 = BLOCKED (например, HTTP 404
для релиза, сеть недоступна или workflow ещё не закончен). Результат
верен на момент проверки. Флаг GitHub `hostImmutable` независим от сверки
SHA-256; null означает отсутствие наблюдения. Утилита не устанавливает
код, не меняет locks, не публикует и не доказывает загрузку Skill клиентом.

| Wave 1 target / Цель | Commit / Коммит |
| --- | --- |
| Core 0.1.23 | `d9f6e149994c9587fe4c375d9e801008bf93e69d` |
| MCP 0.2.35 | `3cca15d1aa968464182fdd6efa172796eb92e873` |
| Core embedded in MCP / Core внутри MCP | `c82cc9ff459960f8e814516ef90a262243df32d6` |

**Checks / Проверки.** Annotated tag → exact target → green main and
release workflows → four public release assets → SHA256SUMS and evidence →
sdist source inventory → wheel RECORD, entry points, dependencies and exact
payload. MCP also checks its pinned manifest, embedded Core, Skill contract
and files, schemas and parser. The legacy `VERSION` file is source-pinned;
package versions come from pyproject.toml, PKG-INFO and METADATA.

Аннотированный тег → точный коммит → успешные main и release workflows →
четыре публичных файла → SHA256SUMS и evidence → исходники sdist →
RECORD, точки входа, зависимости и точный состав wheel. Для MCP дополнительно
сверяются manifest, встроенный Core, контракт и файлы Skill, схемы и парсер.
Старый файл `VERSION` проверяется по исходникам; версия пакета — по
pyproject.toml, PKG-INFO и METADATA.

**Reproducing source pins / Пересчёт контрольных сумм исходников.**
Use Git blob bytes at each pinned commit. Select packaging files
(LICENSE, README.md, pyproject.toml, setup.py), tests/test*.py and
tests/*_test.py. Core adds root *.py, VERSION, both schemas and document_locales/.
MCP adds MANIFEST.in, build_support.py, typescript_bundle.py, release-manifest.json,
src/deploom_mcp/, skills/deploom-upgrade/ and the contracts and scripts
listed in MANIFEST.in. Hash the sorted compact UTF-8 JSON map
`{relativePath: sha256Hex}` without a trailing newline. Generated packaging
metadata and separately verified bundles are excluded. For source comparison
only, Windows checkout CRLF maps to LF solely for the explicit paths in
`verify_distributions`; asset and wheel-to-sdist comparisons use exact bytes.

Для каждого закреплённого коммита используйте байты Git для перечисленных выше
файлов. Хешируйте компактный JSON-словарь `{путь: sha256Hex}` с сортировкой
ключей в UTF-8 без завершающего перевода строки. Сгенерированные метаданные
и отдельно проверяемые вложенные наборы исключены. Замена CRLF на LF допускается
только при сравнении исходников и только для явно перечисленных путей.
Файлы релиза и содержимое wheel относительно sdist проверяются побайтно.

## Guarded tag handoff / Создание тегов

The helper checks the component clone, both origin URLs, current main, version
and MCP gitlink. It fetches the fully qualified main ref with pruning and
implicit tag following disabled for that invocation. The tracking ref is
restored even if the previous fetch deleted it. Existing remote tags must be
annotated and point directly at the approved commit. The helper resumes an
interrupted push only for a matching local annotation. No tag is replaced.

Run this block from the parent of the npm, Core and MCP clones. The ZIP runs
from a unique temporary path. An existing release worktree is never used.
The first two commands check the components. The explicit --push form rechecks
the remote and sends just the verified tag. An existing correct remote tag is
reported as ALREADY PRESENT. Use only the missing component when resuming.

Из папки с клонами выполните блок целиком. Укажите полный SHA проверенного
коммита npm. При включённом prune скрипт восстанавливает origin/main без
изменения конфигурации и без очистки других ссылок. Уже отправленный правильный
тег пропускается. Локальный тег после прерванной отправки можно использовать
повторно при совпадении объекта, версии и текста аннотации. При расхождении
скрипт останавливается. Папка deploom-release-check не используется.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $revision = Read-Host 'Reviewed npm commit (40 hex characters)'
    if ($revision -notmatch '^[0-9a-fA-F]{40}$') { throw 'Expected a full commit ID' }
    $bundle = Join-Path $env:TEMP ("deploom-" + [guid]::NewGuid() + ".zip")
    git -C ./deploom-npm fetch --no-prune --no-prune-tags --no-tags --no-recurse-submodules --refmap= origin $revision
    if ($LASTEXITCODE) { throw 'Fetch failed' }
    git -C ./deploom-npm archive --format=zip --output="$bundle" "${revision}:qualification/p123" __main__.py tag_wave1.py read_components.py
    if ($LASTEXITCODE) { throw 'Archive failed' }
    foreach ($component in 'core','mcp') {
        python -I -B $bundle $component --repo "./deploom-$component"
        if ($LASTEXITCODE) { throw "Preflight failed for $component" }
    }
    foreach ($component in 'core','mcp') {
        python -I -B $bundle $component --repo "./deploom-$component" --push
        if ($LASTEXITCODE) { throw "Check $component before retrying" }
    }
}
```

## Wave 2 / Вторая волна

`--channel wave2` checks MCP 0.2.36 at `435cd5be866336cc832aaa37163ba20cf8e58fff`
and reuses the published Core 0.1.23 at `d9f6e149994c9587fe4c375d9e801008bf93e69d`.
The MCP manifest pins that same Core and Skill 2.0.34.
The source pin covers 304 original files. A missing public release returns
BLOCKED. A passing CI artifact alone cannot provide a release lock.

В режиме `--channel wave2` проверяются MCP 0.2.36 и ранее выпущенный Core
0.1.23. В этот MCP входит тот же коммит Core, что и в отдельный выпуск,
и Skill 2.0.34. Проверка охватывает 304 исходных файла. До публикации
релиза статус остаётся BLOCKED. Для обновления npm нужен хеш опубликованного wheel.
