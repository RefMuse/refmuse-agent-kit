# RefMuse Agent Kit (`v0.4.0`) — Zero-Auth MCP Server, CLI & `SceneIR -> UE 5.8.4 & OpenUSD / Blender 5.3` Turnkey Level-Art Blueprint Builder

Connect any AI coding or game-development agent (**Cursor**, **Claude Code**, **Windsurf**, **Codex**, **Cline**) directly to **[`https://refmuse.com/mcp`](https://refmuse.com/mcp)** with **zero API key**, **zero sign-up**, and **zero local dependencies**—or use the bundled `@refmuse/mcp` Node stdio server, `refmuse-cli` Python CLI, **`build_sceneir_blueprint` (`16/16` level-art guardrails)**, and open-source `.ai3d` / `.ai2d` / `.aimap` turnkey scene compilers.

- **Zero-Key Streamable HTTP MCP Endpoint**: `https://refmuse.com/mcp`
- **138 Native-2K / 1K 5-Channel Seamless PBR Materials (`.ai2d` + PNG)**: [https://refmuse.com/materials](https://refmuse.com/materials)
- **120 Commercial CC0 3D Game Models (`.ai3d` + Khronos `.glb`)**: [https://refmuse.com/models](https://refmuse.com/models)
- **6 Matched Game-Dev Genre Kits (Materials + CC0 Props + Physical Weather)**: [https://refmuse.com/kits](https://refmuse.com/kits)
- **Format & Engine Parity Benchmarks**: [https://refmuse.com/benchmarks/ai-native-formats-v202701](https://refmuse.com/benchmarks/ai-native-formats-v202701)
- **Open-Source Format Compilers**: [`RefMuse/aimap`](https://github.com/RefMuse/aimap) · [`RefMuse/ai3d`](https://github.com/RefMuse/ai3d) · [`RefMuse/ai2d`](https://github.com/RefMuse/ai2d)

---

## Integration Modes Comparison

| Mode | Auth Needed | Best For | Ready-to-Use Assets & Capabilities |
| --- | --- | --- | --- |
| **Remote Streamable HTTP MCP** (`https://refmuse.com/mcp`) | **None (`0` API key)** | Cursor, Claude Code, Windsurf, Codex instant setup | `search_assets`, `get_genre_game_kit`, `get_asset_with_engine_code` (UE5 / Unity / Godot 4 / Three.js), `verify_format_benchmark` |
| **Local Stdio MCP** (`@refmuse/mcp`, `packages/refmuse-mcp`) | Optional `REFMUSE_API_TOKEN` | Stdio MCP hosts, `SceneIR` authoring & disk-materialized pulls | **11 tools** including **`build_sceneir_blueprint`** (`16/16` guardrails + 34-byte `ENV1` weather), `refmuse_search`, `refmuse_list_models`, `refmuse_download` |
| **Python CLI** (`refmuse-cli`, `packages/refmuse-cli`) | Optional `REFMUSE_API_TOKEN` | Headless CI pipelines, Blender/DCC Python scripts, shell workflows | Zero-dependency Python 3.10+ stdlib CLI including `refmuse build-sceneir-blueprint` |
| **Open `SceneIR` Turnkey Compiler** (`RefMuse/aimap` `v0.2.0-preview.1`) | **Offline (`0` network)** | Compiling declarative `SceneIR` JSON into OpenUSD, UE 5.8.4 & Blender 5.3 | `npx --yes github:RefMuse/aimap pack-scene` & `compile --target usd\|ue58\|usd-blender\|both` |

---

## `SceneIR -> UE 5.8.4 & OpenUSD / Blender 5.3` Turnkey Compiler Workflow (`v0.4.0`)

`v0.4.0` introduces **`build_sceneir_blueprint`** across both `@refmuse/mcp` and `refmuse-cli`, enforcing all **`16/16` physical level-art guardrails** (max 1 primary directional sun `<= 120,000 lx`, `0` shadowless outdoor cheat fill lights, non-metal linear PBR albedo `[0.02, 0.85]`, coupled `ENV1` sky/fog/exposure, metric Z-up finite positive-scale transforms, and `morning|afternoon|rain|dusk` 34-byte `ENV1` blocks):

```sh
# 1. Generate & validate a dynamic 16/16-guardrail SceneIR blueprint (online public-assets or --offline CC0 fixtures)
refmuse build-sceneir-blueprint --genre souls --kit-slug dark-fantasy-stone-cliffs \
  --weather rain --target-engine ue58 --out-dir ./scene_work --filename scene.ir.json --json

# 2. Pack into a genuine AIMAP v0.1/v0.2 binary container (preserves per-asset & summary ACGD licenses)
npx --yes github:RefMuse/aimap#v0.2.0-preview.1 pack-scene ./scene_work/scene.ir.json -o ./scene_work/scene.aimap

# 3a. Zero-Engine OpenUSD Bundle (pure Node.js stdlib — zero UE5, Blender, or pxr install needed!)
npx --yes github:RefMuse/aimap#v0.2.0-preview.1 compile --target usd ./scene_work/scene.aimap \
  --out ./scene_work/out_usd --weather rain

# 3b. Full Turnkey Engine Projects (headless Blender 5.3 Cycles .blend & UE 5.8.4 HWRT Lumen/Nanite/VSM .umap)
npx --yes github:RefMuse/aimap#v0.2.0-preview.1 compile --target usd-blender ./scene_work/scene.aimap --out ./scene_work/out_blender
npx --yes github:RefMuse/aimap#v0.2.0-preview.1 compile --target ue58 ./scene_work/scene.aimap --out ./scene_work/out_ue58
```

---

## 1-Click Zero-Auth MCP Setup (`https://refmuse.com/mcp`)

Pre-built configuration files are included in [`mcp-configs/`](mcp-configs/):

### Cursor (`.cursor/mcp.json` — [`mcp-configs/cursor.json`](mcp-configs/cursor.json))

```json
{
  "mcpServers": {
    "refmuse": {
      "type": "http",
      "url": "https://refmuse.com/mcp"
    }
  }
}
```

### Claude Code ([`mcp-configs/claude_code.json`](mcp-configs/claude_code.json))

```sh
claude mcp add --transport http refmuse https://refmuse.com/mcp
```

### Windsurf (`mcp_config.json` — [`mcp-configs/windsurf.json`](mcp-configs/windsurf.json))

```json
{
  "mcpServers": {
    "refmuse": {
      "serverUrl": "https://refmuse.com/mcp"
    }
  }
}
```

### Codex (`config.toml` — [`mcp-configs/codex.toml`](mcp-configs/codex.toml))

```toml
[mcp_servers.refmuse]
url = "https://refmuse.com/mcp"
```

---

## 中文指南：RefMuse 游戏美术、五通道 2K PBR 材质、CC0 3D 模型与 `SceneIR -> UE 5.8.4 & OpenUSD / Blender 5.3` 一键场景编译套件（`v0.4.0`）

**`RefMuse Agent Kit` (`v0.4.0`)** 让 **Cursor**、**Claude Code**、**Windsurf**、**Codex** 等 AI 智能体 **无需注册、零 API Key** 直连 **`https://refmuse.com/mcp`**，并通过新增的 **`build_sceneir_blueprint`** 工具（同时支持 Node MCP `stdio` 与 Python `refmuse-cli`）直接生成通过 **`16/16` 关卡美术物理护栏校验** 的 `SceneIR` 场景蓝图，配合 [`RefMuse/aimap`](https://github.com/RefMuse/aimap) (`v0.2.0-preview.1`) 一键编译为 **OpenUSD (`#usda 1.0`)**、**Unreal Engine 5.8.4 可重开 `.umap` 关卡** 与 **Blender 5.3 Cycles `.blend` 工程**。

### `SceneIR` 一步建景工作流

1. **生成并校验 `SceneIR` 蓝图（`16/16` 物理护栏）**：
   调用 MCP 工具 `build_sceneir_blueprint` 或命令行 `refmuse build-sceneir-blueprint --weather afternoon,rain,morning,dusk`，自动校验唯一主太阳（`<= 120,000 lx`）、零室外无阴影假补光灯、非金属反照率 `[0.02, 0.85]`、耦合大气雾与曝光以及 34 字节 `ENV1` CRC-32 天气块。
2. **打包单文件兼容 `.aimap`**：
   运行 `npx --yes github:RefMuse/aimap pack-scene ./Courtyard_SceneIR.ir.json -o ./Courtyard_SceneIR.aimap`，产出的外层二进制容器 100% 兼容 `AIMAP v0.1` 读取器。
3. **跨引擎无配方一键编译**：
   - `--target usd`：纯标准库零引擎直出完整米制 Z 向上 OpenUSD 资产包（含五通道 `UsdPreviewSurface` 贴图、`DistantLight`、`Camera` 与 `ENV1` 图层元数据）；
   - `--target usd-blender`：无头启动 Blender 5.3 生成挂载 `IOR 1.33` 雨湿水膜与 `AgX` 的 `.blend` 工程；
   - `--target ue58`：无头启动 UE 5.8 构建开启 `DX12 SM6 + HWRT Lumen + Nanite + VSM + MPC_RefMuseEnv` 的完整工程与 `.umap` 关卡。

---

## Local Verification & Clean-Room Security Audit

```sh
node --test packages/refmuse-mcp/test/*.test.mjs
python -B -m unittest discover -s packages/refmuse-cli/tests
python -B scripts/check_clients.py
python -B scripts/audit_clean_room.py
```

## License

MIT License · Copyright (c) 2026-2027 RefMuse.
