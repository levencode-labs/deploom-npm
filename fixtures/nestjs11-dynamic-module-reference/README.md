# Preserve a shared dynamic module during the NestJS 11 upgrade

The synthetic recipient pairs `@nestjs/common` and `@nestjs/core` at
10.4.20 and 11.0.0. Two features each import a dynamic module for the same
synthetic connection. A single `NestFactory.createApplicationContext`
oracle counts provider constructions, checks identity and both consumers'
responses, and verifies the provider closes exactly once per instance.

| Installed profile | Dynamic module imports | Expected constructions and closures |
| --- | --- | ---: |
| 10.4.20 baseline | Separate factory calls with identical options | 1 |
| 11.0.0 held source | Separate factory calls with identical options | 2 |
| 11.0.0 repaired source | Both features use the same returned object | 1 |
| Both versions | Separate factory calls with different options | 2 |

Use one returned dynamic-module object for the features that intentionally
share a connection. Keep separate objects for configurations meant to
produce distinct resources. This app uses default Nest options and an
in-memory provider.

The Linux and Windows workflow installs the two frozen locks with Node
24.18.0 and npm 11.16.0. The receipt records SHA-256 and SRI for both Nest
packages in each version. It also compares the installed entrypoints and
Core module compiler and container files with their archived bytes.

The version pair is the fixture's selection. The Nx discussion reports
a 10-to-11 upgrade and separate connection instances. The Nest feature
request #14773 concerns ordering asynchronous provider hooks inside a
module and gives no exact dependency transition for that behavior.

- [NestJS 11 module resolution migration](https://docs.nestjs.com/v11/migration-guide#module-resolution-algorithm)
- [Nx connection instance report](https://github.com/nrwl/nx/discussions/35511)
- [Separate lifecycle feature request](https://github.com/nestjs/nest/issues/14773)
- [NestJS v10.4.20](https://github.com/nestjs/nest/releases/tag/v10.4.20)
- [NestJS v11.0.0](https://github.com/nestjs/nest/releases/tag/v11.0.0)
