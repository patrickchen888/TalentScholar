# 参与开发

阅读 [启动说明](README.md) 后，请在独立的虚拟环境中验证。用虚构测试账号，不要从同事日常使用的工作区复制数据。

| 位置 | 职责 |
| --- | --- |
| `start.py`、`talent/server.py` | 本机服务、浏览器入口、请求校验 |
| `talent/accounts.py`、`talent/store.py` | 登录、会话、账号隔离和 SQLite |
| `talent/engine.py`、`talent/search73.py`、`talent/field80.py` | 搜索规划、检索和证据处理 |
| `talent/advisor75.py`、`talent/coach92.py` | 跨会话偏好和带教 |
| `talent/mail.py`、`talent/gmail443.py`、`talent/campaign.py` | 授权、收发和投递记录 |
| `talent/archive*.py`、`talent/lifecycle.py` | 存档、迁移与回退 |
| `web/`、`browser-helper/` | 主界面与可选的浏览器摘录工具 |

## 本地验证

在项目根目录运行。Windows 将下列解释器替换成 `.venv\Scripts\python.exe`。

```sh
.venv/bin/python -B -m unittest discover -s tests -v
```

提交前检查 `git diff --cached --stat` 及实际变更。请保持改动范围清晰，并说明如何复现问题和验证修复。涉及外部服务时使用模拟响应，禁止把真实凭据、联系人或账号存档作为测试夹具。

## 存档兼容

存档内的记录结构与 SQLite 文件分离。新增表、字段或凭据槽时，更新 schema 和读写器，保留旧版读取路径。测试跨版本恢复、错误密码、损坏输入、忙碌工作区、目标端凭据重新加密与失败回退。不要把 ZIP 中的文件路径作为解压目标，也不要执行输入中的 SQL。恢复后核对投递状态，禁止自动补发。

## 贡献许可 · Contribution terms

提交供合入的原创改动前，请阅读 [Talent Scholar Community License 1.0](LICENSE) 第 3 条。除另有书面约定外，这些贡献按同一许可提供。你保留著作权，项目不会因合入而自动获得另行商业授权的权利。私人修改无需提交。

请在提交记录中写明修改者、日期及主要变化。确认有权提交，特别留意雇主及客户权利。引用第三方代码时说明来源、版本、许可与改动，保留必要声明，更新 [THIRD_PARTY.md](THIRD_PARTY.md)。请勿提交真实个人资料或秘密信息。

Read [Section 3](LICENSE) before intentionally submitting original changes for inclusion. Unless agreed otherwise in writing, these contributions are provided under the same license. You retain copyright. Merging does not automatically give the project separate commercial licensing rights. Private changes need not be submitted.

Record authorship, dates and changes. Check your authority, including employer and client rights. Document third-party sources, versions, licenses and adaptations in [THIRD_PARTY.md](THIRD_PARTY.md) and preserve required notices. Exclude personal records and secrets.
