# RefMuse Agent Kit（`refmuse-mcp` + `refmuse-cli`）

> **面向 AI 编程 Agent 与技术美术（TA）的零依赖官方客户端套件。**  
> 无需 API Key 即可秒级检索 [RefMuse](https://refmuse.com/) 公开美术参考库：**12,360+ 精选影视与游戏剧照**、**371 套带 3D 高度置换预览的 PBR 材质**、**60fps 动作拆解参考**以及 **VFX / UE5 Custom HLSL 着色器参考**——全程 **0 Base64 膨胀**，安全落盘。

[English](./README.md) | [简体中文](./README.zh-CN.md) | [接口文档 (`llms.txt`)](https://refmuse.com/llms.txt) | [OpenAPI 规范](https://refmuse.com/openapi-agent.json) | [订阅与价格](https://refmuse.com/pricing)

---

## 3 秒零 Key 立即体验

### 1. MCP Server（Node.js 18+，0 第三方运行时依赖）

```bash
npx -y @refmuse/mcp
```

### 2. 直接调用公开 REST API（`curl`）

```bash
curl "https://refmuse.com/api/v1/agent/search?vertical=game_art&limit=1&format=json"
curl "https://refmuse.com/api/v1/agent/search?vertical=pbr_material&limit=1&format=json"
curl "https://refmuse.com/api/v1/agent/search?vertical=vfx_ref&limit=1&format=json"
```

### 3. Python CLI（Python 3.10+ 纯标准库，0 第三方依赖）

```bash
pip install ./packages/refmuse-cli
refmuse health
refmuse search "雨夜 霓虹" --vertical vfx_ref --limit 3
refmuse download <asset_id> --out ./.refmuse_refs --variant preview
```

---

## 复制即用的 MCP 客户端配置

默认零 Key 即可匿名检索与下载公开预览；如需解锁 Pro 高清贴图与高日配额（`$6.90/mo`），再配置 `REFMUSE_API_TOKEN` 环境变量即可。

### Claude Code

```bash
claude mcp add refmuse -- npx -y @refmuse/mcp
```

或项目根目录 `.mcp.json`：

```json
{
  "mcpServers": {
    "refmuse": {
      "command": "npx",
      "args": ["-y", "@refmuse/mcp"]
    }
  }
}
```

### OpenAI Codex CLI（`config.toml`）

```toml
[mcp_servers.refmuse]
command = "npx"
args = ["-y", "@refmuse/mcp"]
```

### Cursor（`.cursor/mcp.json`）

```json
{
  "mcpServers": {
    "refmuse": {
      "command": "npx",
      "args": ["-y", "@refmuse/mcp"]
    }
  }
}
```

### Windsurf（`mcp_config.json`）

```json
{
  "mcpServers": {
    "refmuse": {
      "command": "npx",
      "args": ["-y", "@refmuse/mcp"]
    }
  }
}
```

### Claude Desktop（设置 -> 开发者 -> 编辑 `claude_desktop_config.json`）

```json
{
  "mcpServers": {
    "refmuse": {
      "command": "npx",
      "args": ["-y", "@refmuse/mcp"],
      "env": {
        "REFMUSE_API_TOKEN": ""
      }
    }
  }
}
```

---

## 套件结构

| 子包 | 运行环境 | 外部依赖 | 核心职责 |
| --- | --- | --- | --- |
| [`packages/refmuse-mcp`](./packages/refmuse-mcp) | Node.js `>= 18`（ESM） | **0** | 标准 MCP JSON-RPC 2.0 stdio 服务（同时兼容 NDJSON 与 `Content-Length` 帧协议），暴露 5 个极简低 Token 工具。 |
| [`packages/refmuse-cli`](./packages/refmuse-cli) | Python `>= 3.10` | **0**（纯标准库） | 无状态 `refmuse` 命令行工具，默认极省 Token 文本输出，支持 `--json` 机器可读输出。 |

### 5 个核心 MCP 工具

1. **`refmuse_search`**：按 `game_art` / `cinema` / `pbr_material` / `vfx_ref` / `motion_ref` / `prompt` / `all` 检索现网公开库，精简字段极省 Token，严禁返回 Base64。
2. **`refmuse_get_detail`**：获取单条资产完整详情、主色调色卡、中英文标签、授权与 `usage_policy`、PBR 规格（`OpenGL (+Y)` 法线约定、通道、真实物理尺寸）、动作/VFX 时间轴（`fps`、帧数、峰值帧时间戳、`4x4` 接触表）以及可用 UE5 Custom HLSL / Unity ShaderLab / Houdini VEX / Prompt 源码。
3. **`refmuse_download`**：将允许访问的预览图、接触表或 PBR 贴图流式安全落盘到指定 `out_dir`。内置路径穿越（`..`）拦截、软链逃逸拦截、同源 SSRF 锁定、体积上限与 SHA-256 校验，**只返回本地路径、字节数、SHA-256、Content-Type 与来源 URL，绝不输出 Base64**。
4. **`refmuse_list_verticals`**：返回现网支持的全部垂类清单、公开库实测规模、免费匿名/账号限额与 `$6.90/mo` Pro 权益边界。
5. **`refmuse_health`**：探活 `https://refmuse.com` 公开健康接口与 Agent API 延迟，仅以布尔值反馈是否已配置 `REFMUSE_API_TOKEN`（绝不打印 Token 明文）。

---

## 客观对比：传统方案 vs. RefMuse Agent Kit

| 维度 | 传统图库 / 网页爬取 | 本地算力 / 生图工具 | **RefMuse Agent Kit（`refmuse-mcp` / `refmuse-cli`）** |
| --- | --- | --- | --- |
| **Agent 上下文消耗** | 高（网页噪声或 Base64 塞爆上下文） | 高（多模态大图往返耗时耗 Token） | **极省 Token**：精简 JSON/文本 + **0 Base64**（媒体直接落盘） |
| **游戏研发结构化数据** | 仅普通图片标签 | 无行业参考元数据 | `OpenGL (+Y)` 法线规范、4x4 VFX 峰值帧时间轴、主色 HEX 色卡、授权标牌 |
| **上手门槛** | 需申请 Key / OAuth | 需 GPU 与本地权重 | **3 秒零 Key 免费试调**（`npx -y @refmuse/mcp` 或 `curl`） |
| **供应链与启动速度** | 重型 SDK 依赖 | 数 GB 依赖包 | **0 外部运行时依赖**（纯 Node ESM + 纯 Python 标准库），毫秒级秒启 |
| **安全边界** | 参差不齐 | 本地执行风险 | 严格源站 SSRF 白名单、`..`/软链逃逸拒绝、SHA-256 校验、Token 脱敏 |

---

## 现网公开数据规模与透明价格

以下数据严格对齐 [`https://refmuse.com/llms.txt`](https://refmuse.com/llms.txt) 与 [`https://refmuse.com/llms-full.txt`](https://refmuse.com/llms-full.txt)：

- **12,360+** 精选影视与游戏剧照（[`/search`](https://refmuse.com/search)）
- **371** 套带 3D 高度置换预览的 PBR 材质（[`/materials`](https://refmuse.com/materials)）
- **60fps** 动作与动态参考拆解（[`/animations`](https://refmuse.com/animations)）
- **VFX 与着色器参考**（[`/vfx`](https://refmuse.com/vfx)）：含录屏实跑验证的 UE5 Custom HLSL，以及 Unity ShaderLab / Houdini VEX 伴随参考源码
- **免费浏览器工具**：[无缝贴图检测器](https://refmuse.com/tools/seamless-checker) 与 [五色色卡提取器](https://refmuse.com/tools/color-palette)

| 方案 | 价格 | 每日配额（UTC 00:00 重置） | 权益边界 |
| --- | --- | --- | --- |
| **Free（匿名 / 免费账号）** | **$0** | 匿名按 IP 限流；免费账号：300 次检索、20 次详情、30 次图片拉取、10 次 PBR 包、15 次动作拉取 | 公开检索、元数据查看、允许访问的预览图下载 |
| **Pro** | **$6.90/mo**（美元月付） | 5,000 次检索、5,000 次详情、500 次图片拉取、200 次 PBR 包、60 次动作拉取 | 更高清原图、2K/4K 多通道 PBR 贴图包与更高 API 配额（详见 [`refmuse.com/pricing`](https://refmuse.com/pricing)） |

当匿名或免费账号请求 Pro 专属变体（如 `variant=maps`、`variant=master` 或 `variant=video`）时，`refmuse-mcp` 与 `refmuse-cli` 均会优雅返回结构化 `pro_required: true` 提示与 `https://refmuse.com/pricing` 链接，绝不粗暴报错。

---

## 诚实版权与合规声明

每次调用均请先检查返回的 `license_class`、`usage_policy` 与 `LEGAL_NOTICE`：

- **影视与游戏剧照参考（`editorial_ref_only`）**：仅限美术学习、构图/布光研究与 VLM 风格分析。请保存于 `.refmuse_refs/` 目录，**严禁打包进游戏构建或商用项目**。
- **独家 2K PBR 材质与 RefMuse 自有资产（`refmuse_owned` / `cc0`）**：按单条资产的 `LEGAL_NOTICE` 与 `usage_policy` 许可，可用于商业游戏生产。
- **VFX 伴随源码说明**：与 `llms.txt` 保持一致，UE5 Custom HLSL 为录屏渲染实跑代码；Unity ShaderLab 与 Houdini VEX 伴随源码为辅助参考，未经对应原生引擎逐一验证。

---

## 本地测试与洁净审计

```bash
# Node.js MCP 单元测试（0 外部依赖）
node --test packages/refmuse-mcp/test/mcp.test.mjs

# Python CLI 单元测试（纯标准库）
PYTHONPATH=packages/refmuse-cli/src python3 -m unittest discover -s packages/refmuse-cli/tests -v

# 确定性静态泄露与语法审计
python3 scripts/audit_clean_room.py
```

## 开源协议

[MIT License](./LICENSE) — Copyright (c) 2026 RefMuse.
