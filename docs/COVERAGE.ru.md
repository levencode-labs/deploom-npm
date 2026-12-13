# Карта покрытия знаний DepLoom

Автоматически создано из проверенных входов. [JSON](coverage-map.json).

Подготовленный корпус не подтверждает публикацию или наличие данных в локальном клиенте. Рекомендации остаются ADVISORY_ONLY; проверка проекта получателя обязательна.

| Метрика | Количество |
| --- | ---: |
| Записи | 1776 |
| Различные рекомендации | 1776 |
| Объединённые записи | 0 |
| Пакеты | 700 |
| Точные переходы | 1730 |

## Проекты-получатели: отдельная волна 10 декабря 2026

Сравнение одной редакции до и после добавления десяти проверенных карточек из шести публичных проектов. Историческая выборка 30/30 остаётся отдельной. Сильные доказательства — behavior или typecheck.

| Метрика | До | После | Изменение |
| --- | ---: | ---: | ---: |
| Записи | 1766 | 1776 | +10 |
| Пакеты | 700 | 700 | +0 |
| Точные переходы | 1722 | 1730 | +8 |
| Различные рекомендации | 1766 | 1776 | +10 |
| Пакеты с сильными доказательствами | 124 | 125 | +1 |
| Только метаданные | 469 | 468 | -1 |
| fixture-behavior | 253 | 261 | +8 |
| module-load | 124 | 124 | +0 |
| source-inspection | 70 | 70 | +0 |
| source-pinned-metadata | 1287 | 1287 | +0 |
| typecheck | 32 | 34 | +2 |
| npm | 1711 | 1714 | +3 |
| pnpm | 181 | 186 | +5 |
| yarn | 196 | 198 | +2 |

Пакет `@eslint/js` получил подтверждение поведения. Шесть переходов прошли без исправления миграционного кода, четыре — после явно зафиксированных изменений. Условия для исходного проекта и его тестовой среды входят в карточки.

| Проверка | Система | Менеджер | Результат | Браузеры или граница поддержки |
| --- | --- | --- | --- | --- |
| [T01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792579) | Linux x64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [T02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792491) | Linux x64 | pnpm 10.14.0 | PASS_REPAIRED | node-modules |
| [R01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792588) | Linux x64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [R02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792529) | Linux x64 | npm 11.21.3 | NO_CHANGE | node-modules |
| [V01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792525) | Linux x64 | pnpm 10.12.1 | PASS_REPAIRED | Chromium 139.0.7258.5, Firefox 140.0.2, WebKit 26.0 |
| [V02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792510) | Linux x64 | pnpm 10.14.0 | PASS_REPAIRED | Chromium 139.0.7258.5 |
| [E01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792489) | Linux x64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [E02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792547) | Linux x64 | npm 11.21.3 | NO_CHANGE | node-modules |
| [D01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792846) | Linux x64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [D02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792687) | Linux x64 | npm 11.21.3 | PASS_REPAIRED | node-modules |
| [R01-win32](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792603) | Windows x64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [E01-win32](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792680) | Windows x64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [R01-darwin](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792648) | macOS arm64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [E01-darwin](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792607) | macOS arm64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [npm-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792246) | Linux x64 | npm 11.21.3 | PASS | node-modules; проект: NO_CHANGE |
| [npm-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792315) | Linux x64 | npm 11.21.3 | PASS | node-modules; проект: NO_CHANGE |
| [pnpm-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792239) | Linux x64 | pnpm 10.14.0 | UNSUPPORTED | PACKAGE_MANAGER_PNPM_UNSUPPORTED; проект: PASS_REPAIRED |
| [pnpm-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792330) | Linux x64 | pnpm 9.15.5 | UNSUPPORTED | PACKAGE_MANAGER_PNPM_UNSUPPORTED; проект: NO_CHANGE |
| [yarn-classic-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792288) | Linux x64 | yarn 1.22.22 | PASS | classic-node-modules |
| [yarn-classic-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792355) | Linux x64 | yarn 1.22.22 | PASS | classic-node-modules |
| [yarn-berry-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792328) | Linux x64 | yarn 4.9.2 | PASS | berry-node-modules |
| [yarn-berry-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792201) | Linux x64 | yarn 4.9.2 | PASS | berry-node-modules |
| [yarn-pnp-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792282) | Linux x64 | yarn 4.9.2 | UNSUPPORTED | PACKAGE_MANAGER_YARN_BERRY_UNSUPPORTED |
| [yarn-pnp-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792420) | Linux x64 | yarn 4.9.2 | UNSUPPORTED | PACKAGE_MANAGER_YARN_BERRY_UNSUPPORTED |

Все строки используют Node 24.22.3. Строки менеджеров проверяют выбранные профили отдельно. Внешний проект pnpm выполнен, но Core отклоняет авторитетный Baseline для pnpm и Yarn PnP. Для PnP проверен только отказ до установки. macOS 14 не получила runner; подтверждена macOS 15 ARM64.

