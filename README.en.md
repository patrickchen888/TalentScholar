# TalentScholar

[中文说明](README.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

TalentScholar is a local-first research and outreach workspace for technical recruiters. Follow public papers and code contributions back to their sources, review author identity and contact evidence, and keep separate searches alongside a persistent coaching conversation.

> **[Talent Scholar Community License 1.0](LICENSE) · Source available**
> Individuals may independently recruit for pay and share community source under Section 3 for free. **Organization-directed trials, team deployments, software commercialization and providing access to others require separate prior written permission.** Before installing, read the [examples and permission process](COMMERCIAL.md) and Sections 7–8 on termination and liability.

## Try it with fictional data

Use Python 3.12 or 3.13 in the repository root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python start.py
```

On Windows, create the environment with `py -3.12 -m venv .venv` and use `.venv\Scripts\python.exe` for the last two commands. Open [the local UI](http://127.0.0.1:8765/). Keep the terminal open and press Ctrl+C to stop the service.

The interface is primarily Chinese. Create a local test account with a password of at least 12 characters. Open the account menu in the lower left, choose **通用设置** (General), turn on **演练模式** (Practice), then click **体验离线流程** in the main conversation. This demo needs no API keys or mailbox. Practice mode does not pause previously authorized live jobs.

## Before using real data

Configure your own providers in **API及密钥**. Online features can transmit prompts and selected materials to providers and incur charges. Verify identity and contact attribution before any outreach. Respect platform terms and opt-outs. Test sending only to yourself.

The source edition stores data separately from packaged editions. Keep full account archives private, including any saved credentials. Keep the original login password to restore a backup. The working database is not encrypted as a whole. Linux supports session-only credentials. Native macOS behavior still needs device testing. No OS installers or speech models are included.

## License and policies

[Bilingual license](LICENSE) · [Team and commercial use](COMMERCIAL.md) · [Third-party notices](THIRD_PARTY.md) · [Data handling](PRIVACY.md) · [Names and marks](TRADEMARK.md)

The project uses a custom source-available license outside the OSI Open Source Definition. Third-party components retain their own licenses.
