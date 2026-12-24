import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const DEFAULT_BASE_URL = "https://refmuse.com";
export const PRICING_URL = "https://refmuse.com/pricing";
export const DOCS_URL = "https://refmuse.com/llms.txt";
export const DEFAULT_MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024; // 50 MB
export const HARD_MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024; // 200 MB
export const DEFAULT_MAX_JSON_BYTES = 4 * 1024 * 1024; // 4 MiB

const ASSET_ID_RE = /^[A-Za-z0-9_-]{3,128}$/;
const WINDOWS_RESERVED_RE = /^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)/i;
const DRIVE_RELATIVE_RE = /^[A-Za-z]:(?![\\/])/;
const TRAVERSAL_SEGMENT_RE = /(^|[\\/])\.\.([\\/]|$)/;
const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1", "[::1]"]);

export function resolveBaseUrl(rawUrl) {
  const candidate = (rawUrl || DEFAULT_BASE_URL).trim();
  let parsed;
  try {
    parsed = new URL(candidate);
  } catch {
    throw new Error("Invalid REFMUSE_BASE_URL: must be a valid HTTP(S) URL.");
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
    throw new Error("Invalid REFMUSE_BASE_URL: only https: or http: protocols are allowed.");
  }
  if (parsed.username || parsed.password) {
    throw new Error("Invalid REFMUSE_BASE_URL: embedded credentials are not allowed.");
  }
  return parsed.origin;
}

export function isAuthSafeBaseUrl(baseUrl) {
  const parsed = new URL(resolveBaseUrl(baseUrl));
  if (parsed.protocol === "https:") {
    return true;
  }
  return parsed.protocol === "http:" && LOOPBACK_HOSTS.has(parsed.hostname.toLowerCase());
}

export function resolveMaxDownloadBytes(rawValue) {
  if (rawValue === undefined || rawValue === null || rawValue === "") {
    return DEFAULT_MAX_DOWNLOAD_BYTES;
  }
  const n = Number(rawValue);
  if (!Number.isFinite(n) || n <= 0) {
    throw new Error("Invalid REFMUSE_MAX_DOWNLOAD_BYTES: must be a positive integer.");
  }
  return Math.min(Math.floor(n), HARD_MAX_DOWNLOAD_BYTES);
}

export function validateAssetId(id) {
  if (typeof id !== "string" || !ASSET_ID_RE.test(id.trim())) {
    throw new Error("Invalid asset id: expected 3-128 alphanumeric, hyphen, or underscore characters.");
  }
  return id.trim();
}

export function assertAllowedDownloadUrl(rawUrl, allowedBaseUrl = DEFAULT_BASE_URL) {
  if (typeof rawUrl !== "string" || !rawUrl.trim()) {
    throw new Error("Download URL is missing.");
  }
  const allowed = new URL(resolveBaseUrl(allowedBaseUrl));
  let parsed;
  try {
    parsed = new URL(rawUrl, allowed.origin);
  } catch {
    throw new Error("Download URL is malformed.");
  }
  if (parsed.username || parsed.password) {
    throw new Error("SSRF guard blocked download URL containing credentials.");
  }
  if (parsed.origin !== allowed.origin || parsed.protocol !== allowed.protocol) {
    throw new Error(
      `SSRF guard blocked download URL outside allowed origin (${allowed.origin}): got ${parsed.origin}`
    );
  }
  return parsed.toString();
}

function isWindowsReservedName(segment) {
  const trimmed = String(segment || "").replace(/[. ]+$/g, "");
  return WINDOWS_RESERVED_RE.test(trimmed);
}

