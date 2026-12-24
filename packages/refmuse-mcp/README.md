# `@refmuse/mcp`

Zero-dependency Model Context Protocol (MCP) stdio server for the public [RefMuse](https://refmuse.com/agents) game art, cinema still, PBR material, 60fps animation, and VFX/shader reference library.

## Quick Start (Zero API Key Required)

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

Optional Pro configuration (`$6.90/mo`, see [refmuse.com/pricing](https://refmuse.com/pricing)):

```json
{
  "mcpServers": {
    "refmuse": {
      "command": "npx",
      "args": ["-y", "@refmuse/mcp"],
      "env": {
        "REFMUSE_API_TOKEN": "your-refmuse-token"
      }
    }
  }
}
```

## Tools (5)

| Tool | Purpose |
| --- | --- |
| `refmuse_search` | Search `game_art`, `cinema`, `pbr_material`, `vfx_ref`, `motion_ref`, `prompt`, or `all` with compact low-token output. |
| `refmuse_get_detail` | Inspect metadata, dominant colors, tags, license & usage policy, PBR specs, timelines, and available shader/prompt source. |
| `refmuse_download` | Stream permitted previews, PBR maps, or contact strips directly to `out_dir` with path/symlink/SSRF guards and SHA-256 verification. Never returns Base64. |
| `refmuse_list_verticals` | List supported verticals, catalog stats, and Free vs. Pro limits. |
| `refmuse_health` | Check `https://refmuse.com` public Agent API connectivity, latency, and whether `REFMUSE_API_TOKEN` is configured (never echoes the token). |

## Requirements

- Node.js `>= 18.0.0` (zero third-party runtime dependencies)
- MIT License
