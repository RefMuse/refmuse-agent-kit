"""Security guards for RefMuse CLI: path traversal, symlink/junction escape, SSRF, and token redaction."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlparse

DEFAULT_BASE_URL = "https://refmuse.com"
PRICING_URL = "https://refmuse.com/pricing"
DOCS_URL = "https://refmuse.com/llms.txt"
DEFAULT_MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
HARD_MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024  # 200 MB
DEFAULT_MAX_JSON_BYTES = 4 * 1024 * 1024  # 4 MiB

_ASSET_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,128}$")
_TRAVERSAL_RE = re.compile(r"(^|[\\/])\.\.([\\/]|$)")
_DRIVE_RELATIVE_RE = re.compile(r"^[A-Za-z]:(?![\\/])")
_WINDOWS_RESERVED_RE = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)", re.IGNORECASE)
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})
_WIN_LINK_REPARSE_TAGS = frozenset({0xA0000003, 0xA000000C})  # MOUNT_POINT (junction), SYMLINK


def resolve_base_url(raw_url: str | None) -> str:
    candidate = (raw_url or DEFAULT_BASE_URL).strip()
    parsed = urlparse(candidate)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError("Invalid REFMUSE_BASE_URL: must be a valid https:// or http:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("Invalid REFMUSE_BASE_URL: embedded credentials are not allowed.")
    return f"{parsed.scheme}://{parsed.netloc}"


def is_auth_safe_base_url(base_url: str) -> bool:
    parsed = urlparse(resolve_base_url(base_url))
    if parsed.scheme.lower() == "https":
        return True
    host = (parsed.hostname or "").lower()
    return parsed.scheme.lower() == "http" and host in _LOOPBACK_HOSTS


def resolve_max_download_bytes(raw_value: str | int | None) -> int:
    if raw_value is None or raw_value == "":
        return DEFAULT_MAX_DOWNLOAD_BYTES
    try:
        n = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid REFMUSE_MAX_DOWNLOAD_BYTES: must be a positive integer.") from exc
    if n <= 0:
        raise ValueError("Invalid REFMUSE_MAX_DOWNLOAD_BYTES: must be a positive integer.")
    return min(n, HARD_MAX_DOWNLOAD_BYTES)


def validate_asset_id(asset_id: str) -> str:
    if not isinstance(asset_id, str) or not _ASSET_ID_RE.match(asset_id.strip()):
        raise ValueError("Invalid asset id: expected 3-128 alphanumeric, hyphen, or underscore characters.")
    return asset_id.strip()


def _origin(parsed) -> str:
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def assert_allowed_download_url(raw_url: str, allowed_base_url: str = DEFAULT_BASE_URL) -> str:
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise ValueError("Download URL is missing.")
    allowed_origin_str = resolve_base_url(allowed_base_url)
    allowed_parsed = urlparse(allowed_origin_str)
    joined = urljoin(allowed_origin_str + "/", raw_url.strip())
    parsed = urlparse(joined)
    if parsed.username or parsed.password:
        raise ValueError("SSRF guard blocked download URL containing credentials.")
    if _origin(parsed) != _origin(allowed_parsed) or parsed.scheme.lower() != allowed_parsed.scheme.lower():
        raise ValueError(
            f"SSRF guard blocked download URL outside allowed origin ({allowed_origin_str}): got {_origin(parsed)}"
        )
    return joined


def _is_windows_reserved_name(segment: str) -> bool:
    trimmed = str(segment or "").rstrip(". ")
    return bool(_WINDOWS_RESERVED_RE.match(trimmed))


def sanitize_filename(raw_name: str | None, fallback: str = "asset.bin") -> str:
    candidate = raw_name.strip() if isinstance(raw_name, str) else ""
    if not candidate:
        return fallback
    if "\x00" in candidate or _TRAVERSAL_RE.search(candidate):
        raise ValueError("Unsafe filename rejected: path traversal or null byte detected.")
    if _DRIVE_RELATIVE_RE.match(candidate):
        raise ValueError("Unsafe filename rejected: drive-relative path is not allowed.")
    normalized = candidate.replace("\\", "/")
    if "/" in normalized:
        raise ValueError("Unsafe filename rejected: directory separators are not allowed.")
    if _is_windows_reserved_name(normalized):
        raise ValueError(f"Unsafe filename rejected: Windows reserved device name ({normalized}).")
    cleaned = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]", "_", normalized)
    cleaned = re.sub(r"\s+", "_", cleaned).lstrip(".")
    if not cleaned or cleaned in (".", ".."):
        return fallback
    if _is_windows_reserved_name(cleaned):
        raise ValueError(f"Unsafe filename rejected: Windows reserved device name ({cleaned}).")
    return cleaned[:180]


def _is_path_inside(parent_dir: str, child_path: str) -> bool:
    parent_norm = os.path.normcase(os.path.abspath(parent_dir))
    child_norm = os.path.normcase(os.path.abspath(child_path))
    if parent_norm == child_norm:
        return False
    try:
        return os.path.commonpath([parent_norm, child_norm]) == parent_norm
    except ValueError:
        return False


def _is_link_or_junction(path: str) -> bool:
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    if isjunction and isjunction(path):
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return False
    reparse_tag = getattr(st, "st_reparse_tag", 0)
    return bool(reparse_tag in _WIN_LINK_REPARSE_TAGS)


def _assert_no_reserved_path_segments(raw_path: str) -> None:
    stripped = re.sub(r"^[A-Za-z]:", "", raw_path)
    for seg in re.split(r"[\\/]+", stripped):
        if seg and _is_windows_reserved_name(seg):
            raise ValueError(f"Unsafe output directory rejected: Windows reserved device name ({seg}).")


def _assert_no_symlink_segments(base_dir: str, rel_path: str) -> None:
    cursor = base_dir
    for part in Path(rel_path).parts:
        cursor = os.path.join(cursor, part)
        if os.path.lexists(cursor):
            if _is_link_or_junction(cursor):
                raise ValueError(f"Unsafe output directory rejected: symlink/junction detected at {part}.")
            if not os.path.isdir(cursor):
                raise ValueError(f"Output path component is not a directory: {part}.")


def _resolve_absolute_walk_anchor(resolved_out: str) -> str:
    tmp_raw = os.path.abspath(tempfile.gettempdir())
    if os.path.normcase(resolved_out) == os.path.normcase(tmp_raw) or _is_path_inside(tmp_raw, resolved_out):
        return tmp_raw
    tmp_real = os.path.realpath(tmp_raw)
    if os.path.normcase(resolved_out) == os.path.normcase(tmp_real) or _is_path_inside(tmp_real, resolved_out):
        return tmp_real
    drive, _ = os.path.splitdrive(resolved_out)
    return (drive + os.sep) if drive else os.sep


def prepare_safe_out_dir(out_dir: str, cwd: str | None = None) -> str:
    if not isinstance(out_dir, str) or not out_dir.strip():
        raise ValueError("--out directory is required and must be non-empty.")
    if "\x00" in out_dir:
        raise ValueError("Unsafe output directory rejected: null byte detected.")
    trimmed = out_dir.strip()
    if _DRIVE_RELATIVE_RE.match(trimmed):
        raise ValueError("Unsafe output directory rejected: drive-relative paths (e.g. C:foo) are not allowed.")
    if _TRAVERSAL_RE.search(trimmed):
        raise ValueError("Unsafe output directory rejected: parent directory traversal ('..') is not allowed.")
    _assert_no_reserved_path_segments(trimmed)

    base_cwd = os.path.abspath(cwd or os.getcwd())
    is_abs = os.path.isabs(trimmed)
    resolved_out = os.path.abspath(trimmed) if is_abs else os.path.abspath(os.path.join(base_cwd, trimmed))

    if not is_abs:
        real_cwd = os.path.realpath(base_cwd)
        rel = os.path.relpath(resolved_out, base_cwd)
        if rel.startswith("..") or os.path.isabs(rel):
            raise ValueError("Unsafe output directory rejected: relative path escapes working directory.")
        if rel and rel != ".":
            _assert_no_symlink_segments(base_cwd, rel)
        os.makedirs(resolved_out, exist_ok=True)
        real_out = os.path.realpath(resolved_out)
        if os.path.normcase(real_out) != os.path.normcase(real_cwd) and not _is_path_inside(real_cwd, real_out):
            raise ValueError("Unsafe output directory rejected: resolved path escapes working directory via symlink.")
        return real_out

    # Absolute path: walk every ancestor segment from trusted root/temp anchor down to resolved_out.
    anchor = _resolve_absolute_walk_anchor(resolved_out)
    rel_from_anchor = os.path.relpath(resolved_out, anchor)
    if rel_from_anchor and rel_from_anchor != ".":
        _assert_no_symlink_segments(anchor, rel_from_anchor)

    if os.path.lexists(resolved_out):
        if _is_link_or_junction(resolved_out):
            raise ValueError("Unsafe output directory rejected: target directory cannot be a symlink.")
        if not os.path.isdir(resolved_out):
            raise ValueError("Invalid output directory: path exists and is not a directory.")
    else:
        os.makedirs(resolved_out, exist_ok=True)

    real_anchor = os.path.realpath(anchor)
    real_out = os.path.realpath(resolved_out)
    if (
        rel_from_anchor
        and rel_from_anchor != "."
        and os.path.normcase(real_out) != os.path.normcase(real_anchor)
        and not _is_path_inside(real_anchor, real_out)
    ):
        raise ValueError("Unsafe output directory rejected: resolved path escapes anchor via symlink/junction.")
    return real_out


def resolve_safe_target_file(real_out_dir: str, raw_filename: str | None, fallback: str = "asset.bin") -> tuple[str, str]:
    safe_name = sanitize_filename(raw_filename, fallback)
    target_path = os.path.abspath(os.path.join(real_out_dir, safe_name))
    if not _is_path_inside(real_out_dir, target_path):
        raise ValueError("Unsafe target file rejected: resolved path escapes output directory.")
    if os.path.lexists(target_path):
        if _is_link_or_junction(target_path):
            raise ValueError(f"Unsafe target file rejected: {safe_name} is a symlink.")
        if os.path.isdir(target_path):
            raise ValueError(f"Invalid target file: {safe_name} is an existing directory.")
    return safe_name, target_path


def redact_secrets(text: str, token: str | None = None) -> str:
    cleaned = str(text)
    if token and len(token) >= 4:
        cleaned = cleaned.replace(token, "[REDACTED]")
    return _BEARER_RE.sub("Bearer [REDACTED]", cleaned)
