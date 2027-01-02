"""Zero-dependency HTTP client for RefMuse public Agent REST API."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from importlib.resources import files

from .security import (
    DEFAULT_BASE_URL,
    DEFAULT_MAX_JSON_BYTES,
    DOCS_URL,
    PRICING_URL,
    assert_allowed_download_url,
    is_auth_safe_base_url,
    prepare_safe_out_dir,
    redact_secrets,
    resolve_base_url,
    resolve_max_download_bytes,
    resolve_safe_target_file,
    validate_asset_id,
)

from .sceneir_blueprint import SceneIrGuardError, build_sceneir_blueprint

VERSION = "0.4.0"

VALID_VERTICALS = (
    "game_art",
    "cinema",
    "pbr_material",
    "vfx_ref",
    "motion_ref",
    "prompt",
    "all",
)

VERTICAL_CATALOG = (
    {
        "vertical": "game_art",
        "label": "Game Art Stills",
        "description": "Curated concept art, environment, lighting, and character stills for visual study.",
        "typical_license": "editorial_ref_only (study/VLM inspiration only; never bundle into game builds)",
    },
    {
        "vertical": "cinema",
        "label": "Cinema Stills",
        "description": "Curated film frames for composition, color grading, framing, and lighting study.",
        "typical_license": "editorial_ref_only (study/VLM inspiration only; never bundle into game builds)",
    },
    {
        "vertical": "pbr_material",
        "label": "PBR Materials (371+)",
        "description": "Seamless PBR materials with 3D height displacement previews, OpenGL (+Y) normals, and multi-channel maps (albedo, normal, roughness, ao, height).",
        "typical_license": "refmuse_owned or cc0 (cleared for commercial game production)",
    },
    {
        "vertical": "vfx_ref",
        "label": "VFX & Shader Reference",
        "description": "Physics VFX clips, 4x4 contact strips, apex timelines, plus Custom HLSL / Unity ShaderLab / Houdini VEX references where available.",
        "typical_license": "refmuse_owned (see asset LEGAL_NOTICE and render notes)",
    },
    {
        "vertical": "motion_ref",
        "label": "60fps / Frame-by-Frame Motion Reference",
        "description": "Character movement, turnarounds, hair dynamics, and action timing contact strips with frame timelines.",
        "typical_license": "refmuse_owned (see asset LEGAL_NOTICE)",
    },
    {
        "vertical": "prompt",
        "label": "Structured Prompt References",
        "description": "Curated generation prompt breakdowns with style tags and dominant color palettes.",
        "typical_license": "refmuse_owned (see asset LEGAL_NOTICE)",
    },
)

PLAN_LIMITS = {
    "catalog_summary": {
        "curated_stills": "12,360+",
        "pbr_materials": 371,
        "animations": "60fps breakdowns & frame timelines",
        "vfx_shaders": "Runnable Custom HLSL in recorded renders + Unity ShaderLab & Houdini VEX companion source",
        "web_tools": [
            "https://refmuse.com/tools/seamless-checker",
            "https://refmuse.com/tools/color-palette",
        ],
    },
    "free_anonymous": {
        "auth_required": False,
        "access": "IP rate-limited public search, metadata inspection, and permitted preview pulls.",
        "daily_account_limits_utc": {
            "searches": 300,
            "inspections": 20,
            "image_pulls": 30,
            "pbr_bundles": 10,
            "motion_pulls": 15,
            "resets_at": "00:00 UTC",
        },
    },
    "pro": {
        "price_usd_monthly": "$6.90/mo",
        "pricing_url": PRICING_URL,
        "auth": "Set REFMUSE_API_TOKEN (sent via Authorization: Bearer header).",
        "daily_limits_utc": {
            "searches": 5000,
            "inspections": 5000,
            "image_pulls": 500,
            "pbr_bundles": 200,
            "motion_pulls": 60,
            "resets_at": "00:00 UTC",
        },
    },
    "docs_url": DOCS_URL,
}

_CODE_KEY_RE = re.compile(r"(hlsl|shader|vex|unity|ue5|houdini|code|script|prompt|source)", re.IGNORECASE)
_DATA_URI_RE = re.compile(r"^data:[^;]+;base64,", re.IGNORECASE)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevent urllib from following redirects before SSRF origin re-validation."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _is_pro_lock(status: int, body: dict[str, Any] | None) -> bool:
    if status == 402:
        return True
    if status in (401, 403):
        err = str((body or {}).get("error", "")).lower()
        if (
            "plan_restricted" in err
            or "pro" in err
            or "upgrade" in err
            or "tier" in err
            or (body or {}).get("pro_locked") is True
            or bool((body or {}).get("upgrade_hint"))
        ):
            return True
        return status == 403
    return False


def _build_pro_required(status: int, body: dict[str, Any] | None, **extra: Any) -> dict[str, Any]:
    b = body or {}
    payload: dict[str, Any] = {
        "ok": False,
        "pro_required": True,
        "status": status,
        "error": b.get("error") or "plan_restricted",
        "upgrade_hint": b.get("upgrade_hint")
        or "Pro ($6.90/mo) unlocks higher resolution files, multi-channel PBR maps, and higher daily API limits.",
        "pricing_url": PRICING_URL,
        "message": "This asset variant or resolution requires an authorized token (REFMUSE_API_TOKEN). See https://refmuse.com/pricing.",
    }
    if b.get("LEGAL_NOTICE"):
        payload["LEGAL_NOTICE"] = b["LEGAL_NOTICE"]
    if b.get("usage_policy"):
        payload["usage_policy"] = b["usage_policy"]
    payload.update(extra)
    return payload


def _extract_code_fields(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    out: dict[str, Any] = {}
    for key, val in payload.items():
        if not _CODE_KEY_RE.search(key):
            continue
        if isinstance(val, str) and val.strip() and not _DATA_URI_RE.match(val.strip()):
            out[key] = val
        elif isinstance(val, dict):
            nested = {
                nk: nv
                for nk, nv in val.items()
                if isinstance(nv, str) and not _DATA_URI_RE.match(nv.strip())
            }
            if nested:
                out[key] = nested
    return out or None


def _compact_timeline(timeline: Any) -> dict[str, Any] | None:
    if not isinstance(timeline, dict):
        return None
    return {
        "fps": timeline.get("fps"),
        "frame_count": timeline.get("frame_count"),
        "duration_ms": timeline.get("duration_ms"),
        "grid": timeline.get("grid"),
        "apex_hero_timestamp_ms": timeline.get("apex_hero_timestamp_ms"),
        "apex_timestamps_ms": timeline.get("apex_timestamps_ms"),
        "apex_indices": timeline.get("apex_indices"),
        "playback_rates": timeline.get("playback_rates"),
    }


# Check the full legacy catalog before applying any query or offset.
_MODEL_IDS = frozenset(json.loads(files(__package__).joinpath("models.json").read_text(encoding="utf-8")))


def _permitted_model(row: dict[str, Any]) -> bool:
    source = "Smithsonian 3D" if row["id"].startswith("si_") else "Poly Haven"
    return (row["id"] in _MODEL_IDS and row.get("license") == "CC0-1.0"
            and row.get("commercial_safe") is not False and row.get("source", source) == source)


def _visible_search_item(row: Any) -> bool:
    if not isinstance(row, dict) or not isinstance(row.get("id"), str):
        return False
    model = (any("model" in str(row.get(k)).lower() for k in ("vertical", "asset_type"))
             or re.match(r"^(ph_|B_|si_|tds_|A[0-9]+$)", row["id"], re.I)
             or any(re.search(r"/(cc0-)?models(?:[/?]|$)", str(row.get(k)))
                    for k in ("api_endpoint", "fetch_url", "preview_url")))
    return not model or _permitted_model(row)


def _compact_search_item(item: dict[str, Any]) -> dict[str, Any]:
    tags_en = item.get("tags_en")
    tags_zh = item.get("tags_zh")
    colors = item.get("dominant_colors")
    return {
        "id": item.get("id"),
        "asset_type": item.get("asset_type") or item.get("vertical"),
        "license": item.get("license"),
        "tier": item.get("tier"),
        "license_class": item.get("license_class"),
        "work_title": item.get("work_title") or item.get("title"),
        "style": item.get("style") or item.get("compact_style"),
        "spec": item.get("spec"),
        "tags_en": tags_en[:6] if isinstance(tags_en, list) else [],
        "tags_zh": tags_zh[:4] if isinstance(tags_zh, list) else [],
        "dominant_colors": colors[:5] if isinstance(colors, list) else [],
        "LEGAL_NOTICE": item.get("LEGAL_NOTICE"),
    }


class RefMuseClient:
    def __init__(
        self,
        base_url: str | None = None,
        api_token: str | None = None,
        timeout_sec: float = 20.0,
        max_download_bytes: int | None = None,
        max_json_bytes: int = DEFAULT_MAX_JSON_BYTES,
    ) -> None:
        self.base_url = resolve_base_url(base_url or os.environ.get("REFMUSE_BASE_URL") or DEFAULT_BASE_URL)
        raw_token = api_token if api_token is not None else os.environ.get("REFMUSE_API_TOKEN", "")
        self.api_token = raw_token.strip() if isinstance(raw_token, str) else ""
        self.timeout_sec = timeout_sec
        self.max_download_bytes = (
            resolve_max_download_bytes(max_download_bytes)
            if max_download_bytes is not None
            else resolve_max_download_bytes(os.environ.get("REFMUSE_MAX_DOWNLOAD_BYTES"))
        )
        self.max_json_bytes = int(max_json_bytes)
        self._opener = urllib.request.build_opener(_NoRedirectHandler())

    @property
    def token_configured(self) -> bool:
        return bool(self.api_token)

    def _read_bounded_bytes(self, stream, content_length_header: str | None = None) -> bytes:
        max_bytes = self.max_json_bytes
        if content_length_header:
            try:
                expected = int(content_length_header)
            except ValueError:
                expected = 0
            if expected > max_bytes:
                raise RuntimeError(
                    f"RefMuse API JSON response size ({expected} bytes) exceeds safety limit ({max_bytes} bytes)."
                )
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise RuntimeError(f"RefMuse API JSON response exceeded safety limit ({max_bytes} bytes).")
            chunks.append(chunk)
        return b"".join(chunks)

    def _request_json(
        self,
        endpoint_path: str,
        query: dict[str, Any] | None = None,
        allow_auth: bool = True,
        accept: str = "application/json",
    ) -> dict[str, Any]:
        params = {k: str(v) for k, v in (query or {}).items() if v is not None and v != ""}
        qs = urllib.parse.urlencode(params)
        url = f"{self.base_url}{endpoint_path}" + (f"?{qs}" if qs else "")
        headers = {
            "Accept": accept,
            "User-Agent": f"refmuse-cli/{VERSION}",
        }
        if allow_auth and self.api_token:
            if not is_auth_safe_base_url(self.base_url):
                raise ValueError(
                    "Refusing to send REFMUSE_API_TOKEN over insecure non-loopback http:// URL. "
                    "Use https:// or a loopback URL (127.0.0.1, localhost, [::1])."
                )
            headers["Authorization"] = f"Bearer {self.api_token}"

        media = ""
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with self._opener.open(req, timeout=self.timeout_sec) as resp:
                status = resp.status
                media = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
                raw_bytes = self._read_bounded_bytes(resp, resp.headers.get("Content-Length"))
                raw_text = raw_bytes.decode("utf-8", errors="replace")
                retry_after = resp.headers.get("Retry-After")
        except urllib.error.HTTPError as exc:
            status = exc.code
            cl = exc.headers.get("Content-Length") if exc.headers else None
            raw_bytes = self._read_bounded_bytes(exc, cl)
            raw_text = raw_bytes.decode("utf-8", errors="replace")
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
        except urllib.error.URLError as exc:
            raise RuntimeError(redact_secrets(f"Network error calling RefMuse API: {exc.reason}", self.api_token)) from exc

        parsed = None
        if raw_text.lstrip().startswith("{"):
            try:
                parsed = json.loads(raw_text)
            except json.JSONDecodeError:
                parsed = None

        return {
            "ok": 200 <= status < 300,
            "status": status,
            "retry_after": retry_after,
            "json": parsed,
            "media": media,
            "document": raw_text if accept == "text/markdown" else None,
            "text": redact_secrets(raw_text[:500], self.api_token),
        }

    def get_spec(self, format: str = "markdown") -> dict[str, Any]:
        if format not in ("markdown", "schema"):
            raise ValueError("Expected markdown or schema.")
        markdown = format == "markdown"
        path = "/spec/ai3d" if markdown else "/spec/ai3d/v1.json"
        res = self._request_json(path, allow_auth=False,
                                 accept="text/markdown" if markdown else "application/schema+json")
        doc = res["document"] if markdown else res["json"]
        if markdown:
            valid = res["media"] == "text/markdown" and doc.lstrip().startswith("# AI3D") and ".ai3d" in doc
        else:
            valid = (res["media"] in ("application/schema+json", "application/json")
                     and isinstance(doc, dict) and doc.get("$id") == "https://refmuse.com/spec/ai3d/v1.json"
                     and doc.get("$schema") == "https://json-schema.org/draft/2020-12/schema"
                     and isinstance(doc.get("oneOf"), list) and doc["oneOf"])
        if not res["ok"] or not valid:
            raise ValueError(f"Invalid AI3D {format} response (HTTP {res['status']}).")
        return {"ok": True, "format": format, "url": self.base_url + path, "pattern": "*.ai3d",
                "repository": "https://github.com/RefMuse/ai3d", format: doc}

    def catalog(self, kind: str, q: str = "", limit: int = 24, offset: int = 0) -> dict[str, Any]:
        if kind not in ("models", "animations", "demos", "prompts"):
            raise ValueError("Invalid catalog.")
        if (not isinstance(q, str) or type(limit) is not int or not 1 <= limit <= 100
                or type(offset) is not int or offset < 0):
            raise ValueError("Expected q string, limit 1-100 and offset >= 0.")
        query = {"limit": limit, "offset": offset, "q": q} if kind == "models" else {}
        res = self._request_json("/api/v1/" + kind, query=query, allow_auth=False)
        data = res["json"]
        if (not res["ok"] or res["media"] != "application/json" or not isinstance(data, dict)
                or data.get("vertical") != kind or type(data.get("total")) is not int or data["total"] < 0
                or not isinstance(data.get("items"), list)
                or not all(isinstance(row, dict) and isinstance(row.get("id"), str) for row in data["items"])):
            raise ValueError(f"Invalid {kind} response (HTTP {res['status']}).")
        rows = data["items"]
        if kind == "models" and ("has_more" in data or "next_offset" in data):
            nxt = data.get("next_offset")
            if (type(data.get("has_more")) is not bool or len(rows) > limit
                    or (data["has_more"] and (type(nxt) is not int or nxt <= offset))):
                raise ValueError("Invalid model pagination.")
            if not all(map(_permitted_model, rows)):
                raise ValueError("Incompatible upstream model page: unverified record.")
            return {"ok": True, "vertical": kind, "items": rows, "total": data["total"],
                    "limit": limit, "offset": offset, "pagination": "server",
                    "has_more": data["has_more"], "next_offset": nxt}
        if len(rows) != data["total"]:
            raise ValueError("Incomplete catalog without pagination.")
        if kind == "models":
            rows = list(filter(_permitted_model, rows))
            if len(rows) != len(_MODEL_IDS) or {row["id"] for row in rows} != _MODEL_IDS:
                raise ValueError("Incompatible upstream model catalog: verified snapshot is incomplete or duplicated.")
        extra = {}
        if kind == "prompts":
            fields = ("id", "title", "category", "model", "access", "visibility")
            rows = [{k: row[k] for k in fields if isinstance(row.get(k), str)}
                    for row in rows if row.get("access") == "free" and row.get("locked") is False
                    and not row.get("frosted")]
            extra["notice"] = "Free public metadata only. Locked content and prompt text are omitted."
        if q:
            rows = [row for row in rows if any(
                isinstance(value, str) and q.lower() in value.lower()
                for field in row.values() for value in (field if isinstance(field, list) else [field]))]
        more = offset + limit < len(rows)
        return {"ok": True, "vertical": kind, "total": len(rows), "limit": limit, "offset": offset,
                "pagination": "local", "has_more": more, "next_offset": offset + limit if more else None,
                "items": rows[offset:offset + limit], **extra}

    def search(
        self,
        q: str = "",
        vertical: str | None = None,
        limit: int = 5,
        offset: int = 0,
        style: str | None = None,
        license_class: str | None = None,
        commercial_only: bool = False,
    ) -> dict[str, Any]:
        if vertical and vertical not in VALID_VERTICALS:
            raise ValueError(f"Invalid vertical '{vertical}'. Supported: {', '.join(VALID_VERTICALS)}.")
        safe_limit = max(1, min(20, int(limit)))
        safe_offset = max(0, min(100000, int(offset)))

        res = self._request_json(
            "/api/v1/agent/search",
            query={
                "q": q or None,
                "vertical": vertical or "all",
                "limit": safe_limit,
                "offset": safe_offset if safe_offset > 0 else None,
                "style": style or None,
                "license_class": license_class or None,
                "commercial_only": "true" if commercial_only else None,
                "format": "json",
            },
        )

        if res["status"] == 429:
            return {
                "ok": False,
                "status": 429,
                "error": "rate_limited",
                "retry_after": res["retry_after"],
                "pricing_url": PRICING_URL,
            }
        if _is_pro_lock(res["status"], res["json"]):
            return _build_pro_required(res["status"], res["json"])
        if not res["ok"] or not isinstance(res["json"], dict):
            err_msg = (res["json"] or {}).get("error") if isinstance(res["json"], dict) else res["text"]
            raise RuntimeError(f"RefMuse search failed (HTTP {res['status']}): {err_msg}")

        data = res["json"]
        if res["media"] != "application/json" or not isinstance(data.get("results"), list):
            raise ValueError("Invalid search response.")
        raw_results = list(filter(_visible_search_item, data["results"]))
        items = [_compact_search_item(r) for r in raw_results[:safe_limit] if isinstance(r, dict)]
        return {
            "ok": True,
            "query": data.get("query", q),
            "vertical": data.get("vertical") or vertical or "all",
            "count": len(items),
            "has_more": bool(data.get("has_more")),
            "fallback_or": bool(data.get("fallback_or")),
            "elapsed_ms": data.get("elapsed_ms"),
            "results": items,
            "base64_included": False,
        }

    def get_detail(self, asset_id: str) -> dict[str, Any]:
        safe_id = validate_asset_id(asset_id)
        res = self._request_json(f"/api/v1/agent/inspect/{urllib.parse.quote(safe_id, safe='')}")

        if res["status"] == 429:
            return {
                "ok": False,
                "status": 429,
                "id": safe_id,
                "error": "rate_limited",
                "retry_after": res["retry_after"],
                "pricing_url": PRICING_URL,
            }
        if _is_pro_lock(res["status"], res["json"]):
            return _build_pro_required(res["status"], res["json"], id=safe_id)
        if res["status"] == 404:
            return {"ok": False, "status": 404, "id": safe_id, "error": "not_found", "message": f"Asset '{safe_id}' not found."}
        if not res["ok"] or not isinstance(res["json"], dict):
            err_msg = (res["json"] or {}).get("error") if isinstance(res["json"], dict) else res["text"]
            raise RuntimeError(f"RefMuse detail failed (HTTP {res['status']}): {err_msg}")

        d = res["json"]
        variants = ["preview"]
        if d.get("pbr_spec") or d.get("asset_type") == "pbr_material":
            variants.append("maps")
        if isinstance(d.get("media"), dict) and d["media"].get("contact_strip"):
            variants.append("contact_strip")
        if d.get("asset_type") in ("vfx_ref", "motion_ref"):
            variants.append("video")
        else:
            variants.append("master")

        out: dict[str, Any] = {
            "ok": True,
            "id": d.get("id", safe_id),
            "asset_type": d.get("asset_type"),
            "tier": d.get("tier"),
            "license_class": d.get("license_class"),
            "work_title": d.get("work_title"),
            "ip_source": d.get("ip_source"),
            "subject_type": d.get("subject_type"),
            "style": d.get("style") or d.get("compact_style"),
            "spec": d.get("spec"),
            "width": d.get("width"),
            "height": d.get("height"),
            "aspect_ratio": d.get("aspect_ratio"),
            "sha256": d.get("sha256"),
            "dominant_colors": (d.get("dominant_colors") or [])[:8],
            "tags_en": (d.get("tags_en") or [])[:12],
            "tags_zh": (d.get("tags_zh") or [])[:10],
            "ai_caption_en": d.get("ai_caption_en"),
            "LEGAL_NOTICE": d.get("LEGAL_NOTICE"),
            "usage_policy": d.get("usage_policy"),
            "normal_convention": d.get("normal_convention"),
            "pbr_spec": d.get("pbr_spec"),
            "timeline": _compact_timeline(d.get("timeline")),
            "available_variants": variants,
            "upgrade_hint": d.get("upgrade_hint"),
            "base64_included": False,
        }
        code_fields = _extract_code_fields(d.get("payload"))
        if code_fields:
            out["source_code_or_prompt"] = code_fields
        return out

    def _download_binary_to_disk(self, raw_url: str, target_path: str) -> dict[str, Any]:
        current_url = assert_allowed_download_url(raw_url, self.base_url)

        for _hop in range(3):
            req = urllib.request.Request(
                current_url,
                headers={"User-Agent": f"refmuse-cli/{VERSION}"},
                method="GET",
            )
            try:
                resp = self._opener.open(req, timeout=self.timeout_sec)
            except urllib.error.HTTPError as exc:
                if 300 <= exc.code < 400:
                    loc = exc.headers.get("Location") if exc.headers else None
                    if not loc:
                        raise RuntimeError(f"Download failed: redirect HTTP {exc.code} without Location header.") from exc
                    current_url = assert_allowed_download_url(loc, self.base_url)
                    continue
                raise RuntimeError(f"Binary download failed (HTTP {exc.code}) for {current_url}") from exc
            except urllib.error.URLError as exc:
                raise RuntimeError(redact_secrets(f"Download network error: {exc.reason}", self.api_token)) from exc

            with resp:
                content_length = resp.headers.get("Content-Length")
                if content_length:
                    try:
                        expected_len = int(content_length)
                    except ValueError:
                        expected_len = 0
                    if expected_len > self.max_download_bytes:
                        raise RuntimeError(
                            f"File size ({expected_len} bytes) exceeds safety limit ({self.max_download_bytes} bytes)."
                        )

                content_type = resp.headers.get("Content-Type") or "application/octet-stream"
                hasher = hashlib.sha256()
                total_bytes = 0
                try:
                    with open(target_path, "wb") as fp:
                        while True:
                            chunk = resp.read(65536)
                            if not chunk:
                                break
                            total_bytes += len(chunk)
                            if total_bytes > self.max_download_bytes:
                                raise RuntimeError(
                                    f"Download aborted: stream exceeded safety limit ({self.max_download_bytes} bytes)."
                                )
                            hasher.update(chunk)
                            fp.write(chunk)
                except Exception:
                    if os.path.exists(target_path):
                        try:
                            os.unlink(target_path)
                        except OSError:
                            pass
                    raise

                return {
                    "size_bytes": total_bytes,
                    "sha256": hasher.hexdigest(),
                    "content_type": content_type,
                    "source_url": current_url,
                }

        raise RuntimeError("Download failed: too many redirects.")

    def download(
        self,
        asset_id: str,
        out_dir: str,
        variant: str = "preview",
        channels: str | list[str] | None = None,
        res: str | None = None,
        usage_mode: str | None = None,
    ) -> dict[str, Any]:
        safe_id = validate_asset_id(asset_id)
        real_out_dir = prepare_safe_out_dir(out_dir)

        channels_param = (
            ",".join(str(c).strip() for c in channels if str(c).strip())
            if isinstance(channels, list)
            else (channels.strip() if isinstance(channels, str) and channels.strip() else None)
        )

        pull_res = self._request_json(
            f"/api/v1/agent/pull/{urllib.parse.quote(safe_id, safe='')}",
            query={
                "variant": variant or "preview",
                "channels": channels_param,
                "res": res or None,
                "usage_mode": usage_mode or None,
            },
        )

        if pull_res["status"] == 429:
            return {
                "ok": False,
                "status": 429,
                "id": safe_id,
                "error": "rate_limited",
                "retry_after": pull_res["retry_after"],
                "pricing_url": PRICING_URL,
            }
        if _is_pro_lock(pull_res["status"], pull_res["json"]):
            return _build_pro_required(pull_res["status"], pull_res["json"], id=safe_id, variant=variant or "preview")
        if not pull_res["ok"] or not isinstance(pull_res["json"], dict):
            err_msg = (pull_res["json"] or {}).get("error") if isinstance(pull_res["json"], dict) else pull_res["text"]
            raise RuntimeError(f"RefMuse pull failed (HTTP {pull_res['status']}): {err_msg}")

        payload = pull_res["json"]
        entries: list[tuple[str, dict[str, Any]]] = []
        raw_channels = payload.get("channels")
        if isinstance(raw_channels, dict) and raw_channels:
            for ch_name, info in raw_channels.items():
                if isinstance(info, dict) and isinstance(info.get("download_url"), str):
                    entries.append((ch_name, info))
        elif isinstance(payload.get("download_url"), str):
            entries.append(
                (
                    payload.get("variant") or variant or "preview",
                    {
                        "filename": payload.get("filename") or f"{safe_id}_{variant or 'preview'}.bin",
                        "download_url": payload["download_url"],
                        "sha256": payload.get("sha256"),
                        "width": payload.get("width"),
                        "height": payload.get("height"),
                    },
                )
            )

        if not entries:
            raise RuntimeError("RefMuse pull returned no downloadable channels.")

        saved_files = []
        for ch_name, info in entries:
            fallback_name = f"{safe_id}_{ch_name}.bin"
            safe_name, target_path = resolve_safe_target_file(real_out_dir, info.get("filename"), fallback_name)
            dl = self._download_binary_to_disk(info["download_url"], target_path)
            expected_sha = str(info.get("sha256", "")).lower() if info.get("sha256") else None
            saved_files.append(
                {
                    "channel": ch_name,
                    "path": target_path,
                    "filename": safe_name,
                    "size_bytes": dl["size_bytes"],
                    "sha256": dl["sha256"],
                    "sha256_verified": (dl["sha256"] == expected_sha) if expected_sha else None,
                    "content_type": dl["content_type"],
                    "source_url": dl["source_url"],
                    "width": info.get("width"),
                    "height": info.get("height"),
                }
            )

        return {
            "ok": True,
            "id": payload.get("id", safe_id),
            "asset_type": payload.get("asset_type"),
            "variant": payload.get("variant") or variant or "preview",
            "license_class": payload.get("license_class"),
            "LEGAL_NOTICE": payload.get("LEGAL_NOTICE"),
            "usage_policy": payload.get("usage_policy"),
            "normal_convention": payload.get("normal_convention"),
            "upgrade_hint": payload.get("upgrade_hint"),
            "saved_files": saved_files,
            "base64_included": False,
        }

    def list_verticals(self) -> dict[str, Any]:
        return {
            "ok": True,
            "base_url": self.base_url,
            "verticals": list(VERTICAL_CATALOG),
            "supported_vertical_params": list(VALID_VERTICALS),
            "plans": PLAN_LIMITS,
        }

    def health(self) -> dict[str, Any]:
        started = time.monotonic()
        site_health = self._request_json("/health", allow_auth=False)
        agent_search = self._request_json(
            "/api/v1/agent/search",
            query={"limit": 1, "format": "json"},
            allow_auth=True,
        )
        latency_ms = int(round((time.monotonic() - started) * 1000))
        return {
            "ok": bool(site_health["ok"] and agent_search["ok"]),
            "base_url": self.base_url,
            "health_status": site_health["status"],
            "agent_api_status": agent_search["status"],
            "latency_ms": latency_ms,
            "token_configured": self.token_configured,
            "docs_url": DOCS_URL,
            "pricing_url": PRICING_URL,
        }

    def build_sceneir_blueprint(self, options: dict[str, Any] | None = None) -> dict[str, Any]:
        return build_sceneir_blueprint(options)
