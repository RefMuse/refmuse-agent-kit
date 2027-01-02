import crypto from "node:crypto";
import fs from "node:fs";
import {
  DEFAULT_BASE_URL,
  DEFAULT_MAX_JSON_BYTES,
  DOCS_URL,
  PRICING_URL,
  assertAllowedDownloadUrl,
  isAuthSafeBaseUrl,
  prepareSafeOutDir,
  redactSecrets,
  resolveBaseUrl,
  resolveMaxDownloadBytes,
  resolveSafeTargetFile,
  validateAssetId,
} from "./security.mjs";
import { buildSceneIrBlueprint } from "./sceneir_blueprint.mjs";

export const PACKAGE_VERSION = "0.4.0";

export const VALID_VERTICALS = Object.freeze([
  "game_art",
  "cinema",
  "pbr_material",
  "vfx_ref",
  "motion_ref",
  "prompt",
  "all",
]);

export const VERTICAL_CATALOG = Object.freeze([
  {
    vertical: "game_art",
    label: "Game Art Stills",
    description: "Curated concept art, environment, lighting, and character stills for visual study.",
    typical_license: "editorial_ref_only (study/VLM inspiration only; never bundle into game builds)",
  },
  {
    vertical: "cinema",
    label: "Cinema Stills",
    description: "Curated film frames for composition, color grading, framing, and lighting study.",
    typical_license: "editorial_ref_only (study/VLM inspiration only; never bundle into game builds)",
  },
  {
    vertical: "pbr_material",
    label: "PBR Materials (371+)",
    description: "Seamless PBR materials with 3D height displacement previews, OpenGL (+Y) normals, and multi-channel maps (albedo, normal, roughness, ao, height).",
    typical_license: "refmuse_owned or cc0 (cleared for commercial game production)",
  },
  {
    vertical: "vfx_ref",
    label: "VFX & Shader Reference",
    description: "Physics VFX clips, 4x4 contact strips, apex frame timelines, plus Custom HLSL / Unity ShaderLab / Houdini VEX shader references where available.",
    typical_license: "refmuse_owned (see asset LEGAL_NOTICE and render notes)",
  },
  {
    vertical: "motion_ref",
    label: "60fps / Frame-by-Frame Motion Reference",
    description: "Character movement, turnarounds, hair dynamics, and action timing contact strips with frame timelines.",
    typical_license: "refmuse_owned (see asset LEGAL_NOTICE)",
  },
  {
    vertical: "prompt",
    label: "Structured Prompt References",
    description: "Curated image generation prompt breakdowns with style tags and dominant color palettes.",
    typical_license: "refmuse_owned (see asset LEGAL_NOTICE)",
  },
]);

export const PLAN_LIMITS = Object.freeze({
  catalog_summary: {
    curated_stills: "12,360+",
    pbr_materials: 371,
    animations: "60fps breakdowns & frame timelines",
    vfx_shaders: "Runnable Custom HLSL in recorded renders + Unity ShaderLab & Houdini VEX companion source",
    web_tools: [
      "https://refmuse.com/tools/seamless-checker",
      "https://refmuse.com/tools/color-palette",
    ],
  },
  free_anonymous: {
    auth_required: false,
    access: "IP rate-limited public search, metadata inspection, and permitted preview pulls.",
    daily_account_limits_utc: {
      searches: 300,
      inspections: 20,
      image_pulls: 30,
      pbr_bundles: 10,
      motion_pulls: 15,
      resets_at: "00:00 UTC",
    },
  },
  pro: {
    price_usd_monthly: "$6.90/mo",
    pricing_url: PRICING_URL,
    auth: "Set REFMUSE_API_TOKEN (sent via Authorization: Bearer header).",
    daily_limits_utc: {
      searches: 5000,
      inspections: 5000,
      image_pulls: 500,
      pbr_bundles: 200,
      motion_pulls: 60,
      resets_at: "00:00 UTC",
    },
    unlocks: [
      "Higher resolution master assets and 2K/4K PBR texture map bundles",
      "Additional texture channels and full motion/VFX video downloads",
      "Higher daily Agent API throughput",
    ],
  },
  docs_url: DOCS_URL,
});

