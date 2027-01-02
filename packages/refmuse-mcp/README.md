# RefMuse Agent Kit

Explore [RefMuse](https://refmuse.com) from a local MCP client or shell. Both clients use standard libraries and work without an API key for public discovery. [Source](https://github.com/RefMuse/refmuse-agent-kit) · [AI3D](https://github.com/RefMuse/ai3d) · [Agent guide](https://refmuse.com/llms.txt)

| Pillar | Where to start |
| --- | --- |
| Inspiration | Find game art, cinema stills and prompt metadata. |
| 3D | Page through models, inspect licenses and read the editable `*.ai3d` format. |
| Materials | Search `pbr_material` for surface references and permitted maps. |
| VFX | Inspect `vfx_ref` shader references and animation timing. |
| Gameplay | Explore demos and animation exports. |
| Community / ecosystem | Use the public specifications and contribute via the linked repositories. |

## Run locally

From the repository root with Node.js 18+ and Python 3.10+ use the following commands. The server speaks JSON-RPC on stdio and waits for a client.

```sh
node packages/refmuse-mcp/bin/refmuse-mcp.mjs
```

```sh
python -m pip install ./packages/refmuse-cli
refmuse search stone --vertical all --limit 2 --json
refmuse models --q stone --limit 24 --offset 0
refmuse animations
refmuse demos
refmuse prompts --limit 3
refmuse ai3d-spec
refmuse ai3d-spec --format schema
```

For MCP hosts, set command to `node` with the path to the entry point above. For the published npm version use `npx -y @refmuse/mcp`. Check `tools/list` for version availability. Directory listing details for mcpservers.org are in the source repository.

| MCP tool | CLI | Result |
| --- | --- | --- |
| refmuse_search | search [query] | Compact matches. Optional vertical, style, license, commercial filter, limit (1–20) and offset. |
| refmuse_get_detail | detail ID | Metadata, usage policy and available source fields for search IDs. |
| refmuse_download | download ID --out DIR | Permitted files, paths and SHA-256. MCP takes `out_dir`. |
| refmuse_list_verticals | verticals | Search filters and plan information. |
| refmuse_health | health | Connectivity and token configuration status. |
| refmuse_list_models | models | Model pages with license fields. |
| refmuse_list_animations | animations | Export links under `exports` for ue5, unity, godot4, threejs, blender and mcp. |
| refmuse_list_demos | demos | Game descriptions and launch paths. |
| refmuse_list_prompts | prompts | Free public metadata only. Locked content and prompt text are omitted. |
| refmuse_get_ai3d_spec | ai3d-spec | Set `format` to `markdown` (default) or `schema`. CLI emits the document directly. Add `--json` for its envelope and links. |
| build_sceneir_blueprint | build-sceneir-blueprint | Build and validate a 16/16-guardrail SceneIR JSON blueprint with 34-byte ENV1 weather presets ready for `aimap pack-scene` and `aimap compile --target usd\|ue58\|usd-blender`. |

The four catalog commands accept `--q`, `--limit` (1–100, default 24) and `--offset` (default 0). MCP takes the corresponding keys without dashes. While `has_more` is true, use `next_offset` with the same query. Read `total` dynamically. Models forward these parameters to the API. A server page is marked `pagination: server`. For complete unpaged catalogs the clients filter string fields and tags by substring and slice locally (`pagination: local`). This can transfer the full catalog per call. Check each item's license and usage policy before reuse.

### Verified model IDs

Both clients ship the same public ID list, checked on 2026-12-30 against individual CC0 records for 506 Poly Haven and 69 Smithsonian 3D models. The live legacy endpoint returned 790 rows. The clients intersect that full response with the list and require complete, unique coverage before filtering or paging. Unknown IDs never enter the results. Missing IDs or conflicting licenses cause an upstream compatibility error. Search also removes unverified model hits, so a search page can be shorter than requested.

Server pagination was tested with offline fixtures. The clients preserve server totals and offsets and reject a native page containing an unverified model. New model IDs require a reviewed list update. Use the clients for model discovery. Raw HTTP responses do not apply these checks.

## Public GET examples

```sh
curl -fsS 'https://refmuse.com/api/v1/agent/search?vertical=all&q=stone&limit=2&format=json'
curl -fsS 'https://refmuse.com/api/v1/demos'
curl -fsS -H 'Accept: text/markdown' https://refmuse.com/spec/ai3d
curl -fsS https://refmuse.com/spec/ai3d/v1.json
```

Node.js (ES module)

```js
const response = await fetch("https://refmuse.com/api/v1/animations");
if (!response.ok) throw Error(String(response.status));
const { items } = await response.json();
console.log(Object.keys(items[0].exports));
```

Python

```python
import json
from urllib.request import urlopen
with urlopen("https://refmuse.com/api/v1/demos", timeout=20) as response:
    print(json.load(response)["total"])
```

For `*.ai3d` files read the [specification](https://refmuse.com/spec/ai3d) alongside the [Draft 2020-12 JSON Schema](https://refmuse.com/spec/ai3d/v1.json). Fetching these documents does not validate a local asset.

## Access and errors

Keep optional `REFMUSE_API_TOKEN` credentials in the environment. Catalog and spec requests omit credentials. Send tokens only to a trusted `REFMUSE_BASE_URL` (default https://refmuse.com). Use `REFMUSE_MAX_DOWNLOAD_BYTES` for download limits. Honor Retry-After and asset restrictions. Check MCP `isError` and `structuredContent.ok`. CLI exit codes are 0 for success, 1 for request errors and 2 for restricted access or invalid arguments. Use `--help` for download variants and channel options.

MIT covers the client code. Asset terms are separate.

