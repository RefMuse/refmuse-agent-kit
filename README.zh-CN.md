# RefMuse Agent Kit

[完整命令和示例](README.md) · [源码](https://github.com/RefMuse/refmuse-agent-kit) · [AI3D](https://github.com/RefMuse/ai3d)

公开查询无需密钥。六个方向涵盖灵感、3D、材质、特效、玩法和社区生态。Node.js 18+ 提供 MCP 标准输入输出服务，Python 3.10+ 提供命令行客户端。

在仓库根目录运行 `python -m pip install ./packages/refmuse-cli`。MCP 客户端以 `node` 启动 `packages/refmuse-mcp/bin/refmuse-mcp.mjs`。

- 用 `refmuse search stone --vertical all --limit 2 --json` 查找素材，再用 `detail` 核对许可。仅对允许保存的文件使用 `download`。
- 用 `refmuse models --q stone --limit 24 --offset 0` 查询模型。依据返回的 total、has_more 和 next_offset 翻页。pagination 为 local 表示服务器返回完整列表，客户端负责筛选和分页。
- `animations` 提供六种导出链接，`demos` 列出玩法演示，`prompts` 仅显示免费公开元数据，省略正文和锁定内容。
- 用 `refmuse ai3d-spec` 阅读 *.ai3d 规范，追加 `--format schema` 获取 JSON Schema。MCP 对应工具为 `refmuse_get_ai3d_spec`。

客户端采用 MIT 许可。各项素材以自身使用条款为准。

两端使用同一份经过逐项核对的 CC0 模型 ID 清单。现网旧接口返回 790 条，客户端先核对 575 个可用 ID，再筛选和分页。搜索会省略未核验的模型。清单缺失、重复或许可冲突时，旧目录将报错。服务端分页仅在离线环境验证。