const CODE_KEY_RE = /(hlsl|shader|vex|unity|ue5|houdini|code|script|prompt|source)/i;

function isProLockResponse(status, body) {
  if (status === 402) return true;
  if (status === 401 || status === 403) {
    const err = typeof body?.error === "string" ? body.error.toLowerCase() : "";
    if (
      err.includes("plan_restricted") ||
      err.includes("pro") ||
      err.includes("upgrade") ||
      err.includes("tier") ||
      body?.pro_locked === true ||
      Boolean(body?.upgrade_hint)
    ) {
      return true;
    }
    return status === 403;
  }
  return false;
}

function buildProRequiredResult(status, body, context = {}) {
  return {
    ok: false,
    pro_required: true,
    status,
    error: body?.error || "plan_restricted",
    upgrade_hint:
      body?.upgrade_hint ||
      "Pro ($6.90/mo) unlocks higher resolution files, multi-channel PBR maps, and higher daily API limits.",
    pricing_url: PRICING_URL,
    LEGAL_NOTICE: body?.LEGAL_NOTICE || undefined,
    usage_policy: body?.usage_policy || undefined,
    message:
      "This asset variant or resolution requires an authorized token (REFMUSE_API_TOKEN). See https://refmuse.com/pricing.",
    ...context,
  };
}

const modelIds = new Set(JSON.parse(fs.readFileSync(new URL("./models.json", import.meta.url), "utf8")));

function permittedModel(row) {
  const source = row.id.startsWith("si_") ? "Smithsonian 3D" : "Poly Haven";
  return modelIds.has(row.id) && row.license === "CC0-1.0" && row.commercial_safe !== false
    && (row.source === undefined || row.source === source);
}

function visibleSearchItem(row) {
  if (typeof row?.id !== "string") return false;
  const model = [row.vertical, row.asset_type].some(v => /model/i.test(v))
    || /^(ph_|B_|si_|tds_|A[0-9]+$)/i.test(row.id)
    || [row.api_endpoint, row.fetch_url, row.preview_url].some(v => /[/](cc0-)?models[/?]|[/]models$/.test(v));
  return !model || permittedModel(row);
}

function compactSearchItem(item) {
  return {
    id: item.id,
    asset_type: item.asset_type || item.vertical,
    license: item.license,
    tier: item.tier,
    license_class: item.license_class,
    work_title: item.work_title || item.title,
    style: item.style || item.compact_style,
    spec: item.spec,
    tags_en: Array.isArray(item.tags_en) ? item.tags_en.slice(0, 6) : [],
    tags_zh: Array.isArray(item.tags_zh) ? item.tags_zh.slice(0, 4) : [],
    dominant_colors: Array.isArray(item.dominant_colors) ? item.dominant_colors.slice(0, 5) : [],
    LEGAL_NOTICE: item.LEGAL_NOTICE,
  };
}

function extractCodeAndPromptFields(payload) {
  if (!payload || typeof payload !== "object") {
    return undefined;
  }
  const extracted = {};
  for (const [key, value] of Object.entries(payload)) {
    if (!CODE_KEY_RE.test(key)) continue;
    if (typeof value === "string" && value.trim()) {
      // Never pass through accidental data URI Base64 blobs.
      if (/^data:[^;]+;base64,/i.test(value.trim())) continue;
      extracted[key] = value;
    } else if (value && typeof value === "object" && !Array.isArray(value)) {
      const nested = {};
      for (const [nk, nv] of Object.entries(value)) {
        if (typeof nv === "string" && !/^data:[^;]+;base64,/i.test(nv.trim())) {
          nested[nk] = nv;
        }
      }
      if (Object.keys(nested).length > 0) {
        extracted[key] = nested;
      }
    }
  }
  return Object.keys(extracted).length > 0 ? extracted : undefined;
}

