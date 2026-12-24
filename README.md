# RefMuse Agent Kit (`refmuse-mcp` + `refmuse-cli`)

> **Zero-dependency MCP server & Python CLI for AI coding agents and technical artists.**  
> Search **12,360+ curated cinema & game stills**, **371 PBR materials with 3D height displacement previews**, **60fps animation breakdowns**, and **VFX / UE5 Custom HLSL shader references** on [RefMuse](https://refmuse.com/) — with **zero API key required to start** and **zero Base64 context bloat**.

[English](./README.md) | [简体中文](./README.zh-CN.md) | [API Docs (`llms.txt`)](https://refmuse.com/llms.txt) | [OpenAPI Spec](https://refmuse.com/openapi-agent.json) | [Pricing](https://refmuse.com/pricing)

---

## Try It in 3 Seconds (Zero API Key)

### 1. MCP Server (Node.js 18+, zero runtime dependencies)

```bash
npx -y @refmuse/mcp
```

### 2. Direct Public REST API (`curl`)

```bash
curl "https://refmuse.com/api/v1/agent/search?vertical=game_art&limit=1&format=json"
curl "https://refmuse.com/api/v1/agent/search?vertical=pbr_material&limit=1&format=json"
curl "https://refmuse.com/api/v1/agent/search?vertical=vfx_ref&limit=1&format=json"
```

### 3. Python CLI (Python 3.10+, pure stdlib, zero dependencies)

```bash
pip install ./packages/refmuse-cli
refmuse health
refmuse search "rain neon" --vertical vfx_ref --limit 3
refmuse download <asset_id> --out ./.refmuse_refs --variant preview
```

---

## Copy-Paste MCP Configuration

Works out of the box with no API key. Add `REFMUSE_API_TOKEN` later if you upgrade to Pro (`$6.90/mo`).

### Claude Code

```bash
claude mcp add refmuse -- npx -y @refmuse/mcp
```

Or project-level `.mcp.json`:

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

### OpenAI Codex CLI (`config.toml`)

```toml
[mcp_servers.refmuse]
command = "npx"
args = ["-y", "@refmuse/mcp"]
```

### Cursor (`.cursor/mcp.json`)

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

### Windsurf (`mcp_config.json`)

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

### Claude Desktop (`claude_desktop_config.json` via Settings -> Developer -> Edit Config)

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

## What's Inside

| Package | Runtime | Dependencies | Purpose |
| --- | --- | --- | --- |
| [`packages/refmuse-mcp`](./packages/refmuse-mcp) | Node.js `>= 18` (ESM) | **0** | Standard MCP JSON-RPC 2.0 stdio server (NDJSON + `Content-Length` framing) exposing 5 low-token tools. |
| [`packages/refmuse-cli`](./packages/refmuse-cli) | Python `>= 3.10` | **0** (stdlib only) | Stateless `refmuse` CLI with compact text and `--json` output for scripts, terminals, and agents. |

### 5 Core MCP Tools

1. **`refmuse_search`** — Query `game_art`, `cinema`, `pbr_material`, `vfx_ref`, `motion_ref`, `prompt`, or `all` with compact, low-token metadata (`id`, `asset_type`, `tier`, `license_class`, `work_title`, `style`, `spec`, top tags, dominant colors, `LEGAL_NOTICE`).
2. **`refmuse_get_detail`** — Inspect full metadata, dominant color palette, tags, license & `usage_policy`, PBR specs (`OpenGL (+Y)` normal convention, channel list, real-world scale), VFX/motion timelines (`fps`, `frame_count`, `apex_timestamps_ms`, `4x4` contact strip grid), and available UE5 Custom HLSL / Unity ShaderLab / Houdini VEX / prompt source.
3. **`refmuse_download`** — Stream permitted previews, contact strips, or PBR maps directly to a local `out_dir` with strict path-traversal rejection, symlink-escape rejection, origin-locked SSRF protection, byte-size caps, and SHA-256 verification. **Never outputs Base64.** Returns local path, bytes, SHA-256, `content_type`, and `LEGAL_NOTICE`.
4. **`refmuse_list_verticals`** — Returns verified vertical definitions, catalog counts, Free anonymous/account quotas, and Pro `$6.90/mo` boundaries.
5. **`refmuse_health`** — Probes `https://refmuse.com` public health & Agent API endpoints, reporting latency and whether `REFMUSE_API_TOKEN` is configured (never echoes secrets).

---

## Why RefMuse Agent Kit vs. Alternatives

| Dimension | Traditional Stock / Image Sites | Local GPU / Image-Gen Tools | **RefMuse Agent Kit (`refmuse-mcp` / `refmuse-cli`)** |
| --- | --- | --- | --- |
| **Agent Context Cost** | High (raw HTML scraping or Base64 blobs) | High (heavy multimodal payloads) | **Ultra-low token** compact JSON/text; **0 Base64** (files materialize directly to disk) |
| **Game-Dev Metadata** | Generic tags only | None | `OpenGL (+Y)` normal conventions, 4x4 VFX contact-strip apex timestamps, dominant HEX palettes, license flags |
| **Zero-Key Onboarding** | API key + OAuth required | GPU + local weights required | **Instant zero-key trial** (`npx -y @refmuse/mcp` or `curl`) |
| **Supply-Chain & Startup** | Heavy SDKs | Multi-GB dependencies | **0 third-party dependencies** (pure Node ESM + pure Python stdlib), millisecond startup |
| **Security Guarantees** | Varies | Local execution risks | Strict origin SSRF allowlist, `..`/symlink rejection, SHA-256 verification, zero token logging |

---

## Verified Catalog & Transparent Pricing

All figures below align directly with [`https://refmuse.com/llms.txt`](https://refmuse.com/llms.txt) and [`https://refmuse.com/llms-full.txt`](https://refmuse.com/llms-full.txt):

- **12,360+** curated cinema & game stills ([`/search`](https://refmuse.com/search))
- **371** PBR materials with 3D height displacement previews ([`/materials`](https://refmuse.com/materials))
- **60fps** animation & motion breakdowns ([`/animations`](https://refmuse.com/animations))
- **VFX & shader references** ([`/vfx`](https://refmuse.com/vfx)): runnable UE5 Custom HLSL used in recorded renders, plus Unity ShaderLab and Houdini VEX companion source
- **Free browser utilities**: [Seamless Texture Checker](https://refmuse.com/tools/seamless-checker) & [Five-Color Palette Extractor](https://refmuse.com/tools/color-palette)

| Tier | Cost | Daily Limits (Resets 00:00 UTC) | Access |
| --- | --- | --- | --- |
| **Free (Anonymous / Account)** | **$0** | Anonymous is IP-limited; Free account: 300 searches, 20 inspections, 30 image pulls, 10 PBR bundles, 15 motion pulls | Public search, inspect, permitted previews |
| **Pro** | **$6.90/mo** (USD monthly) | 5,000 searches, 5,000 inspections, 500 image pulls, 200 PBR bundles, 60 motion pulls | Higher-res master files, 2K/4K PBR map bundles & extra channels ([`refmuse.com/pricing`](https://refmuse.com/pricing)) |

When an anonymous or Free request touches a Pro-only variant (such as `variant=maps` or `variant=master`), both `refmuse-mcp` and `refmuse-cli` return a structured `pro_required: true` payload pointing cleanly to `https://refmuse.com/pricing` rather than crashing.

---

## Honest Copyright & Usage Policy

Always inspect `license_class`, `usage_policy`, and `LEGAL_NOTICE` returned by every API response:

- **Cinema & Game Stills (`editorial_ref_only`)**: Strictly for visual study, lighting/composition analysis, and VLM inspiration. Keep downloaded previews in `.refmuse_refs/` and **never ship or bundle them into game builds or commercial products**.
- **Exclusive 2K PBR Materials & RefMuse-Owned Assets (`refmuse_owned`, `cc0`)**: Cleared for commercial game production as specified by each asset's `LEGAL_NOTICE` and `usage_policy`.
- **VFX Companion Source**: Per `llms.txt`, UE5 Custom HLSL snippets were used in recorded renders; Unity ShaderLab and Houdini VEX companion sources are provided as companion references and are not verified in their native engines.

---

## Development & Verification

```bash
# Node.js MCP unit tests (zero external deps)
node --test packages/refmuse-mcp/test/mcp.test.mjs

# Python CLI unit tests (pure stdlib)
PYTHONPATH=packages/refmuse-cli/src python3 -m unittest discover -s packages/refmuse-cli/tests -v

# Static clean-room & syntax audit
python3 scripts/audit_clean_room.py
```

## License

[MIT License](./LICENSE) — Copyright (c) 2026 RefMuse.
