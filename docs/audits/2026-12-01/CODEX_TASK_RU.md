# DepLoom: завершить квалификацию до модельных испытаний

## Цель и граница задания

Продолжи уже выполненную работу, доведи оставшиеся инженерные проверки до
воспроизводимого результата и подготовь отдельный запуск сравнения Codex.
В рамках этого задания **не запускай платные модельные вызовы**. Работай с кодом,
публичными пакетами, CI и no-model проверками. Не ищи и не читай пользовательские
API-ключи, глобальные клиентские конфигурации или auth.json.

Рабочий охват: `levencode-labs/deploom-core`, `deploom-mcp`, `deploom-npm`,
`deploom-playground`. Migrator, BlastRadius и корпоративный GitLab сюда не входят.
Не выпускай стабильные runtime-пакеты в рамках этого задания.

Checkpoint составлен 1 декабря 2026 года. Это продолжение с конкретными
незакрытыми gates, а не новый аудит с нуля. Сначала прочитай этот файл,
`qualification/codex-trials/DOCKER_RUNNER.md`, соседние retained receipts и
проверь актуальные heads/PR/checks. Если они изменились, сохрани новые наблюдения;
не подменяй ими исторические результаты.

## Что уже сохранено

| Компонент | Состояние | Точный источник |
| --- | --- | --- |
| Core main | До нового retention fix | `1113e47d93e3129ff7cd9018b6be22573775bed2` |
| MCP PR 84 | MERGED, наблюдаемость Windows watcher | main `4c8764783cac45bd0319d6c265ad08cc8b6490ea` |
| npm PR 188 | MERGED, квалификация установленного кандидата на четырёх платформах | main `44417a522109f299f8f705c31417e6e6300439f3` |
| Playground | CVSS 4 / PR 19 и browser/pages checks приняты | main `dadc2c9d9f69e0e8ec65bb924f84ea5bc4534bb9` |
| Core PR 50 | OPEN, код исправления готов; macOS не получил runner | head `fe659e7b7cd40ff5ae974cf22c1787104cdd11b9` |
| npm PR 187 | OPEN, подготовленные 1541 records; public-cache gate FAIL | head `40b3b9b5a7491a5a986f3160b29eeb93351f7b38` |
| npm PR 189 | OPEN, runner и production CLI; native namespace gate FAIL | диагностированный head `6abdeeeb0f55309dcb3d6771374dc3a9af9c58c3`; текущую ветку проверить отдельно |

