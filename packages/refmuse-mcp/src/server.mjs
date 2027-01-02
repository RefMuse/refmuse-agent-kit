import { PACKAGE_VERSION, RefMuseClient } from "./client.mjs";
import { TOOL_DEFINITIONS, callTool } from "./tools.mjs";

export const SUPPORTED_PROTOCOL_VERSIONS = Object.freeze([
  "2025-03-26",
  "2024-11-05",
  "2024-10-07",
]);

export class RefMuseMcpServer {
  constructor({ client = new RefMuseClient(), input = process.stdin, output = process.stdout } = {}) {
    this.client = client;
    this.input = input;
    this.output = output;
    this.framing = null; // "ndjson" | "content-length"
    this._buffer = Buffer.alloc(0);
    this._inputEnded = false;
    this._outputBroken = false;
    this._pendingCount = 0;
    this._drainResolvers = [];
  }

  async handleMessage(message) {
    if (!message || typeof message !== "object" || message.jsonrpc !== "2.0") {
      return {
        jsonrpc: "2.0",
        id: message?.id ?? null,
        error: { code: -32600, message: "Invalid JSON-RPC 2.0 request." },
      };
    }

    const { id, method, params } = message;
    const isNotification = id === undefined;

    if (method === "notifications/initialized" || (typeof method === "string" && method.startsWith("notifications/"))) {
      return null;
    }

    if (method === "initialize") {
      const requested = params?.protocolVersion;
      const negotiated = SUPPORTED_PROTOCOL_VERSIONS.includes(requested)
        ? requested
        : SUPPORTED_PROTOCOL_VERSIONS[0];
      return {
        jsonrpc: "2.0",
        id,
        result: {
          protocolVersion: negotiated,
          capabilities: {
            tools: {
              listChanged: false,
            },
          },
          serverInfo: {
            name: "refmuse-mcp",
            version: PACKAGE_VERSION,
          },
          instructions:
            "Use refmuse_list_models, refmuse_list_animations, refmuse_list_demos and refmuse_list_prompts for catalogs, refmuse_get_ai3d_spec for *.ai3d, and build_sceneir_blueprint to assemble 16/16-guardrail SceneIR JSON blueprints for aimap pack-scene and compile --target usd|ue58|usd-blender. Use refmuse_search to discover game art, cinema stills, PBR materials, VFX/shader references, and motion breakdowns on https://refmuse.com; use refmuse_get_detail for full metadata/code; use refmuse_download to save permitted files directly to disk (never Base64).",
        },
      };
    }

    if (method === "ping") {
      return { jsonrpc: "2.0", id, result: {} };
    }

    if (method === "tools/list") {
      return {
        jsonrpc: "2.0",
        id,
        result: {
          tools: TOOL_DEFINITIONS,
        },
      };
    }

    if (method === "tools/call") {
      const toolName = params?.name;
      if (typeof toolName !== "string" || !toolName) {
        return {
          jsonrpc: "2.0",
          id,
          error: { code: -32602, message: "Missing required parameter: params.name" },
        };
      }
      const toolResult = await callTool(this.client, toolName, params?.arguments || {});
      return {
        jsonrpc: "2.0",
        id,
        result: toolResult,
      };
    }

    if (isNotification) {
      return null;
    }

    return {
      jsonrpc: "2.0",
      id,
      error: { code: -32601, message: `Method not found: ${method}` },
    };
  }

  _writeMessage(payload) {
    if (this._outputBroken || !payload) return;
    const jsonText = JSON.stringify(payload);
    if (this.framing === "content-length") {
      const bytes = Buffer.byteLength(jsonText, "utf8");
      this.output.write(`Content-Length: ${bytes}\r\n\r\n${jsonText}`);
    } else {
      this.output.write(`${jsonText}\n`);
    }
  }

  _maybeResolveDrain() {
    if (this._inputEnded && this._pendingCount === 0 && this._drainResolvers.length > 0) {
      const resolvers = this._drainResolvers.splice(0);
      for (const resolve of resolvers) {
        resolve();
      }
    }
  }

  waitForDrain() {
    if (this._inputEnded && this._pendingCount === 0) {
      return Promise.resolve();
    }
    return new Promise((resolve) => {
      this._drainResolvers.push(resolve);
    });
  }

