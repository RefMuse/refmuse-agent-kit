import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { PassThrough } from "node:stream";
import { describe, it, before, after } from "node:test";
import { fileURLToPath } from "node:url";

import { RefMuseClient } from "../src/client.mjs";
import { RefMuseMcpServer } from "../src/server.mjs";
import {
  DEFAULT_MAX_JSON_BYTES,
  assertAllowedDownloadUrl,
  isAuthSafeBaseUrl,
  prepareSafeOutDir,
  redactSecrets,
  resolveSafeTargetFile,
  sanitizeFilename,
} from "../src/security.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PKG_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(PKG_ROOT, "..", "..");

const SAMPLE_BYTES = Buffer.from("RefMuse synthetic preview payload for unit testing");
const SAMPLE_SHA256 = crypto.createHash("sha256").update(SAMPLE_BYTES).digest("hex");
const TEST_TOKEN = crypto.randomUUID();

function createMockApiServer() {
  let lastAuthHeader = null;
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    lastAuthHeader = req.headers.authorization || null;

    if (url.pathname === "/health") {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: true, categories: ["test"] }));
      return;
    }

    if (url.pathname === "/api/v1/agent/search") {
      const vertical = url.searchParams.get("vertical") || "all";
      const limit = Number(url.searchParams.get("limit") || 5);
      const q = url.searchParams.get("q") || "";

      if (q === "__slow__") {
        setTimeout(() => {
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(
            JSON.stringify({
              query: q,
              vertical,
              count: 1,
              has_more: false,
              fallback_or: false,
              elapsed_ms: 120,
              results: [
                {
                  id: "ast_ga_slow001",
                  asset_type: "game_art",
                  tier: "free",
                  license_class: "editorial_ref_only",
                  work_title: "Delayed Result",
                  style: "2d-concept-art",
                  spec: "1920x1080",
                  tags_en: ["slow"],
                  tags_zh: [],
                  dominant_colors: ["#000000"],
                  LEGAL_NOTICE: "REFERENCE ONLY.",
                },
              ],
            })
          );
        }, 120);
        return;
      }

      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          query: q,
          vertical,
          count: 1,
          has_more: false,
          fallback_or: false,
          elapsed_ms: 4,
          results: [
            {
              id: "ast_ga_test0001",
              asset_type: vertical === "all" ? "game_art" : vertical,
              tier: "free",
              license_class: "editorial_ref_only",
              work_title: "Cyber Rain Alley",
              style: "2d-concept-art",
              spec: "1920x1080",
              tags_en: ["cyberpunk", "rain", "neon"],
              tags_zh: ["赛博朋克", "雨夜"],
              dominant_colors: ["#112233", "#ff3366"],
              LEGAL_NOTICE: "REFERENCE ONLY.",
            },
          ].slice(0, limit),
        })
      );
      return;
    }

    if (url.pathname === "/api/v1/agent/inspect/ast_oversized_chunked") {
      // Chunked transfer with NO Content-Length header exceeding DEFAULT_MAX_JSON_BYTES (4 MiB).
      res.writeHead(200, {
        "Content-Type": "application/json",
        "Transfer-Encoding": "chunked",
      });
      res.write('{"id":"ast_oversized_chunked","blob":"');
      const chunk = "A".repeat(256 * 1024); // 256 KiB
      const count = Math.ceil((DEFAULT_MAX_JSON_BYTES + 512 * 1024) / chunk.length);
      let i = 0;
      const pushNext = () => {
        if (res.destroyed || res.writableEnded) return;
        if (i < count) {
          i += 1;
          res.write(chunk, () => setImmediate(pushNext));
        } else {
          res.end('"}');
        }
      };
      pushNext();
      return;
    }

    if (url.pathname === "/api/v1/agent/inspect/ast_vfx_shader01") {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          id: "ast_vfx_shader01",
          asset_type: "vfx_ref",
          tier: "free",
          license_class: "refmuse_owned",
          work_title: "Dissolve Ring Shader",
          style: "vfx_shader",
          spec: "1920x1080",
          dominant_colors: ["#ff6600"],
          tags_en: ["hlsl", "ue5", "dissolve"],
          tags_zh: ["溶解"],
          LEGAL_NOTICE: "RefMuse owned. Cleared for game production.",
          usage_policy: { mode: "production_asset", allow_commercial_bundle: true },
          payload: {
            ue5_hlsl: "return saturate(Noise - Threshold);",
            unity_shaderlab: 'Shader "RefMuse/Dissolve" {}',
            houdini_vex: "f@alpha = fit01(@Cd.r, 0, 1);",
          },
        })
      );
      return;
    }

    if (url.pathname === "/api/v1/agent/inspect/ast_pro_locked01") {
      res.writeHead(403, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          error: "plan_restricted",
          upgrade_hint: "Pro includes higher resolution files and additional channels.",
        })
      );
      return;
    }

    if (url.pathname === "/api/v1/agent/pull/ast_ga_test0001") {
      const variant = url.searchParams.get("variant") || "preview";
      if (variant === "master") {
        res.writeHead(403, { "Content-Type": "application/json" });
        res.end(
          JSON.stringify({
            error: "plan_restricted",
            LEGAL_NOTICE: "REFERENCE ONLY.",
            usage_policy: { mode: "reference_only", allow_commercial_bundle: false },
            upgrade_hint: "Pro includes higher resolution files and additional channels.",
          })
        );
        return;
      }
      const origin = `http://127.0.0.1:${server.address().port}`;
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          id: "ast_ga_test0001",
          asset_type: "game_art",
          variant: "preview",
          license_class: "editorial_ref_only",
          LEGAL_NOTICE: "REFERENCE ONLY.",
          usage_policy: { mode: "reference_only", allow_commercial_bundle: false },
          base64_included: false,
          channels: {
            preview: {
              filename: "ast_ga_test0001_preview.jpg",
              download_url: `${origin}/api/v1/agent/files/tok_ok`,
              sha256: SAMPLE_SHA256,
              size_bytes: SAMPLE_BYTES.length,
              width: 1920,
              height: 1080,
            },
          },
        })
      );
      return;
    }

    if (url.pathname === "/api/v1/agent/pull/ast_ssrf_evil") {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          id: "ast_ssrf_evil",
          asset_type: "game_art",
          variant: "preview",
          channels: {
            preview: {
              filename: "evil.jpg",
              download_url: "https://evil.example.invalid/steal.jpg",
              sha256: SAMPLE_SHA256,
              size_bytes: SAMPLE_BYTES.length,
            },
          },
        })
      );
      return;
    }

    if (url.pathname === "/api/v1/agent/pull/ast_redirect_evil") {
      const origin = `http://127.0.0.1:${server.address().port}`;
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          id: "ast_redirect_evil",
          asset_type: "game_art",
          variant: "preview",
          channels: {
            preview: {
              filename: "redir.jpg",
              download_url: `${origin}/api/v1/agent/files/tok_redir_evil`,
              sha256: SAMPLE_SHA256,
              size_bytes: SAMPLE_BYTES.length,
            },
          },
        })
      );
      return;
    }

    if (url.pathname === "/api/v1/agent/files/tok_ok") {
      res.writeHead(200, {
        "Content-Type": "image/jpeg",
        "Content-Length": String(SAMPLE_BYTES.length),
      });
      res.end(SAMPLE_BYTES);
      return;
    }

    if (url.pathname === "/api/v1/agent/files/tok_redir_evil") {
      res.writeHead(302, { Location: "https://evil.example.invalid/redirected.jpg" });
      res.end();
      return;
    }

    res.writeHead(404, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ error: "not_found" }));
  });

  return {
    server,
    getLastAuthHeader: () => lastAuthHeader,
  };
}