export function sanitizeFilename(rawName, fallback = "asset.bin") {
  const candidate = typeof rawName === "string" ? rawName.trim() : "";
  if (!candidate) {
    return fallback;
  }
  if (candidate.includes("\0") || TRAVERSAL_SEGMENT_RE.test(candidate)) {
    throw new Error("Unsafe filename rejected: path traversal or null byte detected.");
  }
  if (DRIVE_RELATIVE_RE.test(candidate)) {
    throw new Error("Unsafe filename rejected: drive-relative path is not allowed.");
  }
  // Reject any path separators in server-supplied filenames to prevent directory escapes.
  const normalized = candidate.replace(/\\/g, "/");
  const base = path.posix.basename(normalized);
  if (base !== normalized) {
    throw new Error("Unsafe filename rejected: directory separators are not allowed.");
  }
  if (isWindowsReservedName(base)) {
    throw new Error(`Unsafe filename rejected: Windows reserved device name (${base}).`);
  }
  const cleaned = base
    .replace(/[\x00-\x1f\x7f<>:"|?*]/g, "_")
    .replace(/\s+/g, "_")
    .replace(/^\.+/, "");
  if (!cleaned || cleaned === "." || cleaned === "..") {
    return fallback;
  }
  if (isWindowsReservedName(cleaned)) {
    throw new Error(`Unsafe filename rejected: Windows reserved device name (${cleaned}).`);
  }
  return cleaned.slice(0, 180);
}

function normalizeForCompare(p) {
  const resolved = path.resolve(p);
  return process.platform === "win32" ? resolved.toLowerCase() : resolved;
}

export function isPathInside(parentDir, childPath) {
  const normParent = normalizeForCompare(parentDir);
  const normChild = normalizeForCompare(childPath);
  if (normChild === normParent) {
    return false;
  }
  const prefix = normParent.endsWith(path.sep) ? normParent : normParent + path.sep;
  return normChild.startsWith(prefix);
}

function assertNoReservedPathSegments(rawPath) {
  const stripped = rawPath.replace(/^[A-Za-z]:/, "");
  const segments = stripped.split(/[\\/]+/).filter(Boolean);
  for (const seg of segments) {
    if (isWindowsReservedName(seg)) {
      throw new Error(`Unsafe out_dir rejected: Windows reserved device name (${seg}).`);
    }
  }
}

function assertNoSymlinkSegments(baseDir, relPath) {
  const parts = relPath.split(path.sep).filter(Boolean);
  let cursor = baseDir;
  for (const part of parts) {
    cursor = path.join(cursor, part);
    const stat = fs.lstatSync(cursor, { throwIfNoEntry: false });
    if (stat) {
      if (stat.isSymbolicLink()) {
        throw new Error(`Unsafe output directory rejected: symlink/junction detected at ${part}.`);
      }
      if (!stat.isDirectory()) {
        throw new Error(`Output path component is not a directory: ${part}.`);
      }
    }
  }
}

function resolveAbsoluteWalkAnchor(resolvedOut) {
  // Respect OS-managed system temp root (e.g. macOS /var -> /private/var) without
  // exempting any user-created symlink or NTFS junction below it.
  const tmpRaw = path.resolve(os.tmpdir());
  if (
    normalizeForCompare(resolvedOut) === normalizeForCompare(tmpRaw) ||
    isPathInside(tmpRaw, resolvedOut)
  ) {
    return tmpRaw;
  }
  try {
    const tmpReal = fs.realpathSync(tmpRaw);
    if (
      normalizeForCompare(resolvedOut) === normalizeForCompare(tmpReal) ||
      isPathInside(tmpReal, resolvedOut)
    ) {
      return tmpReal;
    }
  } catch {
    // Fall back to filesystem root.
  }
  return path.parse(resolvedOut).root;
}

export function prepareSafeOutDir(outDir, { cwd = process.cwd() } = {}) {
  if (typeof outDir !== "string" || !outDir.trim()) {
    throw new Error("out_dir is required and must be a non-empty directory path.");
  }
  if (outDir.includes("\0")) {
    throw new Error("Unsafe out_dir rejected: null byte detected.");
  }
  const trimmed = outDir.trim();
  if (DRIVE_RELATIVE_RE.test(trimmed)) {
    throw new Error("Unsafe out_dir rejected: drive-relative paths (e.g. C:foo) are not allowed.");
  }
  if (TRAVERSAL_SEGMENT_RE.test(trimmed)) {
    throw new Error("Unsafe out_dir rejected: parent directory traversal ('..') is not allowed.");
  }
  assertNoReservedPathSegments(trimmed);

  const isAbs = path.isAbsolute(trimmed);
  const resolvedOut = isAbs ? path.resolve(trimmed) : path.resolve(cwd, trimmed);

  if (!isAbs) {
    const realCwd = fs.realpathSync(cwd);
    const rel = path.relative(path.resolve(cwd), resolvedOut);
    if (rel.startsWith("..") || path.isAbsolute(rel)) {
      throw new Error("Unsafe out_dir rejected: relative path escapes working directory.");
    }
    if (rel) {
      assertNoSymlinkSegments(path.resolve(cwd), rel);
    }
    fs.mkdirSync(resolvedOut, { recursive: true });
    const realOut = fs.realpathSync(resolvedOut);
    if (
      normalizeForCompare(realOut) !== normalizeForCompare(realCwd) &&
      !isPathInside(realCwd, realOut)
    ) {
      throw new Error("Unsafe out_dir rejected: resolved path escapes working directory via symlink.");
    }
    return realOut;
  }

  // Absolute path: walk every component from the trusted root/temp anchor down to resolvedOut
  // so an intermediate symlink or NTFS junction (e.g. out/<junction>/existing_sub) is blocked.
  const anchor = resolveAbsoluteWalkAnchor(resolvedOut);
  const relFromAnchor = path.relative(anchor, resolvedOut);
  if (relFromAnchor) {
    assertNoSymlinkSegments(anchor, relFromAnchor);
  }
  const leafStat = fs.lstatSync(resolvedOut, { throwIfNoEntry: false });
  if (leafStat) {
    if (leafStat.isSymbolicLink()) {
      throw new Error("Unsafe out_dir rejected: target directory cannot be a symlink.");
    }
    if (!leafStat.isDirectory()) {
      throw new Error("Invalid out_dir: path exists and is not a directory.");
    }
  } else {
    fs.mkdirSync(resolvedOut, { recursive: true });
  }

  const realAnchor = fs.realpathSync(anchor);
  const realOut = fs.realpathSync(resolvedOut);
  if (
    relFromAnchor &&
    normalizeForCompare(realOut) !== normalizeForCompare(realAnchor) &&
    !isPathInside(realAnchor, realOut)
  ) {
    throw new Error("Unsafe out_dir rejected: resolved path escapes anchor via symlink/junction.");
  }
  return realOut;
}

export function resolveSafeTargetFile(realOutDir, rawFilename, fallback = "asset.bin") {
  const safeName = sanitizeFilename(rawFilename, fallback);
  const targetPath = path.resolve(realOutDir, safeName);
  if (!isPathInside(realOutDir, targetPath)) {
    throw new Error("Unsafe target file rejected: resolved path escapes out_dir.");
  }
  // Use lstatSync with throwIfNoEntry:false (never existsSync) so dangling symlinks are caught!
  const stat = fs.lstatSync(targetPath, { throwIfNoEntry: false });
  if (stat) {
    if (stat.isSymbolicLink()) {
      throw new Error(`Unsafe target file rejected: ${safeName} is a symlink.`);
    }
    if (stat.isDirectory()) {
      throw new Error(`Invalid target file: ${safeName} is an existing directory.`);
    }
  }
  return { safeName, targetPath };
}

export function redactSecrets(input, token) {
  let text = typeof input === "string" ? input : String(input ?? "");
  if (token && token.length >= 4) {
    text = text.split(token).join("[REDACTED]");
  }
  text = text.replace(/Bearer\s+[A-Za-z0-9._~+/=-]+/gi, "Bearer [REDACTED]");
  return text;
}
