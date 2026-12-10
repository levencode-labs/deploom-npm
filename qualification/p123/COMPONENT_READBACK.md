# Component readback / Проверка опубликованных компонентов

From this repository root / Из корня репозитория (Python 3.12+, stdlib):

```sh
python -B qualification/p123/read_components.py
python -B qualification/p123/read_components.py --component core
python -B qualification/p123/read_components.py --component mcp
python -B qualification/p123/read_components.py --channel historical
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

Use the ordinary authorized Git identity and clean component clones. The preflight
fetches main and tags without walking obsolete submodule objects from unrelated
historical tags. It verifies fetch/push remotes, package, exact current main and
the gitlink at the intended MCP release commit. Run the component's preflight
without --push first. The explicit --push form creates an annotated tag and
pushes only that ref, without force, then verifies the remote tag and target.
Existing tags are never moved. If a local tag already exists without the
matching remote, inspect it before any retry. No bump, no commit, no credentials.

Из каталога, в котором рядом расположены три чистых клона. В клоне npm нужны
файлы PR 197. Первые две команды только проверяют условия. Последние две создают
и отправляют аннотированные теги, если ревизии и версия по-прежнему совпадают.
После выхода обоих релизов запустите проверку из начала этого документа.

```powershell
$tagger = (Resolve-Path ./deploom-npm/qualification/p123/tag_wave1.py).Path
function Invoke-DepLoomTag([string]$component, [switch]$Publish) {
    Push-Location -ErrorAction Stop "./deploom-$component"
    try {
        if ($Publish) { python -B $tagger $component --push }
        else { python -B $tagger $component }
        if ($LASTEXITCODE) { throw "Check $component origin, tag and current main" }
    } finally { Pop-Location }
}
Invoke-DepLoomTag core
Invoke-DepLoomTag mcp
Invoke-DepLoomTag core -Publish
Invoke-DepLoomTag mcp -Publish
```