## Уровни доказательств

| Уровень / менеджер | Записи | Рекомендации |
| --- | ---: | ---: |
| fixture-behavior | 261 | 261 |
| module-load | 124 | 124 |
| source-inspection | 70 | 70 |
| source-pinned-metadata | 1287 | 1287 |
| typecheck | 34 | 34 |

## Менеджеры пакетов

| Уровень / менеджер | Записи | Рекомендации |
| --- | ---: | ---: |
| npm | 1714 | 1714 |
| pnpm | 186 | 186 |
| yarn | 198 | 198 |

Строки менеджеров и уровней могут пересекаться; их нельзя суммировать.

## Платформы и браузеры

| Подтверждение | Записи | Рекомендации |
| --- | ---: | ---: |
| Linux | 24 | 24 |
| Windows | 7 | 7 |
| macOS | 7 | 7 |
| Chromium | 9 | 9 |
| Firefox | 3 | 3 |
| WebKit | 3 | 3 |

Для 1752 записей в этой карте нет подтверждения платформы; для 1767 нет подтверждения браузера. Это неизвестность, а не несовместимость. Мобильный Chromium означает эмуляцию viewport/touch. В таблице перечислены только привязанные к записям сохранённые прогоны; WebKit не означает native Safari. Физические устройства не проверены. Отдельные итоги менеджеров, платформ и браузеров не подтверждают все их сочетания; точные сочетания указаны в observations.

## Состояния данных

| Состояние | Результат | Редакция |
| --- | --- | --- |
| prepared | VERIFIED_PREPARED_CORPUS | UNKNOWN |
| published | NOT_OBSERVED | UNKNOWN |
| local | NOT_OBSERVED | UNKNOWN |

v2 и v3 представляют один корпус и не складываются. При чтении подписанного экспорта проверяются подписи и все шарды, но доступность сайта в этот момент не проверяется. OSV не входит в карту миграционных знаний; его свежесть проверяется отдельной диагностикой.

## Определения и происхождение

Рекомендации объединяются только при совпадении пакета, вида, точных переходов, множества менеджеров, дословных условий, упорядоченных действий и проверок. Условия сохраняют состав совместной миграции. Заголовок, краткое описание и источник не заменяют эти поля. nodeRef и относительный маршрут остаются разными рекомендациями. Точное совпадение перехода, уровень доказательств и применимость к вашему проекту — отдельные измерения.

- Identity: `recommendation-identity.v1`.
- Trusted ancestor: `3e5a7f8be80900bd918699d4e3770d0b2501485a`.
- Input set SHA-256: `44647e7585b0f0dd50c1c1afbed379aaaca440762d6be339e4e34e1c7e88b266`.
- v2 corpus SHA-256: `5af22e17bd7b78f2c498c9332e5a5e18b8925a6987e17931f73d7294d96e1c4e`.
- v3 corpus SHA-256: `2b66c77e139400b6958265ffe9e4285f745518bfc0d82a2db55b4fa874447b57`.
- Reviewed sources: 117; retained input entries: 1496.

- [Qualification run 46162323251](https://github.com/levencode-labs/deploom-npm/actions/runs/46162323251): 10 verified legs; `13ae70989bccd4db68ed1cad5df18846b903f77e5234c4f1f9ad6c72e4877fa9`.
- [Qualification run 46625713258](https://github.com/levencode-labs/deploom-npm/actions/runs/46625713258): 20 verified legs; `f5b8dd03bcc448fe408d06badb9407974d4de0384806df98d67fba3c11336f9c`.
- [Qualification run 46624388263](https://github.com/levencode-labs/deploom-npm/actions/runs/46624388263): 9 verified legs; `d52d1c771ab24cbd14782ab38a9c0c3544267044fdfc06e51baabfe3db7e6ea9`.
- [Qualification run 48510568621](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621): 24 verified legs; `2dd5ebdb75476f74c727e3f9b97502cd21e2ef1881f8b6bb36827d53f3113639`.

Количество записей, CI-заданий и metadata-проверок не означает процент совместимости проектов. retainedInputSha256 не подтверждает, что клиент имеет исходные файлы, полный манифест или архивы зависимостей.

## Повторная генерация

```sh
python cache/coverage_map.py
python cache/coverage_map.py --check
```

Запустите из корня репозитория с зависимостями и потребителем из `.github/actions/setup-cache-consumer`. Команда не выполняет миграции и не обращается в сеть. CI отклоняет устаревшие JSON/Markdown. Для проверки фактически скачанных опубликованных данных передайте `--published-dir <export>` с каталогами v2/v3; для существующего кэша клиента — `--local-cache <cache-root>`. Сохраняйте такой отдельный отчёт через `--output-dir <directory>`; значения публикации и кэша не выводятся из подготовленного корпуса.