function compactTimeline(timeline) {
  if (!timeline || typeof timeline !== "object") {
    return undefined;
  }
  return {
    fps: timeline.fps,
    frame_count: timeline.frame_count,
    duration_ms: timeline.duration_ms,
    grid: timeline.grid,
    apex_hero_timestamp_ms: timeline.apex_hero_timestamp_ms,
    apex_timestamps_ms: timeline.apex_timestamps_ms,
    apex_indices: timeline.apex_indices,
    playback_rates: timeline.playback_rates,
  };
}

export class RefMuseClient {
  constructor({
    baseUrl = process.env.REFMUSE_BASE_URL || DEFAULT_BASE_URL,
    apiToken = process.env.REFMUSE_API_TOKEN || "",
    timeoutMs = 20000,
    maxDownloadBytes = resolveMaxDownloadBytes(process.env.REFMUSE_MAX_DOWNLOAD_BYTES),
    maxJsonBytes = DEFAULT_MAX_JSON_BYTES,
    fetchImpl = globalThis.fetch,
  } = {}) {
    this.baseUrl = resolveBaseUrl(baseUrl);
    this.apiToken = typeof apiToken === "string" ? apiToken.trim() : "";
    this.timeoutMs = timeoutMs;
    this.maxDownloadBytes = maxDownloadBytes;
    this.maxJsonBytes = maxJsonBytes;
    this.fetch = fetchImpl;
    if (typeof this.fetch !== "function") {
      throw new Error("Node.js >= 18 with global fetch is required.");
    }
  }

  get tokenConfigured() {
    return this.apiToken.length > 0;
  }