describe("refmuse-mcp security guards", () => {
  it("blocks path traversal, drive-relative paths, and Windows reserved device names", () => {
    assert.throws(() => prepareSafeOutDir("../escape"), /traversal/i);
    assert.throws(() => prepareSafeOutDir("a/../../escape"), /traversal/i);
    assert.throws(() => prepareSafeOutDir("C:foo"), /drive-relative/i);
    assert.throws(() => prepareSafeOutDir("D:nested/bar"), /drive-relative/i);
    assert.throws(() => prepareSafeOutDir("out/NUL"), /reserved/i);
    assert.throws(() => prepareSafeOutDir("out/CON.txt"), /reserved/i);
    assert.throws(() => prepareSafeOutDir("out/COM1/sub"), /reserved/i);

    assert.throws(() => sanitizeFilename("../evil.png"), /traversal/i);
    assert.throws(() => sanitizeFilename("sub/dir/file.png"), /separators/i);
    assert.throws(() => sanitizeFilename("C:evil.png"), /drive-relative/i);
    assert.throws(() => sanitizeFilename("CON"), /reserved/i);
    assert.throws(() => sanitizeFilename("PRN"), /reserved/i);
    assert.throws(() => sanitizeFilename("AUX"), /reserved/i);
    assert.throws(() => sanitizeFilename("NUL.txt"), /reserved/i);
    assert.throws(() => sanitizeFilename("LPT9.jpg"), /reserved/i);
    assert.equal(sanitizeFilename("valid_map-01.png"), "valid_map-01.png");
  });

  it("blocks absolute out_dir ancestor-chain symlink/junction and dangling target symlinks", () => {
    const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "refmuse-mcp-sec-"));
    try {
      const outsideDir = path.join(tmpRoot, "outside_dir");
      const outsideExistingSub = path.join(outsideDir, "existing_sub");
      const controlledDir = path.join(tmpRoot, "controlled_out");
      fs.mkdirSync(outsideExistingSub, { recursive: true });
      fs.mkdirSync(controlledDir, { recursive: true });

      const juncPath = path.join(controlledDir, "junc");
      fs.symlinkSync(outsideDir, juncPath, "junction");

      // Direct symlink/junction leaf
      assert.throws(() => prepareSafeOutDir(juncPath), /symlink|junction/i);
      // Ancestor-chain junction with an existing real subdirectory inside outside target
      assert.throws(
        () => prepareSafeOutDir(path.join(juncPath, "existing_sub")),
        /symlink|junction/i
      );
      // Ancestor-chain junction with a non-existent subdirectory leaf
      assert.throws(
        () => prepareSafeOutDir(path.join(juncPath, "new_sub")),
        /symlink|junction/i
      );

      // Dangling symlink/junction at target filename path (existsSync === false, lstatSync catches it!)
      const vanishedTarget = path.join(tmpRoot, "vanished_target");
      fs.mkdirSync(vanishedTarget);
      const danglingEntry = path.join(controlledDir, "dangling_preview.jpg");
      fs.symlinkSync(vanishedTarget, danglingEntry, "junction");
      fs.rmSync(vanishedTarget, { recursive: true, force: true });
      assert.equal(fs.existsSync(danglingEntry), false, "Dangling link must report existsSync=false");
      assert.throws(
        () => resolveSafeTargetFile(controlledDir, "dangling_preview.jpg"),
        /symlink/i
      );

      // If OS permits unprivileged file symlinks, verify dangling file symlink as well
      const danglingFile = path.join(controlledDir, "dangling_file.jpg");
      try {
        fs.symlinkSync(path.join(tmpRoot, "does_not_exist.jpg"), danglingFile, "file");
        assert.equal(fs.existsSync(danglingFile), false);
        assert.throws(
          () => resolveSafeTargetFile(controlledDir, "dangling_file.jpg"),
          /symlink/i
        );
      } catch (err) {
        if (err?.code !== "EPERM") {
          throw err;
        }
      }
    } finally {
      fs.rmSync(tmpRoot, { recursive: true, force: true });
    }
  });

  it("enforces strict SSRF allowlist and blocks cleartext HTTP token transmission", async () => {
    assert.equal(
      assertAllowedDownloadUrl("https://refmuse.com/api/v1/agent/files/abc"),
      "https://refmuse.com/api/v1/agent/files/abc"
    );
    assert.throws(
      () => assertAllowedDownloadUrl("http://refmuse.com/api/v1/agent/files/abc"),
      /SSRF/i
    );
    assert.throws(
      () => assertAllowedDownloadUrl("https://169.254.169.254/latest/meta-data"),
      /SSRF/i
    );
    assert.throws(
      () => assertAllowedDownloadUrl("https://user:pass" + "@refmuse.com/file"),
      /credentials/i
    );

    assert.equal(isAuthSafeBaseUrl("https://refmuse.com"), true);
    assert.equal(isAuthSafeBaseUrl("http://127.0.0.1:8080"), true);
    assert.equal(isAuthSafeBaseUrl("http://localhost:8080"), true);
    assert.equal(isAuthSafeBaseUrl("http://[::1]:8080"), true);
    assert.equal(isAuthSafeBaseUrl("http://refmuse.com"), false);
    assert.equal(isAuthSafeBaseUrl("http://198.51.100.10:8080"), false);

    let fetchCalled = false;
    const insecureClient = new RefMuseClient({
      baseUrl: "http://example.com",
      apiToken: TEST_TOKEN,
      fetchImpl: async () => {
        fetchCalled = true;
        throw new Error("Should never be called");
      },
    });
    await assert.rejects(() => insecureClient.search({ q: "test" }), /insecure non-loopback http/i);
    assert.equal(fetchCalled, false, "Token must never be sent over non-loopback http://");
  });

  it("redacts API tokens and Bearer strings", () => {
    const raw = `Error with Authorization: Bearer ${TEST_TOKEN} and raw ${TEST_TOKEN}`;
    const cleaned = redactSecrets(raw, TEST_TOKEN);
    assert.ok(!cleaned.includes(TEST_TOKEN));
    assert.ok(cleaned.includes("[REDACTED]"));
  });

  it("validates server.json schema compliance (2025-12-11, description <= 100) and package LICENSE files", () => {
    const rootServerJson = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "server.json"), "utf8"));
    const pkgServerJson = JSON.parse(fs.readFileSync(path.join(PKG_ROOT, "server.json"), "utf8"));
    assert.deepEqual(rootServerJson, pkgServerJson);

    for (const doc of [rootServerJson, pkgServerJson]) {
      assert.equal(
        doc.$schema,
        "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json"
      );
      assert.match(doc.name, /^[a-zA-Z0-9.-]+\/[a-zA-Z0-9._-]+$/);
      assert.ok(
        typeof doc.description === "string" && doc.description.length > 0 && doc.description.length <= 100,
        `server.json description must be <= 100 chars, got ${doc.description?.length}`
      );
      assert.equal(doc.packages[0].registryType, "npm");
      assert.equal(doc.packages[0].identifier, "@refmuse/mcp");
      assert.equal(doc.packages[0].transport.type, "stdio");
      assert.equal(doc.packages[0].environmentVariables[0].name, "REFMUSE_API_TOKEN");
      assert.equal(doc.packages[0].environmentVariables[0].isSecret, true);
    }

    const pkgJson = JSON.parse(fs.readFileSync(path.join(PKG_ROOT, "package.json"), "utf8"));
    assert.ok(pkgJson.files.includes("LICENSE"), "package.json files must include LICENSE");
    const mcpLicense = fs.readFileSync(path.join(PKG_ROOT, "LICENSE"), "utf8");
    assert.ok(mcpLicense.includes("MIT License") && mcpLicense.includes("Copyright (c) 2026 RefMuse"));
  });
});