  _drainBuffer({ flushEof = false } = {}) {
    while (this._buffer.length > 0) {
      // Skip leading CR/LF whitespace between frames.
      let start = 0;
      while (start < this._buffer.length && (this._buffer[start] === 0x0a || this._buffer[start] === 0x0d)) {
        start += 1;
      }
      if (start > 0) {
        this._buffer = this._buffer.subarray(start);
      }
      if (this._buffer.length === 0) {
        return;
      }

      // Auto-detect Content-Length framing vs NDJSON framing.
      const headPreview = this._buffer.subarray(0, Math.min(32, this._buffer.length)).toString("ascii");
      const isContentLength = /^content-length\s*:/i.test(headPreview);

      if (isContentLength) {
        this.framing = "content-length";
        const sepIdx = this._buffer.indexOf("\r\n\r\n");
        const lfSepIdx = sepIdx === -1 ? this._buffer.indexOf("\n\n") : -1;
        const headerEnd = sepIdx !== -1 ? sepIdx : lfSepIdx;
        const sepLen = sepIdx !== -1 ? 4 : 2;
        if (headerEnd === -1) {
          return; // Wait for full headers.
        }
        const headerText = this._buffer.subarray(0, headerEnd).toString("ascii");
        const match = /content-length\s*:\s*(\d+)/i.exec(headerText);
        if (!match) {
          this._buffer = this._buffer.subarray(headerEnd + sepLen);
          this._writeMessage({
            jsonrpc: "2.0",
            id: null,
            error: { code: -32700, message: "Malformed Content-Length header." },
          });
          continue;
        }
        const contentLen = Number(match[1]);
        const bodyStart = headerEnd + sepLen;
        if (this._buffer.length < bodyStart + contentLen) {
          return; // Wait for full body.
        }
        const bodyText = this._buffer.subarray(bodyStart, bodyStart + contentLen).toString("utf8");
        this._buffer = this._buffer.subarray(bodyStart + contentLen);
        this._dispatchRawJson(bodyText);
        continue;
      }

      // Standard MCP stdio newline-delimited JSON.
      this.framing = this.framing || "ndjson";
      const nlIdx = this._buffer.indexOf(0x0a);
      if (nlIdx === -1) {
        if (!flushEof) {
          return; // Wait for newline terminator.
        }
        const tail = this._buffer.toString("utf8").trim();
        this._buffer = Buffer.alloc(0);
        if (tail) {
          this._dispatchRawJson(tail);
        }
        return;
      }
      const line = this._buffer.subarray(0, nlIdx).toString("utf8").trim();
      this._buffer = this._buffer.subarray(nlIdx + 1);
      if (!line) {
        continue;
      }
      this._dispatchRawJson(line);
    }
  }

  _dispatchRawJson(rawText) {
    let parsed;
    try {
      parsed = JSON.parse(rawText);
    } catch {
      this._writeMessage({
        jsonrpc: "2.0",
        id: null,
        error: { code: -32700, message: "Parse error: invalid JSON." },
      });
      return;
    }

    this._pendingCount += 1;
    Promise.resolve(this.handleMessage(parsed))
      .then((response) => {
        if (response) {
          this._writeMessage(response);
        }
      })
      .catch((err) => {
        if (parsed?.id !== undefined) {
          this._writeMessage({
            jsonrpc: "2.0",
            id: parsed.id,
            error: { code: -32603, message: err?.message || "Internal server error." },
          });
        }
      })
      .finally(() => {
        this._pendingCount -= 1;
        this._maybeResolveDrain();
      });
  }

  start() {
    this.output.on("error", () => {
      this._outputBroken = true;
    });

    this.input.on("data", (chunk) => {
      if (this._inputEnded) return;
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk, "utf8");
      this._buffer = Buffer.concat([this._buffer, buf]);
      this._drainBuffer();
    });

    this.input.on("end", () => {
      // Flush any trailing NDJSON request, stop accepting new input, and allow all
      // in-flight async requests to complete and flush to stdout cleanly.
      this._drainBuffer({ flushEof: true });
      this._inputEnded = true;
      this._maybeResolveDrain();
    });

    this.input.on("error", () => {
      this._inputEnded = true;
      this._maybeResolveDrain();
    });

    return this;
  }
}

export function startStdioServer(options = {}) {
  const server = new RefMuseMcpServer(options);
  return server.start();
}
