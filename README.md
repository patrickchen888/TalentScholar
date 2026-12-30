# TalentScholar

**面向技术招聘的本地 AI 寻访助手** · [English](README.en.md) · [离线演练](docs/TRIAL.md) · [数据使用](PRIVACY.md) · [安全说明](SECURITY.md) · [参与开发](CONTRIBUTING.md)

TalentScholar helps technical recruiters trace engineering work back to public evidence, review contacts, and manage follow-ups in a local workspace.

例如，想了解某位工程师是否真正做过 KV Cache 优化，可以从一篇论文或一个合并的 PR 出发，查看作者、机构和原始出处，核对实际贡献，再决定是否联系。

> **[Talent Scholar Community License 1.0](LICENSE) · 源码可见**
> 个人可免费独立用于职业寻访并收取佣金，也可按第 3 条免费分享社区源码。**组织安排的试用、团队部署、软件商业化和对外提供服务须事先另获书面授权。** 请在安装前阅读[适用示例与授权方式](COMMERCIAL.md)及许可第 7、8 条的终止和责任说明。

## 可以做什么

- **主会话与搜索员**　给实习生起名、保存带教反馈，再把不同岗位分派到独立会话。
- **技术寻访**　按岗位、自然语言或布尔表达式搜索。结合论文索引、公开网页和 GitHub 资料查看证据。
- **名单与触达**　核对邮箱归属，导入或导出 CSV 和 Excel，起草邀约，查看投递记录与跟进计划。
- **迁移**　导出加密账号存档。只想分享带教内容时，可以单独导出经自己挑选的 JSON。

## 从源码启动

当前版本基于 1.0.0-rc.4 和 Mac Preview 1。建议使用 Python 3.12 或 3.13。首次安装依赖需要联网。在项目根目录执行下面的命令。

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe start.py
```

若安装的是 Python 3.13，将第一行的 `-3.12` 改为 `-3.13`。

### macOS 或 Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python start.py
```

程序在本机浏览器打开 [127.0.0.1:8765](http://127.0.0.1:8765/)。若未自动打开，请查看终端是否显示启动成功。使用期间保留终端，结束工作后用 Ctrl+C 停止服务。无图形界面时可传入 `--no-browser`。请勿将本地端口暴露到公网。

## 先跑一次离线演练

1. 注册一个单独的本地测试账号，设置至少 12 个字符的密码。这个密码用于登录本机工作区和解密存档。
2. 点左下角账号，打开 **通用设置 → 演练模式**。回到主会话，点 **体验离线流程**。
3. 查看虚构论文、来源和名单。用 [示例 CSV](docs/demo-contacts.csv) 测试导入预览。首次演练无需 API Key 或真实邮箱。
4. 演练完成后关闭开关。若此前已授权正式定时任务，切换演练模式不会暂停那些任务。

## 在线使用前

在 **API及密钥** 中配置自己选择的供应商。在线查询可能将提示词、搜索条件和所选材料发送给外部服务并产生费用。请先使用非敏感样本。

在 **插件** 里选择 QQ、网易 163 或 Gmail。授权码路径使用邮箱服务商签发的应用专用密码。Gmail 网页授权需自行配置 Google OAuth 客户端。首次只向自己的地址发测试邮件，检查收件和回复同步。

核对署名、同名作者与邮件地址归属。公开资料和模型推断都可能有误。尊重拒联请求、平台条款及适用的隐私要求，禁止未经授权的批量触达。

## 本地数据与可选组件

源码版使用独立目录，不会主动接管已安装版本的账号。使用 **通用设置 → 导出完整存档** 迁移，在目标端用原邮箱注册并登录后恢复，保留原密码及备份。完整存档可能包含已记住的凭据，切勿公开。

| 系统 | 默认工作目录 | 凭据 |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\TalentScholarSource\TalentScholar` | Windows DPAPI |
| macOS | `~/Library/Application Support/TalentScholarSource/TalentScholar` | 以本地账号密码派生密钥加密 |
| Linux | `~/.local/share/TalentScholarSource/TalentScholar` | 仅会话使用，含凭据的存档请在前两者恢复 |

源码不包含一键安装包、模型权重和账号数据。macOS 原生功能仍需实机验收。文档识别可用 Windows OCR、macOS Vision 或系统 Tesseract。离线语音为可选项，需另备兼容的 whisper.cpp 命令行工具及模型，放入 `voice/`，文件名为 `whisper-cli`（Windows 加 `.exe`）和 `ggml-small.bin`。浏览器听写可能联网。

## 开发和许可

[社区许可全文（中英双语）](LICENSE) · [团队与商业授权](COMMERCIAL.md) · [开发指南](CONTRIBUTING.md) · [第三方声明](THIRD_PARTY.md) · [名称与标识](TRADEMARK.md)

原项目采用自定义源码可见许可，不符合 OSI 的开源定义。第三方组件保留各自许可。
