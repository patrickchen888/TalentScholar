# Third-party notices

Original contributions are separate from third-party work. Upstream components retain their own terms. This source tree excludes packaged Python runtimes, model weights and compiled helper binaries.

| Component | Use | Notice |
| --- | --- | --- |
| Tabulator | Table UI, vendored in web/tabulator.js | [MIT](docs/TABULATOR-LICENSE.md) |
| GEPA | Selection helpers in talent/selection92.py | [MIT](docs/LICENSE-GEPA.md) |
| Reef | Adapted helper in talent/selection92.py | [Apache-2.0](docs/LICENSE-Reef.md) |
| Lark CLI | Client integration reference and adaptation | [MIT](docs/LARK-LICENSE.md) |
| Huey | Python dependency, SQLite queues | [Notice](docs/HUEY-LICENSE.md) |
| mail-parser-reply | Python dependency, reply parsing | [Notice](docs/MAILREPLY-LICENSE.md) |
| pypdf | Python dependency, PDF text | [Notice](docs/pypdf-LICENSE.md) |
| PyCryptodomeX | Python dependency, authenticated archive encryption | [Notice](docs/PYCRYPTODOMEX-LICENSE.md) |
| uuid6 | Python dependency, ordered IDs | [Project](https://pypi.org/project/uuid6/) |
| certifi | Python dependency, certificate bundle | [Project](https://pypi.org/project/certifi/) |
| whisper.cpp / GROBID | Optional external components | [Whisper](docs/VOICE-LICENSE.md) · [GROBID](docs/GROBID-LICENSE.md) |

See [integration history](docs/INTEGRATION-090.md) and [selection helpers](docs/INTEGRATION-092.md). The source edition uses the uuid6 dependency instead of redistributing the historical checkpoint implementation. Dependency versions are recorded in [requirements.txt](requirements.txt).