describe("refmuse-mcp protocol and tools", () => {
  let mock;
  let baseUrl;
  let tmpDir;

  before(async () => {
    mock = createMockApiServer();
    await new Promise((resolve) => mock.server.listen(0, "127.0.0.1", resolve));
    baseUrl = `http://127.0.0.1:${mock.server.address().port}`;
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "refmuse-mcp-test-"));
  });

  after(async () => {
    await new Promise((resolve) => mock.server.close(resolve));
    fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  it("handles NDJSON handshake, ping, tools/list (exact 11 tools), and tools/call", async () => {
    const input = new PassThrough();
    const output = new PassThrough();
    const responses = [];
    output.on("data", (chunk) => {
      for (const line of chunk.toString("utf8").split("\n")) {
        if (line.trim()) responses.push(JSON.parse(line));
      }
    });

    const client = new RefMuseClient({ baseUrl, apiToken: TEST_TOKEN });
    const server = new RefMuseMcpServer({ client, input, output });
    server.start();

    input.write(
      JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "initialize",
        params: { protocolVersion: "2025-03-26", capabilities: {}, clientInfo: { name: "test", version: "1" } },
      }) + "\n"
    );
    input.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");
    input.write(JSON.stringify({ jsonrpc: "2.0", id: 2, method: "ping" }) + "\n");
    input.write(JSON.stringify({ jsonrpc: "2.0", id: 3, method: "tools/list" }) + "\n");
    input.write(
      JSON.stringify({
        jsonrpc: "2.0",
        id: 4,
        method: "tools/call",
        params: { name: "refmuse_health", arguments: {} },
      }) + "\n"
    );
    input.end();
    await server.waitForDrain();

    assert.equal(responses.length, 4);
    assert.equal(responses[0].result.protocolVersion, "2025-03-26");
    assert.equal(responses[0].result.serverInfo.name, "refmuse-mcp");
    assert.deepEqual(responses[1].result, {});

    const toolNames = responses[2].result.tools.map((t) => t.name);
    assert.deepEqual(toolNames, [
      "refmuse_search",
      "refmuse_get_detail",
      "refmuse_download",
      "refmuse_list_verticals",
      "refmuse_health",
      "refmuse_list_models", "refmuse_list_animations", "refmuse_list_demos",
      "refmuse_list_prompts", "refmuse_get_ai3d_spec",
      "build_sceneir_blueprint",
    ]);

    const healthJson = JSON.stringify(responses[3].result);
    assert.ok(!healthJson.includes(TEST_TOKEN), "Token must never appear in health output");
    assert.equal(responses[3].result.structuredContent.ok, true);
    assert.equal(responses[3].result.structuredContent.token_configured, true);
  });

  it("drains in-flight async requests cleanly when stdin hits EOF immediately", async () => {
    const input = new PassThrough();
    const output = new PassThrough();
    const responses = [];
    output.on("data", (chunk) => {
      for (const line of chunk.toString("utf8").split("\n")) {
        if (line.trim()) responses.push(JSON.parse(line));
      }
    });

    const client = new RefMuseClient({ baseUrl });
    const server = new RefMuseMcpServer({ client, input, output });
    server.start();

    // Send delayed search request and close stdin immediately (EOF before response arrives)
    input.write(
      JSON.stringify({
        jsonrpc: "2.0",
        id: 77,
        method: "tools/call",
        params: { name: "refmuse_search", arguments: { q: "__slow__", limit: 1 } },
      }) + "\n"
    );
    input.end();

    await server.waitForDrain();
    assert.equal(responses.length, 1, "In-flight response must not be dropped on stdin EOF");
    assert.equal(responses[0].id, 77);
    assert.equal(responses[0].result.structuredContent.results[0].id, "ast_ga_slow001");

    // Also verify real subprocess piped stdin EOF does not drop delayed response
    const binPath = path.join(PKG_ROOT, "bin", "refmuse-mcp.mjs");
    const child = spawn(process.execPath, [binPath], {
      env: { ...process.env, REFMUSE_BASE_URL: baseUrl },
      stdio: ["pipe", "pipe", "pipe"],
    });
    let stdoutText = "";
    let stderrText = "";
    child.stdout.on("data", (d) => {
      stdoutText += d.toString("utf8");
    });
    child.stderr.on("data", (d) => {
      stderrText += d.toString("utf8");
    });
    child.stdin.end(
      JSON.stringify({
        jsonrpc: "2.0",
        id: 88,
        method: "tools/call",
        params: { name: "refmuse_search", arguments: { q: "__slow__", limit: 1 } },
      }) + "\n"
    );
    const exitCode = await new Promise((resolve) => child.once("close", resolve));
    assert.equal(exitCode, 0);
    assert.equal(stderrText.trim(), "");
    const parsedSub = JSON.parse(stdoutText.trim());
    assert.equal(parsedSub.id, 88);
    assert.equal(parsedSub.result.structuredContent.results[0].id, "ast_ga_slow001");
  });

  it("handles Content-Length framed JSON-RPC messages", async () => {
    const input = new PassThrough();
    const output = new PassThrough();
    let rawOut = "";
    output.on("data", (chunk) => {
      rawOut += chunk.toString("utf8");
    });

    const client = new RefMuseClient({ baseUrl });
    const server = new RefMuseMcpServer({ client, input, output });
    server.start();

    const body = JSON.stringify({ jsonrpc: "2.0", id: 10, method: "ping" });
    input.write(`Content-Length: ${Buffer.byteLength(body, "utf8")}\r\n\r\n${body}`);
    input.end();

    await server.waitForDrain();
    assert.match(rawOut, /^Content-Length: \d+\r\n\r\n/);
    const jsonPart = rawOut.split("\r\n\r\n")[1];
    assert.deepEqual(JSON.parse(jsonPart), { jsonrpc: "2.0", id: 10, result: {} });
  });

  it("aborts chunked JSON responses exceeding 4 MiB hard byte cap before JSON parsing", async () => {
    const client = new RefMuseClient({ baseUrl });
    await assert.rejects(
      () => client.getDetail("ast_oversized_chunked"),
      /exceeded safety limit/i
    );
  });

  it("extracts shader code in getDetail and returns pro_required on 403", async () => {
    const client = new RefMuseClient({ baseUrl });

    const detail = await client.getDetail("ast_vfx_shader01");
    assert.equal(detail.ok, true);
    assert.equal(detail.base64_included, false);
    assert.ok(detail.source_code_or_prompt.ue5_hlsl.includes("saturate"));
    assert.ok(detail.source_code_or_prompt.unity_shaderlab.includes("Shader"));
    assert.ok(detail.source_code_or_prompt.houdini_vex.includes("fit01"));

    const locked = await client.getDetail("ast_pro_locked01");
    assert.equal(locked.ok, false);
    assert.equal(locked.pro_required, true);
    assert.equal(locked.pricing_url, "https://refmuse.com/pricing");
  });

  it("downloads safely to disk with SHA-256 verification, zero Base64, Pro guidance, and SSRF protection", async () => {
    const client = new RefMuseClient({ baseUrl });

    const dl = await client.download({
      id: "ast_ga_test0001",
      out_dir: tmpDir,
      variant: "preview",
    });
    assert.equal(dl.ok, true);
    assert.equal(dl.base64_included, false);
    assert.equal(dl.saved_files.length, 1);
    const f = dl.saved_files[0];
    assert.equal(f.size_bytes, SAMPLE_BYTES.length);
    assert.equal(f.sha256, SAMPLE_SHA256);
    assert.equal(f.sha256_verified, true);
    assert.ok(fs.existsSync(f.path));
    assert.ok(!JSON.stringify(dl).includes("base64,"));

    const proDl = await client.download({
      id: "ast_ga_test0001",
      out_dir: tmpDir,
      variant: "master",
    });
    assert.equal(proDl.ok, false);
    assert.equal(proDl.pro_required, true);
    assert.equal(proDl.pricing_url, "https://refmuse.com/pricing");

    await assert.rejects(
      () => client.download({ id: "ast_ssrf_evil", out_dir: tmpDir }),
      /SSRF/i
    );
    await assert.rejects(
      () => client.download({ id: "ast_redirect_evil", out_dir: tmpDir }),
      /SSRF/i
    );
  });

  it("builds and validates 16/16-guardrail SceneIR blueprints via build_sceneir_blueprint MCP tool", async () => {
    const server = new RefMuseMcpServer({ client: new RefMuseClient({ baseUrl }) });
    const okMsg = await server.handleMessage({
      jsonrpc: "2.0",
      id: 901,
      method: "tools/call",
      params: {
        name: "build_sceneir_blueprint",
        arguments: {
          name: "Courtyard_Test_Scene",
          weather: ["afternoon", "rain", "morning", "dusk"],
          out_dir: tmpDir,
        },
      },
    });
    assert.equal(okMsg.result.isError, false);
    const bp = okMsg.result.structuredContent;
    assert.equal(bp.ok, true);
    assert.equal(bp.guardrails.passed, 16);
    assert.equal(bp.env1_blocks.length, 4);
    assert.ok(bp.env1_blocks.every((b) => b.byte_length === 34 && b.zlib_crc32_ok));
    assert.ok(fs.existsSync(bp.saved_path));
    assert.ok(Array.isArray(bp.cli_commands) && bp.cli_commands.length === 2);
    assert.ok(bp.cli_commands[0].includes("github:RefMuse/aimap#v0.2.0-preview.1 pack-scene"));
    assert.ok(bp.commands.pack_scene.includes("pack-scene"));
    assert.ok(bp.commands.compile_usd.includes("--target usd"));

    // Dynamic genre / kit_slug / custom model_slugs / custom material_slugs / target_engine / weather parity
    const soulsMsg = await server.handleMessage({
      jsonrpc: "2.0",
      id: 903,
      method: "tools/call",
      params: {
        name: "build_sceneir_blueprint",
        arguments: {
          genre: "souls",
          kit_slug: "dark-fantasy-stone-cliffs",
          model_slugs: ["ph_namaqualand_cliff_01", "ph_boulder_01"],
          material_slugs: ["wet_layered_dark_slate_cliff", "dry_stacked_mountain_granite_ashlar"],
          weather: "rain",
          target_engine: "ue58",
        },
      },
    });
    assert.equal(soulsMsg.result.isError, false);
    const soulsBp = soulsMsg.result.structuredContent;
    assert.equal(soulsBp.genre, "souls");
    assert.equal(soulsBp.kit_slug, "dark-fantasy-stone-cliffs");
    assert.equal(soulsBp.weather, "rain");
    assert.equal(soulsBp.target_engine, "ue58");
    assert.ok(soulsBp.cli_commands[1].includes("--target ue58"));
    assert.ok(soulsBp.cli_commands[1].includes("--weather rain"));
    assert.equal(soulsBp.engine_contract.target_engine, "ue58");
    assert.equal(soulsBp.asset_licenses.summary_license, "MIXED");
    assert.ok(
      JSON.stringify(soulsBp.scene_ir_json).includes(
        "https://refmuse.com/api/v1/sceneir/public-assets/materials/wet_layered_dark_slate_cliff.ai2d"
      )
    );
    assert.ok(
      JSON.stringify(soulsBp.scene_ir_json).includes(
        "https://refmuse.com/api/v1/sceneir/public-assets/models/ph_namaqualand_cliff_01.ai3d"
      )
    );

    const sekiroMsg = await server.handleMessage({
      jsonrpc: "2.0",
      id: 904,
      method: "tools/call",
      params: {
        name: "build_sceneir_blueprint",
        arguments: {
          genre: "sekiro",
          weather: "dusk",
          target_engine: "usd-blender",
        },
      },
    });
    const sekiroBp = sekiroMsg.result.structuredContent;
    assert.notEqual(sekiroBp.scene_ir_json.name, soulsBp.scene_ir_json.name);
    assert.notDeepEqual(sekiroBp.scene_ir_json.SHOT, soulsBp.scene_ir_json.SHOT);
    assert.ok(sekiroBp.cli_commands[1].includes("--target usd-blender"));
    assert.ok(sekiroBp.cli_commands[1].includes("--weather dusk"));

    const violations = [
      [{ lights: [{ type: "sun" }, { type: "directional" }] }, "ERR_ART_GUARD_DUPLICATE_DIRECTIONAL_SUN"],
      [{ lights: [{ type: "directional", lux: 135000 }] }, "ERR_ART_GUARD_SUN_LUX_EXCEEDED"],
      [{ lights: [{ type: "point", cast_shadows: false }] }, "ERR_ART_GUARD_UNOCCLUDED_FAKE_FILL"],
      [{ material_checks: [{ basecolor: [0.01, 0.2, 0.2], metallic: 0 }] }, "ERR_ART_GUARD_ALBEDO_OUT_OF_PBR_RANGE"],
      [{ fog_color: [1, 0, 0] }, "ERR_ART_GUARD_SKY_FOG_COLOR_DISCOUPLED"],
      [{ weather: "midnight" }, "ERR_ART_GUARD_WEATHER_PRESET"],
      [{ target_engine: "cryengine" }, "ERR_ART_GUARD_TARGET_ENGINE"],
      [
        {
          materials: { stone: "https://refmuse.com:8443/bad.ai2d" },
          models: { lantern: ["lantern.ai3d", "stone"] },
          instances: [["lantern", [0, 0, 0], [0, 0, 0], [1, 1, 1]]],
        },
        "ERR_ART_GUARD_ASSET_SOURCE",
      ],
      [
        {
          materials: { stone: "https://user" + "@" + "refmuse.com/bad.ai2d" },
          models: { lantern: ["lantern.ai3d", "stone"] },
          instances: [["lantern", [0, 0, 0], [0, 0, 0], [1, 1, 1]]],
        },
        "ERR_ART_GUARD_ASSET_SOURCE",
      ],
      [
        {
          materials: { stone: "ashlar.ai2d" },
          models: { lantern: ["lantern.ai3d", "stone"] },
          instances: [["lantern", [0, 0, 0], [0, 0, 0], [0, 1, 1]]],
        },
        "ERR_ART_GUARD_TRANSFORM",
      ],
    ];
    for (const [badArgs, expectedCode] of violations) {
      const badMsg = await server.handleMessage({
        jsonrpc: "2.0",
        id: 902,
        method: "tools/call",
        params: { name: "build_sceneir_blueprint", arguments: badArgs },
      });
      assert.equal(badMsg.result.isError, true);
      assert.equal(badMsg.result.structuredContent.code, expectedCode);
      assert.ok(badMsg.result.structuredContent.fix.length > 5);
    }
  });
});