  async _readBoundedText(response, maxBytes) {
    const clHeader = response.headers.get("content-length");
    if (clHeader) {
      const expected = Number(clHeader);
      if (Number.isFinite(expected) && expected > maxBytes) {
        try {
          await response.body?.cancel?.();
        } catch {
          // Best-effort abort.
        }
        throw new Error(`RefMuse API JSON response size (${expected} bytes) exceeds safety limit (${maxBytes} bytes).`);
      }
    }

    if (!response.body) {
      return "";
    }

    const chunks = [];
    let totalBytes = 0;
    const reader = response.body.getReader();
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const buf = Buffer.isBuffer(value) ? value : Buffer.from(value);
        totalBytes += buf.length;
        if (totalBytes > maxBytes) {
          await reader.cancel().catch(() => {});
          throw new Error(`RefMuse API JSON response exceeded safety limit (${maxBytes} bytes).`);
        }
        chunks.push(buf);
      }
    } finally {
      reader.releaseLock();
    }
    return Buffer.concat(chunks, totalBytes).toString("utf8");
  }

  async requestJson(endpointPath, { query = {}, allowAuth = true, accept = "application/json" } = {}) {
    const url = new URL(endpointPath, this.baseUrl);
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== "") {
        url.searchParams.set(k, String(v));
      }
    }

    const headers = {
      Accept: accept,
      "User-Agent": `refmuse-mcp/${PACKAGE_VERSION}`,
    };
    if (allowAuth && this.apiToken) {
      if (!isAuthSafeBaseUrl(this.baseUrl)) {
        throw new Error(
          "Refusing to send REFMUSE_API_TOKEN over insecure non-loopback http:// URL. Use https:// or a loopback URL (127.0.0.1, localhost, [::1])."
        );
      }
      headers.Authorization = `Bearer ${this.apiToken}`;
    }

    let response;
    try {
      response = await this.fetch(url.toString(), {
        method: "GET",
        headers,
        redirect: "manual",
        signal: AbortSignal.timeout(this.timeoutMs),
      });
    } catch (err) {
      throw new Error(redactSecrets(`Network error calling RefMuse API: ${err.message}`, this.apiToken));
    }

    const contentType = response.headers.get("content-type") || "";
    const text = await this._readBoundedText(response, this.maxJsonBytes);
    let json = null;
    if (contentType.includes("application/json") || text.trim().startsWith("{")) {
      try {
        json = JSON.parse(text);
      } catch {
        json = null;
      }
    }

    return {
      ok: response.ok,
      status: response.status,
      retryAfter: response.headers.get("retry-after") || undefined,
      json,
      media: contentType.split(";")[0].trim().toLowerCase(),
      document: accept === "text/markdown" ? text : undefined,
      text: redactSecrets(text.slice(0, 500), this.apiToken),
    };
  }

  async getSpec({ format = "markdown" } = {}) {
    if (!["markdown", "schema"].includes(format)) throw new Error("Expected markdown or schema.");
    const markdown = format === "markdown";
    const path = markdown ? "/spec/ai3d" : "/spec/ai3d/v1.json";
    const res = await this.requestJson(path, {
      allowAuth: false, accept: markdown ? "text/markdown" : "application/schema+json",
    });
    const valid = markdown
      ? res.media === "text/markdown" && res.document.trimStart().startsWith("# AI3D") && res.document.includes(".ai3d")
      : ["application/schema+json", "application/json"].includes(res.media)
        && res.json?.$id === "https://refmuse.com/spec/ai3d/v1.json"
        && res.json.$schema === "https://json-schema.org/draft/2020-12/schema"
        && Array.isArray(res.json.oneOf) && res.json.oneOf.length > 0;
    if (!res.ok || !valid) throw new Error(`Invalid AI3D ${format} response (HTTP ${res.status}).`);
    return { ok: true, format, url: this.baseUrl + path, repository: "https://github.com/RefMuse/ai3d",
      pattern: "*.ai3d", [format]: markdown ? res.document : res.json };
  }

  async catalog(kind, { q = "", limit = 24, offset = 0 } = {}) {
    if (!["models", "animations", "demos", "prompts"].includes(kind)) throw new Error("Invalid catalog.");
    if (typeof q !== "string" || !Number.isSafeInteger(limit) || limit < 1 || limit > 100 ||
        !Number.isSafeInteger(offset) || offset < 0) throw new Error("Expected q string, limit 1-100 and offset >= 0.");
    const res = await this.requestJson("/api/v1/" + kind, {
      allowAuth: false, query: kind === "models" ? { limit, offset, q } : {},
    });
    const data = res.json;
    if (!res.ok || res.media !== "application/json" || data?.vertical !== kind ||
        !Number.isSafeInteger(data.total) || data.total < 0 || !Array.isArray(data.items) ||
        !data.items.every(row => typeof row?.id === "string")) {
      throw new Error(`Invalid ${kind} response (HTTP ${res.status}).`);
    }
    let { items, total } = data;
    if (kind === "models" && ("has_more" in data || "next_offset" in data)) {
      if (typeof data.has_more !== "boolean" || items.length > limit ||
          (data.has_more && (!Number.isSafeInteger(data.next_offset) || data.next_offset <= offset))) {
        throw new Error("Invalid model pagination.");
      }
      if (!items.every(permittedModel)) throw new Error("Incompatible upstream model page: unverified record.");
      return { ok: true, vertical: kind, items, total, limit, offset, pagination: "server",
        has_more: data.has_more, next_offset: data.next_offset ?? null };
    }
    if (total !== items.length) throw new Error("Incomplete catalog without pagination.");
    if (kind === "models") {
      items = items.filter(permittedModel);
      if (items.length !== modelIds.size || new Set(items.map(row => row.id)).size !== modelIds.size) {
        throw new Error("Incompatible upstream model catalog: verified snapshot is incomplete or duplicated.");
      }
    }
    if (kind === "prompts") {
      const fields = ["id", "title", "category", "model", "access", "visibility"];
      items = items.filter(row => row.access === "free" && row.locked === false && !row.frosted)
        .map(row => Object.fromEntries(fields.filter(k => typeof row[k] === "string").map(k => [k, row[k]])));
    }
    if (q) items = items.filter(row => Object.values(row).flat().some(value =>
      typeof value === "string" && value.toLowerCase().includes(q.toLowerCase())));
    total = items.length;
    const more = offset + limit < total;
    return { ok: true, vertical: kind, total, limit, offset, pagination: "local",
      has_more: more, next_offset: more ? offset + limit : null, items: items.slice(offset, offset + limit),
      notice: kind === "prompts" ? "Free public metadata only. Locked content and prompt text are omitted." : undefined };
  }

  async search({
    q = "",
    vertical,
    limit = 5,
    offset = 0,
    style,
    license_class,
    commercial_only,
  } = {}) {
    if (vertical !== undefined && vertical !== "" && !VALID_VERTICALS.includes(vertical)) {
      throw new Error(
        `Invalid vertical "${vertical}". Supported verticals: ${VALID_VERTICALS.join(", ")}.`
      );
    }
    const safeLimit = Math.max(1, Math.min(20, Number.isFinite(Number(limit)) ? Math.floor(Number(limit)) : 5));
    const safeOffset = Math.max(0, Math.min(100000, Number.isFinite(Number(offset)) ? Math.floor(Number(offset)) : 0));

    const res = await this.requestJson("/api/v1/agent/search", {
      query: {
        q: q || undefined,
        vertical: vertical || "all",
        limit: safeLimit,
        offset: safeOffset > 0 ? safeOffset : undefined,
        style: style || undefined,
        license_class: license_class || undefined,
        commercial_only: commercial_only === true ? "true" : undefined,
        format: "json",
      },
    });

    if (res.status === 429) {
      return {
        ok: false,
        status: 429,
        error: "rate_limited",
        retry_after: res.retryAfter,
        message: "Rate limit exceeded. Honor Retry-After or configure REFMUSE_API_TOKEN for higher daily quotas.",
        pricing_url: PRICING_URL,
      };
    }

    if (isProLockResponse(res.status, res.json)) {
      return buildProRequiredResult(res.status, res.json);
    }

    if (!res.ok || !res.json) {
      throw new Error(`RefMuse search failed (HTTP ${res.status}): ${res.json?.error || res.text}`);
    }

    if (res.media !== "application/json" || !Array.isArray(res.json.results)) throw new Error("Invalid search response.");
    const items = res.json.results.filter(visibleSearchItem).slice(0, safeLimit).map(compactSearchItem);
    return {
      ok: true,
      query: res.json.query ?? q,
      vertical: res.json.vertical ?? (vertical || "all"),
      count: items.length,
      has_more: Boolean(res.json.has_more),
      fallback_or: Boolean(res.json.fallback_or),
      elapsed_ms: res.json.elapsed_ms,
      results: items,
      base64_included: false,
    };
  }

  async getDetail(id) {
    const safeId = validateAssetId(id);
    const res = await this.requestJson(`/api/v1/agent/inspect/${encodeURIComponent(safeId)}`);

    if (res.status === 429) {
      return {
        ok: false,
        status: 429,
        error: "rate_limited",
        retry_after: res.retryAfter,
        pricing_url: PRICING_URL,
      };
    }

    if (isProLockResponse(res.status, res.json)) {
      return buildProRequiredResult(res.status, res.json, { id: safeId });
    }

    if (res.status === 404) {
      return {
        ok: false,
        status: 404,
        id: safeId,
        error: "not_found",
        message: `Asset "${safeId}" was not found.`,
      };
    }

    if (!res.ok || !res.json) {
      throw new Error(`RefMuse inspect failed (HTTP ${res.status}): ${res.json?.error || res.text}`);
    }

    const d = res.json;
    const codeAndPrompts = extractCodeAndPromptFields(d.payload);
    const availableVariants = ["preview"];
    if (d.pbr_spec || d.asset_type === "pbr_material") {
      availableVariants.push("maps");
    }
    if (d.media?.contact_strip) {
      availableVariants.push("contact_strip");
    }
    if (d.asset_type === "vfx_ref" || d.asset_type === "motion_ref") {
      availableVariants.push("video");
    } else {
      availableVariants.push("master");
    }

    const result = {
      ok: true,
      id: d.id,
      asset_type: d.asset_type,
      tier: d.tier,
      license_class: d.license_class,
      work_title: d.work_title,
      ip_source: d.ip_source,
      subject_type: d.subject_type,
      style: d.style || d.compact_style,
      spec: d.spec,
      width: d.width,
      height: d.height,
      aspect_ratio: d.aspect_ratio,
      sha256: d.sha256,
      dominant_colors: Array.isArray(d.dominant_colors) ? d.dominant_colors.slice(0, 8) : [],
      tags_en: Array.isArray(d.tags_en) ? d.tags_en.slice(0, 12) : [],
      tags_zh: Array.isArray(d.tags_zh) ? d.tags_zh.slice(0, 10) : [],
      ai_caption_en: d.ai_caption_en,
      LEGAL_NOTICE: d.LEGAL_NOTICE,
      usage_policy: d.usage_policy,
      normal_convention: d.normal_convention,
      pbr_spec: d.pbr_spec,
      timeline: compactTimeline(d.timeline),
      available_variants: availableVariants,
      upgrade_hint: d.upgrade_hint,
      base64_included: false,
    };

    if (codeAndPrompts) {
      result.source_code_or_prompt = codeAndPrompts;
    }

    return result;
  }

  async _fetchBinaryToDisk(rawUrl, targetPath) {
    let currentUrl = assertAllowedDownloadUrl(rawUrl, this.baseUrl);
    let response;

    // Follow at most 2 redirects, re-checking SSRF allowlist on every hop.
    for (let hop = 0; hop < 3; hop += 1) {
      try {
        response = await this.fetch(currentUrl, {
          method: "GET",
          headers: {
            "User-Agent": `refmuse-mcp/${PACKAGE_VERSION}`,
          },
          redirect: "manual",
          signal: AbortSignal.timeout(this.timeoutMs),
        });
      } catch (err) {
        throw new Error(redactSecrets(`Download network error: ${err.message}`, this.apiToken));
      }

      if (response.status >= 300 && response.status < 400) {
        const location = response.headers.get("location");
        if (!location) {
          throw new Error(`Download failed: redirect HTTP ${response.status} without Location header.`);
        }
        currentUrl = assertAllowedDownloadUrl(location, this.baseUrl);
        continue;
      }
      break;
    }

    if (!response.ok) {
      throw new Error(`Binary download failed (HTTP ${response.status}) for ${currentUrl}`);
    }

    const contentLengthHeader = response.headers.get("content-length");
    if (contentLengthHeader) {
      const expectedBytes = Number(contentLengthHeader);
      if (Number.isFinite(expectedBytes) && expectedBytes > this.maxDownloadBytes) {
        throw new Error(
          `File size (${expectedBytes} bytes) exceeds safety limit (${this.maxDownloadBytes} bytes).`
        );
      }
    }

    const contentType = response.headers.get("content-type") || "application/octet-stream";
    const hash = crypto.createHash("sha256");
    let totalBytes = 0;
    const writer = fs.createWriteStream(targetPath, { flags: "w" });

    try {
      if (!response.body) {
        throw new Error("Download response contained an empty body.");
      }
      for await (const chunk of response.body) {
        const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
        totalBytes += buf.length;
        if (totalBytes > this.maxDownloadBytes) {
          throw new Error(
            `Download aborted: stream exceeded safety limit (${this.maxDownloadBytes} bytes).`
          );
        }
        hash.update(buf);
        if (!writer.write(buf)) {
          await new Promise((resolve, reject) => {
            const onDrain = () => {
              writer.off("error", onError);
              resolve();
            };
            const onError = (err) => {
              writer.off("drain", onDrain);
              reject(err);
            };
            writer.once("drain", onDrain);
            writer.once("error", onError);
          });
        }
      }
      await new Promise((resolve, reject) => {
        writer.end((err) => (err ? reject(err) : resolve()));
      });
    } catch (err) {
      writer.destroy();
      try {
        if (fs.existsSync(targetPath)) {
          fs.unlinkSync(targetPath);
        }
      } catch {
        // Best-effort cleanup of partial download.
      }
      throw err;
    }

    return {
      size_bytes: totalBytes,
      sha256: hash.digest("hex"),
      content_type: contentType,
      source_url: currentUrl,
    };
  }

  async download({
    id,
    out_dir,
    variant = "preview",
    channels,
    res,
    usage_mode,
  } = {}) {
    const safeId = validateAssetId(id);
    const realOutDir = prepareSafeOutDir(out_dir);

    const channelsParam = Array.isArray(channels)
      ? channels.map((c) => String(c).trim()).filter(Boolean).join(",")
      : typeof channels === "string" && channels.trim()
        ? channels.trim()
        : undefined;

    const pullRes = await this.requestJson(`/api/v1/agent/pull/${encodeURIComponent(safeId)}`, {
      query: {
        variant: variant || "preview",
        channels: channelsParam,
        res: res || undefined,
        usage_mode: usage_mode || undefined,
      },
    });

    if (pullRes.status === 429) {
      return {
        ok: false,
        status: 429,
        id: safeId,
        error: "rate_limited",
        retry_after: pullRes.retryAfter,
        pricing_url: PRICING_URL,
      };
    }

    if (isProLockResponse(pullRes.status, pullRes.json)) {
      return buildProRequiredResult(pullRes.status, pullRes.json, {
        id: safeId,
        variant: variant || "preview",
      });
    }

    if (!pullRes.ok || !pullRes.json) {
      throw new Error(`RefMuse pull failed (HTTP ${pullRes.status}): ${pullRes.json?.error || pullRes.text}`);
    }

    const payload = pullRes.json;
    const entries = [];
    if (payload.channels && typeof payload.channels === "object" && Object.keys(payload.channels).length > 0) {
      for (const [channelName, info] of Object.entries(payload.channels)) {
        if (info && typeof info.download_url === "string") {
          entries.push({ channel: channelName, info });
        }
      }
    } else if (typeof payload.download_url === "string") {
      entries.push({
        channel: payload.variant || variant || "preview",
        info: {
          filename: payload.filename || `${safeId}_${variant || "preview"}.bin`,
          download_url: payload.download_url,
          sha256: payload.sha256,
          width: payload.width,
          height: payload.height,
        },
      });
    }

    if (entries.length === 0) {
      throw new Error("RefMuse pull returned no downloadable channels.");
    }

    const savedFiles = [];
    for (const { channel, info } of entries) {
      const fallbackName = `${safeId}_${channel}.bin`;
      const { safeName, targetPath } = resolveSafeTargetFile(
        realOutDir,
        info.filename || fallbackName,
        fallbackName
      );
      const downloaded = await this._fetchBinaryToDisk(info.download_url, targetPath);
      const expectedSha = typeof info.sha256 === "string" ? info.sha256.toLowerCase() : undefined;
      savedFiles.push({
        channel,
        path: targetPath,
        filename: safeName,
        size_bytes: downloaded.size_bytes,
        sha256: downloaded.sha256,
        sha256_verified: expectedSha ? downloaded.sha256 === expectedSha : null,
        content_type: downloaded.content_type,
        source_url: downloaded.source_url,
        width: info.width ?? undefined,
        height: info.height ?? undefined,
      });
    }

    return {
      ok: true,
      id: payload.id || safeId,
      asset_type: payload.asset_type,
      variant: payload.variant || variant || "preview",
      license_class: payload.license_class,
      LEGAL_NOTICE: payload.LEGAL_NOTICE,
      usage_policy: payload.usage_policy,
      normal_convention: payload.normal_convention,
      upgrade_hint: payload.upgrade_hint,
      saved_files: savedFiles,
      base64_included: false,
    };
  }

  listVerticals() {
    return {
      ok: true,
      base_url: this.baseUrl,
      verticals: VERTICAL_CATALOG,
      supported_vertical_params: VALID_VERTICALS,
      plans: PLAN_LIMITS,
    };
  }

  async health() {
    const started = Date.now();
    const [siteHealth, agentSearch] = await Promise.all([
      this.requestJson("/health", { allowAuth: false }),
      this.requestJson("/api/v1/agent/search", {
        query: { limit: 1, format: "json" },
        allowAuth: true,
      }),
    ]);
    const latencyMs = Date.now() - started;
    const healthy = Boolean(siteHealth.ok && agentSearch.ok);

    return {
      ok: healthy,
      base_url: this.baseUrl,
      health_status: siteHealth.status,
      agent_api_status: agentSearch.status,
      latency_ms: latencyMs,
      token_configured: this.tokenConfigured,
      docs_url: DOCS_URL,
      pricing_url: PRICING_URL,
    };
  }

  buildSceneIrBlueprint(options = {}) {
    return buildSceneIrBlueprint(options);
  }
}
