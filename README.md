# RefMuse Agent Kit (`v0.3.0`) — Zero-Auth MCP Server & CLI for AI Game Art Reference, 2K 5-Channel Seamless PBR Materials, CC0 3D Models & UE5 / Blender Scene Assembly

Connect any AI coding or game-development agent (**Cursor**, **Claude Code**, **Windsurf**, **Codex**, **Cline**) directly to **[`https://refmuse.com/mcp`](https://refmuse.com/mcp)** with **zero API key**, **zero sign-up**, and **zero local dependencies**—or use the bundled offline/stdio `@refmuse/mcp` Node server, `refmuse-cli` Python CLI, and open-source `.ai3d` / `.ai2d` / `.aimap` direct writers (`pack`).

- **Zero-Key Streamable HTTP MCP Endpoint**: `https://refmuse.com/mcp`
- **138 Native-2K / 1K 5-Channel Seamless PBR Materials (`.ai2d` + PNG)**: [https://refmuse.com/materials](https://refmuse.com/materials)
- **120 Commercial CC0 3D Game Models (`.ai3d` + Khronos `.glb`)**: [https://refmuse.com/models](https://refmuse.com/models)
- **6 Matched Game-Dev Genre Kits (Materials + CC0 Props + Kelvin/EV100 Lighting)**: [https://refmuse.com/kits](https://refmuse.com/kits)
- **Format & WebGPU Benchmarks (`-51.65%` 3D Size, `<30 ms` BC Upload, `180 B` CAS Lock)**: [https://refmuse.com/benchmarks/ai-native-formats-v202701](https://refmuse.com/benchmarks/ai-native-formats-v202701)
- **Open-Source Format Direct Writers**: [`RefMuse/ai3d`](https://github.com/RefMuse/ai3d) · [`RefMuse/ai2d`](https://github.com/RefMuse/ai2d) · [`RefMuse/aimap`](https://github.com/RefMuse/aimap)

---

## Integration Modes Comparison

| Mode | Auth Needed | Best For | Ready-to-Use Assets & Capabilities |
| --- | --- | --- | --- |
| **Remote Streamable HTTP MCP** (`https://refmuse.com/mcp`) | **None (`0` API key)** | Cursor, Claude Code, Windsurf, Codex instant setup | `search_assets`, `get_genre_game_kit`, `get_asset_with_engine_code` (UE5 / Unity / Godot 4 / Three.js), `verify_format_benchmark` |
| **Local Stdio MCP** (`@refmuse/mcp`, `packages/refmuse-mcp`) | Optional `REFMUSE_API_TOKEN` | Stdio-only MCP clients & disk-materialized asset downloads | 10 tools (`refmuse_search`, `refmuse_list_models`, `refmuse_get_detail`, `refmuse_download` with SSRF/SHA-256 guards, `refmuse_get_ai3d_spec`) |
| **Python CLI** (`refmuse-cli`, `packages/refmuse-cli`) | Optional `REFMUSE_API_TOKEN` | Headless CI pipelines, Blender/DCC Python scripts, shell workflows | Zero-dependency Python 3.10+ stdlib CLI with JSON output & safe file pulls |
| **Open Format Direct Writers** (`ai3d`, `ai2d`, `aimap`) | **Offline (`0` network)** | Packing local `.glb`, `.png`, and scene JSON with `180-byte ED21` CAS locks & Ed25519 `ai_copyright_guard` | `npx --yes github:RefMuse/{ai3d,ai2d,aimap} pack` + Blender 5.x headless IO + `#usda 1.0` OpenUSD export |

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

### Windsurf (`~/.codeium/windsurf/mcp_config.json` — [`mcp-configs/windsurf.json`](mcp-configs/windsurf.json))

```json
{
  "mcpServers": {
    "refmuse": {
      "serverUrl": "https://refmuse.com/mcp"
    }
  }
}
```

### Codex (`~/.codex/config.toml` — [`mcp-configs/codex.toml`](mcp-configs/codex.toml))

```toml
[mcp_servers.refmuse]
url = "https://refmuse.com/mcp"
```

### Public Zero-Auth MCP Tools on `https://refmuse.com/mcp`

1. **`search_assets`**: Search 120 commercial CC0 3D models (`.ai3d` / `.glb`), 138 5-channel seamless PBR materials (`.ai2d` / PNG), and 6 game-dev genre kits by natural-language query, genre, or byte budget.
2. **`get_genre_game_kit`**: Retrieve a cohesive production kit (e.g., `eastern-ancient-architecture`, `dark-fantasy-stone-cliffs`, `traditional-armor-and-brocade`, `period-wooden-furniture-props`, `courtyard-sculptures-and-censers`, `weathered-paving-and-terraces`) with matched 2K PBR surfaces, CC0 3D props, and physical Kelvin / EV100 / exponential height-fog recipes.
3. **`get_asset_with_engine_code`**: Fetch canonical download URLs, polygon/resolution budgets, SPDX license metadata, and copy-paste **Unreal Engine 5**, **Unity 6**, **Godot 4**, and **Three.js WebGPU** loader snippets.
4. **`verify_format_benchmark`**: Run deterministic format benchmark verification (`-51.65%` 3D corpus reduction, `<30 ms` WebGPU BC7/BC5/BC4 upload, and live `180-byte ED21` optimistic CAS conflict & byte-exact undo receipt).

---

## Step-by-Step UE5 / Blender 5.x / Three.js Agent Workflow & Open `pack` CLIs

### Step 1: Discover Matched Assets & Lighting via Zero-Auth MCP or `curl`

```sh
curl -sS https://refmuse.com/kits/eastern-ancient-architecture.md | head -n 40
```

### Step 2: Pack, Edit (`180-byte ED21` CAS Lock) & Verify Open `.ai3d`, `.ai2d`, and `.aimap` Containers

Run straight from GitHub over HTTPS with **zero local install**:

```sh
# Pack a standard glTF 2.0 (.glb) mesh into .ai3d v2.0 with Ed25519-ready ai_copyright_guard
npx --yes github:RefMuse/ai3d pack ./Lantern.glb --license CC0-1.0 --author studio -o ./Lantern.ai3d

# Pack 5-channel PBR PNG textures (Albedo, OpenGL +Y Normal, Roughness, AO, Height) into .ai2d v0.4
npx --yes github:RefMuse/ai2d pack \
  --albedo ./albedo.png --normal ./normal.png --roughness ./roughness.png --ao ./ao.png --height ./height.png \
  --license CC0-1.0 --author studio -o ./StonePaver.ai2d

# Pack a metric 3D scene specification JSON into .aimap v0.1 and export OpenUSD (#usda 1.0) + Khronos GLB
npx --yes github:RefMuse/aimap pack ./scene_spec.json --license CC0-1.0 --author studio -o ./Courtyard.aimap
npx --yes github:RefMuse/aimap export ./Courtyard.aimap -o ./Courtyard.usda
```

### Step 3: Push into Unreal Engine 5, Blender 5.x, or Three.js WebGPU

- **Unreal Engine 5 (Nanite & OpenUSD)**: Import `.glb` models directly with Nanite enabled (flip Green channel on OpenGL `+Y` normal maps for DirectX), or open the generated `#usda 1.0` stage with matched Kelvin & EV100 directional/sky lighting.
- **Blender 4.x / 5.x Headless Bridge**: Use `tools/blender_ai3d_io.py` from [`RefMuse/ai3d`](https://github.com/RefMuse/ai3d) (`blender --background --factory-startup --python tools/blender_ai3d_io.py -- load ./Lantern.ai3d --save-blend ./Lantern.blend`).
- **Three.js / WebGPU**: Load standard `.glb` fallbacks via `GLTFLoader` and 5-channel PNG maps via `TextureLoader` from canonical asset routes.

---

## FAQ

- **Do I need an API key to use `https://refmuse.com/mcp`?**
  No. Public asset discovery, all 120 commercial CC0 3D models, 138 2K/1K PBR material specifications, 6 genre game kits, engine code generators, and format benchmarks work anonymously over Streamable HTTP.
- **Are the 120 3D models safe for commercial game shipping?**
  Yes—every model in `/models` is verified `CC0-1.0` or `Public Domain` (`commercial_safe: true`) with both `.ai3d v2.0` and standard Khronos `.glb` downloads. Always check `LEGAL_NOTICE` on editorial cinema/concept-art study stills (`/search`), which are for visual study only.
- **How do multi-agent workflows avoid overwriting each other's asset edits?**
  Both `@refmuse/ai3d` and `@refmuse/ai2d` enforce optimistic Compare-And-Swap (`--expect-digest <sha256>`) via exact `180-byte ED21` binary edit frames: stale concurrent writes fail deterministically with exit code `2` (`ERR_ED21_CAS_CONFLICT`), and `undo` restores prior bytes 100% identically.

---

## 中文指南：RefMuse 游戏美术、五通道 2K PBR 材质与 CC0 3D 模型零密钥 MCP / CLI 工具包（`v0.3.0`）

**`RefMuse Agent Kit` (`v0.3.0`)** 让 **Cursor**、**Claude Code**、**Windsurf**、**Codex** 等 AI 编程与技术美术智能体 **无需注册、零 API Key** 即可直连 **`https://refmuse.com/mcp`**，一站式检索游戏美术参考、138 套五通道无缝 PBR 材质（`.ai2d` / PNG）、120 款可商用 CC0 3D 游戏模型（`.ai3d` / `.glb`）、六大流派场景营造套件，并配合开源直写器完成 UE5 / Blender / OpenUSD 场景组装。

### 一分钟零密钥接入（Cursor / Claude Code / Windsurf / Codex）

直接复制 [`mcp-configs/cursor.json`](mcp-configs/cursor.json) 到项目的 `.cursor/mcp.json`（或运行 `claude mcp add --transport http refmuse https://refmuse.com/mcp`）：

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

接入后 AI 智能体即可直接调用四大零密钥公开工具：
- `search_assets`：按自然语言、游戏流派或包体预算检索 CC0 3D 模型、2K 五通道无缝 PBR 材质与场景套件；
- `get_genre_game_kit`：获取东方古建、暗黑奇幻岩壁、甲胄织金锦绣、古典木作陈设、庭院石雕青铜礼器、风化铺地石阶等 6 大流派配套材质 + 模型 + 色温（Kelvin）/ 曝光（EV100）/ 高度雾参数；
- `get_asset_with_engine_code`：生成可直接粘贴的 **UE5**、**Unity 6**、**Godot 4** 与 **Three.js WebGPU** 材质与模型加载代码；
- `verify_format_benchmark`：在线复现三维资产库 `-51.65%` 体积缩减、`<30 ms` WebGPU 纹理解压及 `180-byte ED21` 乐观并发锁校验。

### 一键使用开源 `.ai3d` / `.ai2d` / `.aimap` 直写器（`pack`）

无需本地预先安装，直接通过公网 GitHub HTTPS 执行：

```sh
# 1. 将标准 .glb 封装为带明文+JSON Ed25519 版权卫士头的 .ai3d v2.0 容器
npx --yes github:RefMuse/ai3d pack ./Lantern.glb --license CC0-1.0 --author studio -o ./Lantern.ai3d

# 2. 将五通道 PBR PNG 贴图（Albedo / OpenGL +Y Normal / Roughness / AO / Height）封装为单文件 .ai2d v0.4
npx --yes github:RefMuse/ai2d pack --albedo ./albedo.png --normal ./normal.png --roughness ./roughness.png --license CC0-1.0 -o ./Stone.ai2d

# 3. 将三维场景布局 JSON 编译为 .aimap v0.1 并直接导出 OpenUSD (#usda 1.0) 与标准 GLB
npx --yes github:RefMuse/aimap pack ./scene_spec.json --license CC0-1.0 -o ./Courtyard.aimap
npx --yes github:RefMuse/aimap export ./Courtyard.aimap -o ./Courtyard.usda
```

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
