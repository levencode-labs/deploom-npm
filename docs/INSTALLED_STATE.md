# Inspect the selected installed runtime

Stage C adds:

```sh
deploom diagnose
deploom diagnose --json
deploom diagnose --client codex --json
deploom diagnose --json --package react-dom --from-version 18.2.0 --to-version 18.3.1 --manager npm
```

The command uses the common active runtime when all configured client profiles agree. If active profiles select different versions, choose one with `--client codex`, `--client claude`, or `--client opencode`. With no active profiles it inspects the runtime belonging to the invoking CLI version. The report always shows the invoking CLI version separately from the selected active runtime version, including after rollback.

This is a reading command: it performs no setup, recovery, refresh, package installation, client configuration change, lock acquisition, or network request. Pending activation transactions are reported and left unchanged. The selected Python is run with `-I -B`; inherited evidence-policy flags match the normal launcher. Cache-only mode blocks outbound evidence and refresh while retaining verified local knowledge; an explicitly configured `DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE=1` remains authoritative. The JSON output is suitable for an agent; the default text summarizes runtime identity, independent source readiness and next steps.

When the invoking package contains `runtime-manifest.json` for the selected version, its expected MCP/Core pins are passed to the runtime and compared. A POSIX lock can supply the MCP pin; an unavailable independent Core pin is reported as `NOT_SUPPLIED`, never as a match. If a packaged expected wheel digest and a valid installer-observed archive digest are both available, their mismatch is incompatible; missing installer metadata stays `NOT_OBSERVED`. The runtime reports `LOCAL_WHEEL` for a locally built wheel or a narrowly allowlisted official asset URL from installer metadata, always with remote publication `NOT_CHECKED`. Arbitrary credential URLs and local wheel paths are omitted. A different active profile is not compared against the current CLI package's unrelated release manifest.

The runtime report distinguishes the imported MCP version, headless Core package version, exact Core pin and distributed Skill identity. It rechecks OSV and each supported signed knowledge edition separately. A failed last refresh does not override a still-valid signed local snapshot. Prepared data, live publisher state and installed local caches remain distinct; an offline diagnostic cannot claim the publisher's current edition. Current signed knowledge editions have an independently signed publication window; historical timeless editions are explicitly labelled. Valid cached data can still be disabled by host policy.

In reports with `diagnosticVersion: 1`, each source includes `dimensions` for signature, freshness, completeness and scope, and `diagnosis` with a reason and a concrete next action. These axes are independent: expired but complete signed bytes remain expired; a retained publication proof does not repair a corrupt or missing index. Coverage counts never infer platform or browser acceptance. A configured private source is inspected under its existing trust policy; arbitrary private URLs and corpus content are not included.

The optional package/from/to query uses the ordinary local batch reader. It distinguishes `VERIFIED_NO_MATCH` from missing data, expiry and unsupported scope without executing the receiving project. Supply all three exact query fields together; manager is `npm`, `pnpm` or `yarn`. This extension requires a runtime that supports the new diagnostic query. The query summary excludes package names and private record bodies.

Explicit refresh records bounded operational observations with opaque resource fingerprints and the actual HTTP status. An observed 200 stays 200. Mechanisms are classified from concrete exception types, and unknown causes remain `UNCLASSIFIED`. Diagnostics do not replay requests. The Playground diagnostics page can open this JSON locally and display the same recorded conclusions without uploading it or re-attesting the installation.

An older installed runtime reports `RUNTIME_DIAGNOSTIC_UNSUPPORTED` and a concrete next action instead of triggering an upgrade. The package/Core pins and installed-wheel release gate remain authoritative for release acceptance. A source checkout does not count as installed-wheel acceptance. A verified distributed Skill does not prove that the selected client loaded it into context; this remains `NOT_OBSERVED`.

Exit status is `0` for a ready selected runtime plus required local sources, `1` for partial/unavailable/unsupported state, and `2` for a runtime compatibility error reported by the installed diagnostic. Project verification remains required after any advisory recommendation.

## По-русски

`deploom diagnose` читает реально выбранный runtime и локальные источники. Если
профили клиентов используют разные версии, укажите `--client codex`, `claude`
или `opencode`. Команда не обновляет данные и не меняет конфигурацию.

Подпись, срок действия, полнота и область доказательств показаны отдельно.
Правильная подпись не отменяет истечение срока; сохранённое доказательство срока
не восстанавливает повреждённый индекс. OSV, редакции публичных знаний и
настроенный частный источник имеют собственные причины и следующие действия.
Для обновления отдельно выполните `deploom cache refresh`.

Необязательный запрос точного перехода из примера выше отличает проверенное
отсутствие карточек от отсутствия данных. Сводка не содержит названий частных
пакетов и тела карточек. Сетевой сбой последней попытки не подменяет локальную
верификацию; неизвестный механизм остаётся `UNCLASSIFIED`, HTTP-код сохраняется.
JSON можно локально открыть в разделе диагностики Playground. Проверка файлов
Skill не означает, что клиент загрузил его в контекст.

See the MCP [installed-state contract](https://github.com/levencode-labs/deploom-mcp/blob/main/docs/STAGE_C_INSTALLED_STATE.md) for JSON fields, integrity/freshness limits and the safe refresh-history contract.
