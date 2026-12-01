# DepLoom checkpoint: Core PR50 и дальнейшая связка MCP → npm

## Статус на 1 декабря 2026 года, 13:40 UTC

Core [PR50](https://github.com/levencode-labs/deploom-core/pull/50) остаётся
открытым. Точный head: `fe659e7b7cd40ff5ae974cf22c1787104cdd11b9`;
main: `1113e47d93e3129ff7cd9018b6be22573775bed2`.
[CI46656103174](https://github.com/levencode-labs/deploom-core/actions/runs/46656103174)
завершился FAILURE: **6 SUCCESS, 3 CANCELLED**. Три macOS arm64 jobs не получили
runner и не исполняли тесты. Это не результат 9/9 PASS и не основание для merge.

| Job | Результат и доказательство |
| --- | --- |
| Ubuntu Python3.12, 142672876295 | SUCCESS; 873 теста, 92 штатных platform skips |
| Ubuntu Python3.13, 142672876270 | SUCCESS; 873 теста, 92 platform skips |
| Ubuntu Python3.14, 142672876618 | SUCCESS; 873 теста, 92 platform skips |
| Linux owned process tree, 142672876351 | SUCCESS; пять native process tests |
| Windows Python3.12, 142672876548 | SUCCESS; 873 теста, 10 platform skips |
| Windows Python3.14, 142672876359 | SUCCESS; 873 теста, 10 platform skips |
| macOS Core process/installed CLI, 142672875882 | CANCELLED; runner не назначен |
| macOS Core process Python3.12, 142672876473 | CANCELLED; runner не назначен |
| macOS Core Python3.14, 142672876637 | CANCELLED; runner не назначен |

В обоих Windows logs все десять новых retention regressions и обе настоящие
native watcher-проверки завершились `ok`. Проверки включают excluded-tree
activity и обнаружение позднего изменения covered source. Linux logs также
подтверждают новый split-notification regression.

## Точная причина macOS cancellation

Все три jobs имели пустое runner_name и одинаковые annotations:

> The job was not acquired by Runner of type hosted even after multiple attempts

Отдельное уведомление GitHub указывает на ограниченную ёмкость macOS arm64
runner pool. Интервал ожидания: 13:25:08–13:40:09 UTC. Лог первого job отсутствует
(`BlobNotFound`), что согласуется с отсутствием исполнения.

Первичные machine-readable sources:

- https://api.github.com/repos/levencode-labs/deploom-core/check-runs/142672875882/annotations
- https://api.github.com/repos/levencode-labs/deploom-core/check-runs/142672876473/annotations
- https://api.github.com/repos/levencode-labs/deploom-core/check-runs/142672876637/annotations
- https://api.github.com/repos/levencode-labs/deploom-core/actions/runs/46656103174/jobs?per_page=100

Annotations прочитаны public GET без credentials. В этом checkpoint нет rerun,
сокращения матрицы, merge, model/API request или утверждения release acceptance.
Следующее решение о восстановлении инфраструктурной проверки принимает владелец
задачи; macOS gates должны быть выполнены с прежними условиями и точным source.

## Что исправляет PR50

После совпавшего полного source manifest и здорового позднего relevant event
разрешена одна дополнительная полная проверка под тем же candidate watcher,
исходными identities и исходным deadline. История событий сохраняется;
финальная relevant suffix, overflow, потеря delivery/thread/identity,
несовпадение manifest или исчерпание бюджета дают отказ. Тип директории,
наблюдённый после события, не используется как разрешение игнорировать его.

Детерминированный split-event regression падает на исходном Core1113 и проходит
с PR50. Local focused verification: 31 PASS, два Windows-only skips на Linux;
public sanitization PASS. Native CI выше расширяет эту проверку; macOS часть
пока не выполнена.

Новый native отказ [46650876381](https://github.com/levencode-labs/deploom-mcp/actions/runs/46650876381)
сохранён как **11 PASS / 1 FAIL**, attempt10. Его RETENTION получил action3 на
`packages/legacy`, после LIVE_CONTINUITY action3 на `packages/app`. ZIP15490290830:
`daa9fd851457768a9119e5f0cec90e239900d9ec41be2b8e32ed7c417c65557e`, 58112 bytes.
Все35 receipt members проверены. Точный writer syscall и event-time identity
не доказаны. Старый run46615397868 и MCP issue53 остаются отдельными незакрытыми
случаями; нельзя заменять их причину выводом из новой серии.

## Готовое задание: repin MCP после допуска Core

Рабочая MCP копия `/workspace/scratch/fedda1c70e8c/work/mcp-fix` основана на
`4c8764783cac45bd0319d6c265ad08cc8b6490ea`. В ней подготовлены три совместимых
изменения: diagnostic wrapper передаёт `event_cursor`, `deadline`,
`retention_facts`; bounded capture сохраняет предыдущие filter observations;
экспорт включает filterIndex. Эти три файла просмотрены read-only. По сообщению
владельца, focused controls15PASS. В этой проверке файлы не изменялись.

После фактического завершения обязательных Core gates и merge:

1. Получить **точный merge SHA Core main**. PR head и будущий merge SHA не
   взаимозаменяемы в manifest. Не использовать guessed SHA.
2. В MCP перевести submodule `upstream/deploom` на этот commit и **сначала
   stage gitlink**: `git add upstream/deploom`. Генератор сверяет HEAD submodule
   именно со staged gitlink и отвергает tracked dirty Core.
3. Выполнить `python scripts/update_release_manifest.py`, затем
   `python scripts/update_release_manifest.py --check`.
4. Проверить `python scripts/check-public-sanitization.py`,
   `python scripts/check_skill.py` и focused compatibility controls:
   `python -m unittest discover -s tests -p test_react_workspace_smoke_diagnostics.py -v`.
   Коммит включает gitlink, regenerated release-manifest и три compatibility
   файла. Версии/Skill hashes не менять без фактического изменения контрактов.
5. Провести обычный полный MCP CI и неизменённую Windows observation series на
   изменённом runtime. Сохранить каждый preassigned attempt и все failures;
   зелёная серия не стирает прежние failed receipts.
6. После принятого MCP merge использовать `installed-candidate-distributions`
   из успешного **main push CI** этого exact MCP SHA. Сохранить run/artifact ID,
   ZIP digest, wheel digest, Core revision/content digest и Skill digest.
   PR artifact или wheel от предыдущего MCP не заменяет эти bytes.

## Готовое задание: новый npm candidate

Обновить реальные pins в `qualification/postmerge-cli/stage.py`:
`MCP_HEAD`, `CORE_HEAD`, `MCP_RUN`, `MCP_ARTIFACT`, `ARCHIVE_SHA`, `WHEEL_SHA`,
`CORE_CONTENT_SHA`; `SKILL_SHA` только если он действительно изменился.
Сохранить независимую installed inventory проверку против wheel, отрицательные
shadow/corruption controls, исторические release gates и прежний lifecycle.

Запустить полную четырёхплатформенную qualification: linux-x64, linux-arm64,
darwin-arm64, win32-x64. Для всех четырёх требуется реальный
old → candidate → rollback и aggregate exact archive/receipt identity.
После этого обновить trial-runtime input manifest на новые проверенные bytes,
materialize/seal и проверить native runner границы. Model acceptance является
отдельным этапом; этот checkpoint не разрешает model requests или release.

## Уже принятый предыдущий candidate сохраняется отдельно

Postmerge npm [46653521444](https://github.com/levencode-labs/deploom-npm/actions/runs/46653521444)
на `44417a522109f299f8f705c31417e6e6300439f3` — полный PASS.
Acceptanceartifact15491948278: 1211 bytes, ZIP SHA
`d87a2d4a01b33109e3b32528bbbc35c108061a37a80a6db8bf6d92a5440213a9`.
Он привязан к прежним MCP50138fc7/Core1113, runtimeReleaseAccepted=false.

Linux-x64 archive `deploom-linux-x64-0.2.32.tgz`: 106365076 bytes, SHA
`cb51b6ca73b80c72bd98a63eb8974f4cef4b311121f232366a9d52aa046c5611`.
Это допустимый вход для materialize/seal ранее принятого candidate, но не
доказательство исправленного Core. Его evidence сохраняется при новом repin.
