# P0 / P1 研读及集成记录

下表的提交号来自本次上传的 GitHub 源码快照。应用保持本地 SQLite 和现有 Windows 安装方式，无需运行其他服务。

| 项目与提交 | 落地方式 |
| --- | --- |
| FreeScout · 30dddf7de90a | 参考 FetchEmails.php 的回信关联、收件箱和冲突交互。独立实现 relay90 联络记录、同人聚合、内部备注、待办版本校验和草稿占用。未打包 PHP 源码或服务。 |
| Dagu · 0ab2c2ccaa39 | 参考 internal/backfill/missed.go 的错过时段处理与日志设计。使用本地 Plans 调度器扩展，默认仅补一次，可跳过，runs90 留存。未嵌入 Go 运行时。 |
| LangGraph · 2d0dc8c66c5b | 复用 libs/checkpoint/langgraph/checkpoint/base/id.py 为本机检查点生成有序标识，公开版改用 uuid6 依赖，不再内嵌该模块。原许可见 LANGGRAPH-LICENSE.md。参考 types.py 的 interrupt 语义，以 SQLite 保存可恢复草稿和修订号。恢复后再次走角色、地址和当前发件账号校验，使用新的一次性审批。未安装完整图执行框架。 |
| Lark CLI · 7f640c3ba298 | 参照 shortcuts/im/im_chat_messages_list.go 和 lark-im 的用户权限、时间窗口和分页契约，移植为现有飞书连接上的原生 HTTP 只读适配器，见 inbound90.mentions、connect7.Feishu 及 LARK-LICENSE.md。无需安装 CLI，不调用 shell，不读取系统 CLI 的其他账号凭据。 |
| Huey · 43a8c3a37aa6 | 通过 requirements.txt 安装 huey 模块和 HUEY-LICENSE.md。SqliteStorage 提供即时与延迟队列，载荷仅为本机任务标识，不反序列化外部数据。只用于读，不重放发送。 |
| mail-parser-reply · fc44bc880932 | 通过 requirements.txt 安装 mailparser_reply 及 MAILREPLY-LICENSE.md，先做 MIME、中文引用和 HTML 处理再提取正文。仅支持受限长度的正文摘录。 |

本次不引入第三批的长期记忆框架、影子评测、白板和跨系统协议。