PR: [Core 50](https://github.com/levencode-labs/deploom-core/pull/50),
[MCP 84](https://github.com/levencode-labs/deploom-mcp/pull/84),
[npm 187](https://github.com/levencode-labs/deploom-npm/pull/187),
[npm 188](https://github.com/levencode-labs/deploom-npm/pull/188),
[npm 189](https://github.com/levencode-labs/deploom-npm/pull/189).

PR 188 проверяет exact installed wheel: 315 исходных файлов, кроме
пересоздаваемого pip `RECORD` (в wheel всего 316 файлов),
и отклоняет посторонние package entries, в том числе native shadow module после
подмены RECORD. Aggregate требует полную матрицу `linux-x64`, `linux-arm64`,
`darwin-arm64`, `win32-x64`. Lifecycle, corruption, offline/mirror и
old→candidate→old проверки сохранены. Это `NONPUBLISHING_QUALIFICATION`;
`runtimeReleaseAccepted` остаётся `false`.

Main run [46653521444](https://github.com/levencode-labs/deploom-npm/actions/runs/46653521444)
прошёл на exact npm main `44417a5…`. Он квалифицирует прежний MCP/Core candidate,
**не Core PR 50**. Сохрани этот baseline; после repin нужен новый полный run.

## 1. Закрыть Core gate и связать новый установленный runtime

### Наблюдавшийся дефект

MCP PR 84 не менял production guard. На PR source Windows series прошла 12/12,
но на main run
[46650876381](https://github.com/levencode-labs/deploom-mcp/actions/runs/46650876381)
прошло 11/12: attempt 10 отказал по `SOURCE_CONTINUITY`. Позднее directory event
для `packages/legacy` попало в RETENTION после matching capture. Strict install
завершился с кодом 0, owned-tree cleanup прошёл, живых descendants не осталось.
Наблюдения после verdict не доказывают, кто и когда породил событие.

Это отдельный failure; исторический run 46615397868 и
[MCP issue 53](https://github.com/levencode-labs/deploom-mcp/issues/53) остаются
самостоятельными незакрытыми доказательствами. Не объявляй их причину найденной
по аналогии и не удаляй неуспешную попытку из denominator.

### Уже реализованное исправление

Core PR 50 разрешает ровно один дополнительный полный capture, только когда
первый manifest совпал и единственный retention refusal — healthy
`RELEVANT_EVENT`. Сохраняются исходный deadline, watcher identity и полная
история. Принятый event-prefix cursor позволяет поглотить лишь события,
уже покрытые повторным полным capture. Новые события остаются видимыми.

Mismatch, overflow, delivery failure, замена root/project identity,
нездоровый watcher thread, arm/stop errors и непрерывные новые события остаются
fail-closed. Нельзя заменить это debounce sleep, игнорированием directory events
или безусловным retry.

Локально: 31 focused check PASS, 2 native-only SKIP. На native Windows обе
матрицы Python 3.12/3.14 выполнили по 873 теста, включая все 10 новых retention
controls и native watcher tests. Run
[46656103174](https://github.com/levencode-labs/deploom-core/actions/runs/46656103174):
6 SUCCESS; три macOS jobs не стартовали. GitHub annotations:
`The job was not acquired by Runner of type hosted even after multiple attempts`
и notice о capacity constraints macOS arm64. Это infra cancellation, а не PASS.

### Действия

1. Проверь актуальные required checks PR 50 и доступность исходного macOS ARM
   runner. Если инфраструктура снова доступна, выполни ограниченный retry именно
   оставшихся gates, сохранив предыдущую attempt и причину. Не меняй OS/arch,
   Python matrix, обязательность тестов или timeouts ради зелёного статуса.
2. При успешной полной матрице и review merge PR 50. Если runner по-прежнему
   недоступен, сохрани конкретный блокер; не продолжай бесконечные retries.
3. Создай MCP ветку от актуального main. Приложенный
   `mcp-retention-compat.patch` подготовлен против `4c876478…`; сначала
   `git apply --check`, затем `git apply` и review diff. Он лишь сохраняет kwargs диагностической
   обёртки и ограниченную историю нескольких capture/filter вызовов.
4. Repin gitlink `upstream/deploom` на фактический merged Core SHA. Обнови
   canonical release inventory скриптом, затем проверь его:

```sh
git -C upstream/deploom fetch origin "$ACCEPTED_CORE_SHA"
git -C upstream/deploom checkout --detach "$ACCEPTED_CORE_SHA"
git add upstream/deploom
python scripts/update_release_manifest.py
python scripts/update_release_manifest.py --check
PYTHONPATH=src python -B -m unittest discover -s tests -p test_react_workspace_smoke_diagnostics.py -v
```

`ACCEPTED_CORE_SHA` должен быть получен из подтверждённого merge, не из PR head.
Сохрани полный MCP CI и Windows series, включая каждый неуспешный запуск.
После merge используй новый main-built wheel artifact, проверь ZIP и wheel SHA,
Core inventory и canonical Skill contract. Не смешивай PR wheel и main receipt.

5. Repin `qualification/postmerge-cli/stage.py` и соответствующий workflow npm
   на согласованный набор source/run/artifact/wheel/Core/Skill identities.
   Запусти всю исходную матрицу четырёх платформ. Перегенерируй aggregate из
   реальных retained receipts. Требуются прежние lifecycle/rollback/corruption,
   installed-wheel и offline/mirror gates. Версии стабильных пакетов не публикуй.

## 2. Завершить knowledge admission без подмены сетевых ошибок

PR 187 подготовил 1541 records, 697 packages, 1527 exact transitions,
237 fixture-behavior records; selected major milestone 30/30. Ранее были
1532 / 1521 / 228 / 24/30. Это exact fixture evidence и `ADVISORY_ONLY`,
не совместимость произвольного проекта или всего npm ecosystem.

Три разных наблюдения должны оставаться раздельными:

| Наблюдение | Результат и допустимый вывод |
| --- | --- |
| Publication run 46633001685 | Sign/deploy успешны, installed readback: v1/v2 READY, v3 UNKNOWN / KNOWLEDGE_REFRESH_FAILED. Данные развернуты, readback не принят. |
| Windows run 46651657387 | Warm v1 дал 200 с теми же 765 bytes, другим ETag и Last-Modified на одну секунду. Строгий 304/0-body gate FAIL; причина metadata drift не доказана. |
| Windows run 46656467217 | Первый cold GET `/v1/cache.json` дал HTTP 503; до warm фазы не дошло. Это availability failure, не повторное доказательство ETag drift. |

Runs:
[publication](https://github.com/levencode-labs/deploom-npm/actions/runs/46633001685),
[warm failure](https://github.com/levencode-labs/deploom-npm/actions/runs/46651657387),
[cold 503](https://github.com/levencode-labs/deploom-npm/actions/runs/46656467217).

Диагностика уже сохраняет bounded redacted transport/verifier observations,
atomic progress checkpoints, request identity и SHA fingerprints backend headers.
Она не добавляет запросы/retries и не меняет исходный результат. Не превращай
наблюдатель в fallback, который создаёт success после failure.

На checkpoint **1541 records ещё не опубликованы**. Подтверждённый ранее
deployed snapshot — revision 90, 1532 records. Его локальная signed assembly
прошла; это не подтверждает live-publication readback.

Дальнейшие действия:

1. Прочитай `knowledge-final-checkpoint.md` и оригинальные receipts рядом.
   Не начинай ещё один долгий full-corpus replay без конкретной гипотезы.
2. Установи причину/условия HTTP failure ограниченной диагностикой exact URLs,
   headers, source и deployment identity. Для ETag drift нужны наблюдения,
   различающие serving replicas и publication metadata; менять mtime только
   потому, что Last-Modified различался, оснований нет.
3. Если нужен code fix, добавь meaningful regression control и запускай gate
   на новом проверенном source. Если это подтверждённая внешняя недоступность,
   дождись конкретного восстановления и сохрани отдельно обоснованный run.
   Не делай цикл «пока зелёный», не допускай 200 вместо обязательного 304.
4. Перед возобновлением PR интегрируй текущий npm main обычным merge/rebase с
   сохранением доказательств: push-side records-admission правильно отклонил
   head 40b3b9b, потому что main 44417a5 ещё не его ancestor. PR synthetic merge
   этот gate проходил. Не ослабляй ancestry check.
5. Сохрани все records/signed/historical/exact-published/solver/renderer/security
   gates. После их принятия merge PR 187 и обычный подписанный publication run.
   Проверь точную опубликованную revision/count/index и свежий установленный
   reader на всём обязательном corpus/cohort. Лишь затем фиксируй 1541 как
   опубликованные и принимай новый knowledge binding.

Обе readbacks — released-runtime и fresh installed-reader — должны пройти.
OSV/v1/v2/v3 должны быть READY, v2/v3 — FRESH. Exact raw index, freshness и
signature hashes должны совпасть с approved candidate; одних revision/count
или одинакового окна времени недостаточно.

Воспроизводимые локальные проверки описаны в PR 187:

```sh
python -m unittest discover -s cache -v
python -m unittest discover -s ci -p test_precodex_knowledge_receipts.py -v
python -m unittest discover -s ci -p test_knowledge_query_cohorts.py -v
python -m unittest discover -s ci -p test_public_data_observations.py -v
python -m unittest discover -s ci -p test_public_cache_probe.py -v
python cache/coverage_map.py --check
python cache/major_priorities.py --check
```

Используй pinned consumer setup из workflow; системный Python без нужного
installed reader не является эквивалентной проверкой.

## 3. Довести настоящий Codex sandbox и runtime readiness

На source 6abdeeeb run
[46657576624](https://github.com/levencode-labs/deploom-npm/actions/runs/46657576624)
дал Ubuntu PASS, Windows PASS, real Docker synthetic boundary PASS,
production Codex CLI gate FAIL. Exact Codex 0.165.0 принял исправленный named
permission profile, затем bwrap вернул exit 1:

```text
No permissions to create a new namespace, likely because the kernel does not allow non-privileged user namespaces.
```

Контейнер был `network=none`, cleanup PASS. Сообщение не различает host sysctl,
Docker seccomp и другие security policies. Причина конкретного syscall denial
ещё не установлена. Сохрани `production-namespace-failure.json` и stderr.

Финальное продолжение PR 189 добавляет `namespace_diagnostics.py` и статический
`namespace_probe.c`. Они сравнивают одинаковый bounded probe на non-root host и
в неизменённой Docker boundary, сохраняют errno/kernel/LSM/seccomp/capabilities
и cleanup. Policy не изменяется; даже успешное завершение диагностического шага
не меняет FAIL production gate. Workflow сохраняет этот отдельный report после
production failure; сначала прочитай его фактический результат на текущем head.

```sh
python qualification/codex-trials/namespace_diagnostics.py \
  --image-id build/codex-production-client/image-id \
  --out build/new-namespace-diagnostics
```

Первоначальный run 46655137268 был отдельным exit 2 из-за отсутствовавшего
standalone `--permission-profile`; это исправлено по exact 0.165.0 schema/source.
Не возвращай legacy `--sandbox`, который в этом клиенте меняет путь разрешения
named policy. Текущий profile extends `:workspace` и добавляет `/workspace`,
`/cache`; защищённые builtin paths должны сохраняться.

Выполни no-model namespace diagnosis на host и внутри **той же** Docker boundary.
Сохрани kernel/security metadata и точные exit codes; не считай sysctl alone
доказательством причинности. Выбери поддерживаемую конфигурацию окружения.
Если нужен собственный seccomp profile, обоснуй каждое разрешение, проведи
независимое review и сохрани outer isolation и native outside-write denial.
Не используй privileged, blanket seccomp-unconfined, host execution fallback,
disable-sandbox или ослабление permissions лишь ради запуска.

После изменения должны пройти:

- обе исходные native fixture jobs без уменьшения 6-task matrix;
- реальная Docker boundary: mount isolation, независимый grader, detached-child
  timeout, cleanup, unrelated-container preservation и unknown-cost hold;
- exact production CLI: native workspace/cache writes разрешены, outside control
  запрещён, protected paths сохранены; оба experiment arms используют один image;
- настоящий `initialize` / `skills/list` без thread/turn: baseline без Skill,
  with-arm с exact enabled Skill;
- actual installed runtime readiness, описанный ниже.

### Подготовить exact runtime без model и без сети materializer

`prepare_runtime.py stage` связывает полный native aggregate с Linux archive,
wheel, Core/Skill identities и raw v3 index. Запускать его на произвольно
скачанном похожем archive нельзя. Materializer использует production reader
из этого portable Python, проверяет signatures, freshness, shards и OSV;
socket audit hook запрещает сеть. `seal` создаёт link-free runtime и полный
file inventory. Это подготовка входов, не runtime readiness PASS.

Все downloads выполняй заранее как отдельный шаг: exact GitHub artifacts и
original OSV assets, metadata SHA/size, safe extraction. Не используй live URL
внутри offline materialization. Реальные signed freshness windows должны быть
действующими; истёкший snapshot нельзя «починить» часами или policy bypass.

Ниже `ACCEPTED_*` — значения из нового полного согласованного acceptance,
`SIGNED_PAGES` — распакованный подписанный artifact, `OSV_INPUT` — оригинальные
manifest.json и gzip database. Все output directories должны быть новыми.

```sh
python qualification/codex-trials/production_image.py \
  --out build/new-production-client --archive-cache build/codex-client-archives

python qualification/codex-trials/prepare_runtime.py stage \
  --acceptance "$ACCEPTED_MANIFEST" --npm-commit "$ACCEPTED_NPM_SHA" \
  --archive "$ACCEPTED_LINUX_TGZ" --wheel "$ACCEPTED_MCP_WHEEL" \
  --pages "$SIGNED_PAGES" --index-sha256 "$ACCEPTED_V3_INDEX_SHA" \
  --out build/new-runtime-stage

build/new-runtime-stage/source/runtime/bin/python3.13 -I -B \
  qualification/codex-trials/materialize_runtime_cache.py \
  --pages "$SIGNED_PAGES" --osv-input "$OSV_INPUT" \
  --records build/new-runtime-stage/source/knowledge/records \
  --osv build/new-runtime-stage/source/knowledge/osv \
  --expected-index-sha256 "$ACCEPTED_V3_INDEX_SHA" \
  --expected-revision "$ACCEPTED_REVISION" --expected-records "$ACCEPTED_RECORDS" \
  --expected-osv-tag "$ACCEPTED_OSV_TAG" --expected-osv-sha256 "$ACCEPTED_OSV_SHA" \
  --output build/new-runtime-stage/evidence/cache.json

python qualification/codex-trials/prepare_runtime.py seal \
  --stage build/new-runtime-stage --out build/new-sealed-runtime \
  --image-id build/new-production-client/image-id --executor build/new-executor.json

python qualification/codex-trials/docker_runner.py check-runtime \
  --config build/new-executor.json --out build/new-runtime-ready.json
```

Первая команда должна завершиться `PASS_PRODUCTION_CLI_NO_MODEL` на поддерживаемом
host. Наличие image-id после неудачного probe не означает принятие sandbox.
На checkpoint локальные stage → signed materialization → seal уже выполнены
для прежнего accepted main candidate: см. `runtime-assembly-checkpoint.json`.
Это `PASS_LOCAL_ASSEMBLY`; production native sandbox и installed Docker readiness
по-прежнему не приняты. Повторять эту старую сборку только ради ещё одного PASS
не требуется; дальнейшая сборка должна решать конкретную проверку нового binding.

`check-runtime` требует non-root operator с local Linux Docker. Нужны actual
installed MCP/embedded Core identity, helper/Python PATH, readonly cache,
FRESH signed six-query lookup и реальное обнаружение Skill. Проверка не требует
выбора model, budget или credentials. Добавь этот согласованный сборочный шаг
в CI и сохрани artifact receipts. Не выставляй READY на основании лишь unit tests.

### Старые принятые входы для воспроизведения сборки

Они пригодны для **OLD_PUBLISHED_CORPUS_ASSEMBLY_VALIDATION**, пока свежи.
Они не содержат Core PR 50 и prepared 1541 corpus. После принятия нового runtime
и publication замени набор целиком, не смешивай старые receipts с новыми pins.

| Binding | Exact value |
| --- | --- |
| Accepted npm source / run | `44417a522109f299f8f705c31417e6e6300439f3` / `46653521444` |
| Acceptance artifact / ZIP SHA | `15491948278` / `d87a2d4a01b33109e3b32528bbbc35c108061a37a80a6db8bf6d92a5440213a9` |
| Linux artifact / ZIP SHA | `15491166767` / `37332fdad92c55c94038b7dc040bc405c2eb32d0a8a737a26002d807eb56d4b4` |
| Linux TGZ SHA | `cb51b6ca73b80c72bd98a63eb8974f4cef4b311121f232366a9d52aa046c5611` |
| MCP source | `50138fc7ef8ea949bf9e3bc8269691500e7b212d` |
| Core source | `1113e47d93e3129ff7cd9018b6be22573775bed2` |
| MCP wheel SHA | `2690db9ac72d9146327817bff9651c45708c8baea276ca15a21860dc63443f63` |
| Core inventory SHA | `f3e3dc34fbfd15f5b1e5bdc8c13d2b9ba9a4b43db71f4a5c7cc1266a6668c540` |
| Canonical Skill SHA | `b0b7736e705ce670728e7c1718f961d56f53b4750a420bc5132c4681df10b250` |
| Signed candidate run / artifact | `46633001685` / `15480766978` |
| Signed candidate ZIP SHA | `f5848ceab1b92dd7b5961f1206fba8b4ee28c162d819f62ac4bae7d1acfc03c1` |
| Knowledge identity | revision `90`, records `1532` |
| Raw signed v3 index SHA | `24d5f8af19c55fe37bb6c49a4649a344ad96adba9bf78ec4a1d2fc89795b7a4d` |
| OSV tag | `osv-1796038397-d847d5e30c66e469` |
| Original OSV manifest SHA | `ce7869b82fb38fc486432504200c1ba728104aecf0e7a78e1d4ce2ace6700018` |
| Compressed OSV database SHA | `d847d5e30c66e469b4637f043869ac1eb1e3c81995e2c3795604fed20c75b680` |

Signed-candidate и реально deployed Pages artifacts имели bidirectional parity
всех 493 файлов. Используй retained signed-candidate (90 days); короткоживущий
github-pages artifact истекает 2 декабря. Knowledge freshness expiresAt
`1796728282`, OSV expires `1796643197`; проверяй их относительно реального времени.

## 4. Сохранить эксперимент, но пока не выполнять его

Frozen fixture source **не repin на новый runtime**:
`b3b65d20ae8fce2d181486699ae38125d2e18a3f`.
Node `24.18.0`, npm `11.16.0`, Codex `0.165.0`.

| Task | Exact migration |
| --- | --- |
| chalk | 4.1.2 → 5.6.2 |
| commander | 4.1.1 → 7.0.0 |
| express | 4.18.1 → 5.2.1 |
| prettier | 2.8.8 → 3.0.0 |
| zod | 3.25.76 → 4.6.7 |
| typescript | 5.9.2 → 6.0.3 |

Два arms (`without-deploom`, `with-deploom`), два repeats: всего 24 assignments,
порядок AB затем BA для каждой задачи. На checkpoint все **24 NOT_RUN**,
model calls **0**, model API requests **0**. Synthetic agent и no-model CLI
probes не являются модельными испытаниями.

```sh
python -m unittest discover -s qualification/codex-trials -p 'test_*.py' -v
python qualification/codex-trials/trials.py prepare --out build/new-codex-preflight
```

Будущий model stage — отдельное разрешённое действие после инженерного READY.
Для него нужны выбранные пользователем model и budget, актуальные pricing source
и ставки на дату запуска, exact runtime bindings и явно предоставленный dedicated
credential. Не предполагай наличие прежних credits. Не заполняй model/budget
догадками. Ledger reservations не являются hard provider spending cap.

Сохрани identical prompt/source/locks/toolchain/settings для обоих arms,
fresh workspace/cache/session для каждой попытки, независимый grader и все failures.
Unknown cost или неподтверждённый cleanup блокируют следующую reservation.
Не делай retries проваленных модельных попыток, не исключай их из denominator,
не используй prose агента как success. Не запускай `--execute-paid-run` в этом задании.

## Definition of done и отчёт

Задание инженерно завершено, когда все следующие результаты подтверждены:

1. Полная исходная Core matrix PASS и review; merged fix связан с новым MCP inventory.
2. Успешные MCP CI и неизменённая Windows series из 12 наблюдений; новый exact
   main wheel; все исторические failures сохранены.
3. Новая npm four-platform qualification PASS с едиными source/artifact identities.
4. Knowledge admission/publication/readback с фактическим count/index и freshness.
5. Production Codex native sandbox и actual installed runtime readiness PASS
   без model/API; six-task, two-OS и real Docker gates сохранены.
6. Все 24 model assignments остаются NOT_RUN; отдельный будущий model stage
   описан и не запущен. Stable runtime release не опубликован.

Если внешний gate остаётся недоступен, закончи конкретным `BLOCKED` checkpoint:
точный source, run/job/artifact SHA, наблюдавшаяся ошибка, что уже принято,
какое условие разрешит продолжение. Не изображай BLOCKED как DONE и не держи
задачу в бесконечном ожидании. На каждом значимом этапе сохраняй reviewable
commit/PR и краткий checkpoint, чтобы следующая сессия продолжила с него.

Финальный отчёт: изменения и их цель; merged/open PR; фактические checks;
source/runtime/knowledge binding; сохранённые failures; границы выводов;
ближайшее одно действие. Claims о выигрышах качества, скорости или стоимости
DepLoom допустимы только после отдельно разрешённых реальных trials.
