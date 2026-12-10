# Typed recipes: source admission / Проверка типизированных рецептов

## EN

Edition 4 carries schema 3 records. It reuses v3's validated evidence scopes and the
existing sharding, lifetime and batch reader. A separate index signing domain and
database protect strict v2/v3 consumers. No new fields are added to those editions.
Seven entries in `knowledge/v4/predicates.json` bind **the complete scoped record**
by SHA-256. If a bound record changes, review the condition and hash together. Never
regenerate approvals automatically. An unbound record receives no new condition.

A direct tsconfig compilerOptions.baseUrl is actionable for the corresponding
TypeScript recipe. The same complete object without that key is a negative match.
Unresolved extends or an unobserved file returns UNKNOWN, as does partial coverage
of the prose even when a specific import matches. No code in a record is executed.

Reproduce on Linux with Node 24.22.3, CPython 3.12.16, a full npm clone tracking
origin/main, the MCP source at b8bf7e869ba8d92939d2c5de352f7ffcfc3c3142 under
build/typed-consumer and 73e4bcc04ec2a2c3aa85008a94b3a6958a03012d under build/legacy:

```sh
python -m venv build/parity
build/parity/bin/python -m pip install --only-binary=:all: --require-hashes -r ci/typed-cache-requirements.txt
PYTHONPATH=build/typed-consumer/src:cache build/parity/bin/python ci/typed_edition_parity.py --legacy-consumer build/legacy
```

This checks every record of each edition, legacy queries, bindings, wrong revision,
cross-domain signatures and expiry. It uses an ephemeral test key and substitutes
the committed package/transition identity set **only** for live registry calls.
Production retains registry, fixture, provenance and signing checks. The source
receipt covers revision 99 and is not a deployed or installed acceptance.

**Disabled until reader release.** Only after a v4-capable production wheel is
published, hash-pinned, allowlisted and installed should a separate reviewed PR
add `ci/typed-reader-release.json` byte-identical to `ci/mcp-release.json`. A CI
artifact or version number does not suffice. A stale approval blocks publication.
The ordinary Pages workflow builds from reviewed data, signs only the approved
index and lifetime, validates every candidate record and requires matching public
index, signatures, lifetime, revision and installed runtime after deployment.
Until then keep serving v2/v3. A compatible client can explicitly opt into v4
on its next refresh via `DEPLOOM_MCP_KNOWLEDGE_V4=1` once available.

## RU

Для редакции v4 используются те же проверенные границы доказательств, что и в v3,
и отдельная подпись индекса. В v2 и v3 поля не добавляются. У семи рецептов
условия привязаны к SHA-256 полной записи с контекстом. Если запись изменилась,
нужно заново проверить соответствие условия и только затем обновить хеш.

Прямой compilerOptions.baseUrl в tsconfig даёт совпадение. В полностью прочитанной
конфигурации без ключа результат отрицательный. При неразрешённом extends или
отсутствующем файле ответ UNKNOWN. Подтверждённый импорт не доказывает остальные
условия рецепта. Код из карточки не запускается.

Команды выше проверяют весь корпус, старый клиент и отказы с разовым тестовым
ключом без обращения в реестр. Это проверка исходников редакции 99. Публичная
v4 отключена до выпуска, проверки и явного закрепления совместимого wheel.
После этого отдельный PR должен зафиксировать точную копию действующего
ci/mcp-release.json в ci/typed-reader-release.json. Публикация сверяет записи
и подписи кандидата с данными, прочитанными установленным клиентом. После выхода
v4 явное обновление можно включить через DEPLOOM_MCP_KNOWLEDGE_V4=1.
