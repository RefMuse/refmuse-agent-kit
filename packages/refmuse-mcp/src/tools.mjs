import { VALID_VERTICALS } from "./client.mjs";
import { redactSecrets } from "./security.mjs";

const catalogs = {
  models: "Search 3D models with license metadata and pagination.",
  animations: "Browse animations and six-engine export links.",
  demos: "Browse playable game demos.",
  prompts: "Free public metadata only. Locked content and prompt text are omitted.",
};

export const TOOL_DEFINITIONS = Object.freeze([
  {
    name: "refmuse_search",
    title: "Search RefMuse Assets",
    description:
      "Search RefMuse public reference library (12,360+ cinema & game stills, 371 PBR materials, 60fps animations, VFX/shader references, and prompts). Returns compact low-token metadata with zero Base64.",
    inputSchema: {
      type: "object",
      properties: {
        q: {
          type: "string",
          description: "Search keywords in English or Chinese (optional when browsing a vertical).",
        },
        vertical: {
          type: "string",
          enum: [...VALID_VERTICALS],
          description: "Asset vertical filter: game_art, cinema, pbr_material, vfx_ref, motion_ref, prompt, or all.",
        },
        limit: {
          type: "integer",
          minimum: 1,
          maximum: 20,
          default: 5,
          description: "Maximum results to return (1-20, default 5 for low token usage).",
        },
        offset: {
          type: "integer",
          minimum: 0,
          maximum: 100000,
          default: 0,
          description: "Pagination offset.",
        },
        style: {
          type: "string",
          description: "Optional style filter (e.g. photoreal_pbr, 2d-concept-art).",
        },
        license_class: {
          type: "string",
          enum: ["editorial_ref_only", "refmuse_owned", "cc0", "ccby"],
          description: "Optional license filter.",
        },
        commercial_only: {
          type: "boolean",
          description: "Set true to return only commercially usable assets (cc0 / refmuse_owned).",
        },
      },
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: true,
    },
  },
  {
    name: "refmuse_get_detail",
    title: "Inspect RefMuse Asset Detail",
    description:
      "Fetch full metadata for a RefMuse asset ID including palette, tags, license & usage_policy, PBR specs, motion/VFX timelines, and runnable HLSL / Unity ShaderLab / Houdini VEX / prompt source when available. Returns structured pro_required guidance on Pro-locked items.",
    inputSchema: {
      type: "object",
      required: ["id"],
      properties: {
        id: {
          type: "string",
          description: "Asset ID returned by refmuse_search (e.g. ast_ga_..., ast_pbr_..., ast_vfx_...).",
        },
      },
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: true,
    },
  },
  {
    name: "refmuse_download",
    title: "Download Permitted RefMuse Asset to Disk",
    description:
      "Safely download permitted RefMuse preview images, PBR texture maps, or contact strips directly to a local directory (out_dir) with path-traversal/symlink/SSRF guards and SHA-256 verification. Never returns Base64; returns only local file paths, sizes, hashes, and usage notices. Gracefully returns pro_required guidance if the requested variant requires Pro.",
    inputSchema: {
      type: "object",
      required: ["id", "out_dir"],
      properties: {
        id: {
          type: "string",
          description: "Asset ID returned by refmuse_search.",
        },
        out_dir: {
          type: "string",
          description: "Local destination directory where downloaded files will be written (no '..' traversal or symlinks).",
        },
        variant: {
          type: "string",
          enum: ["preview", "maps", "master", "contact_strip", "video"],
          default: "preview",
          description: "Asset variant to download (preview is free on public assets; maps/master/video may require Pro).",
        },
        channels: {
          oneOf: [
            { type: "string" },
            { type: "array", items: { type: "string" } },
          ],
          description: "Optional PBR map channels (e.g. 'albedo,normal,roughness,ao,height') when variant is 'maps'.",
        },
        res: {
          type: "string",
          enum: ["1k", "2k", "4k"],
          description: "Optional PBR texture resolution when variant is 'maps'.",
        },
        usage_mode: {
          type: "string",
          enum: ["reference_only", "production_asset"],
          description: "Optional declared usage mode matching the asset's usage_policy.",
        },
      },
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: false,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: true,
    },
  },
  {
    name: "refmuse_list_verticals",
    title: "List RefMuse Verticals & Plan Limits",
    description:
      "Return the supported RefMuse asset verticals, verified catalog counts, Free anonymous/account daily quotas, and $6.90/mo Pro token benefits.",
    inputSchema: {
      type: "object",
      properties: {},
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: "refmuse_health",
    title: "Check RefMuse Public API Health",
    description:
      "Check connectivity, HTTP status, and latency of the public RefMuse Agent API and whether REFMUSE_API_TOKEN is configured (never echoes the token).",
    inputSchema: {
      type: "object",
      properties: {},
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: true,
    },
  },
  ...Object.entries(catalogs).map(([kind, description]) => ({
    name: "refmuse_list_" + kind, description,
    annotations: { readOnlyHint: true },
    inputSchema: { type: "object", additionalProperties: false, properties: {
      q: { type: "string" }, limit: { type: "integer", minimum: 1, maximum: 100, default: 24 },
      offset: { type: "integer", minimum: 0, default: 0 },
    } },
  })),
  {
    name: "refmuse_get_ai3d_spec",
    description: "Read the *.ai3d Markdown specification or JSON Schema. https://github.com/RefMuse/ai3d",
    annotations: { readOnlyHint: true },
    inputSchema: { type: "object", additionalProperties: false, properties: {
      format: { type: "string", enum: ["markdown", "schema"], default: "markdown" },
    } },
  },
]);

export async function callTool(client, name, args = {}) {
  const safeArgs = args && typeof args === "object" ? args : {};
  try {
    let result;
    switch (name) {
      case "refmuse_search":
        result = await client.search(safeArgs);
        break;
      case "refmuse_get_detail":
        result = await client.getDetail(safeArgs.id);
        break;
      case "refmuse_download":
        result = await client.download(safeArgs);
        break;
      case "refmuse_list_verticals":
        result = client.listVerticals();
        break;
      case "refmuse_health":
        result = await client.health();
        break;
      case "refmuse_get_ai3d_spec":
        result = await client.getSpec(safeArgs);
        break;
      case "refmuse_list_models":
      case "refmuse_list_animations":
      case "refmuse_list_demos":
      case "refmuse_list_prompts":
        result = await client.catalog(name.slice("refmuse_list_".length), safeArgs);
        break;
      default:
        return {
          isError: true,
          content: [
            {
              type: "text",
              text: JSON.stringify({ ok: false, error: `Unknown tool: ${name}` }),
            },
          ],
        };
    }

    return {
      isError: false,
      content: [
        {
          type: "text",
          text: JSON.stringify(result, null, 2),
        },
      ],
      structuredContent: result,
    };
  } catch (err) {
    const safeMsg = redactSecrets(err?.message || String(err), client.apiToken);
    const errorPayload = { ok: false, error: safeMsg };
    return {
      isError: true,
      content: [
        {
          type: "text",
          text: JSON.stringify(errorPayload),
        },
      ],
      structuredContent: errorPayload,
    };
  }
}
