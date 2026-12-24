"""Low-token compact text and JSON formatters for RefMuse CLI."""

from __future__ import annotations

import json
from typing import Any


def to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def format_pro_required(data: dict[str, Any]) -> str:
    lines = [
        f"[PRO REQUIRED] {data.get('error', 'plan_restricted')} (HTTP {data.get('status', 403)})",
        f"Hint: {data.get('upgrade_hint', '')}",
        f"Pricing: {data.get('pricing_url', 'https://refmuse.com/pricing')}",
    ]
    if data.get("LEGAL_NOTICE"):
        lines.append(f"Notice: {data['LEGAL_NOTICE']}")
    return "\n".join(lines)


def format_search(data: dict[str, Any], lang: str = "auto") -> str:
    if data.get("pro_required"):
        return format_pro_required(data)
    if not data.get("ok"):
        return f"[ERROR] {data.get('error', 'search_failed')}: {data.get('message', '')}"

    results = data.get("results") or []
    header = (
        f"RefMuse search | vertical={data.get('vertical')} | count={data.get('count')} "
        f"| has_more={data.get('has_more')} | {data.get('elapsed_ms', 0)}ms"
    )
    lines = [header]
    if not results:
        lines.append("  (no results)")
        return "\n".join(lines)

    for idx, item in enumerate(results, start=1):
        tags = item.get("tags_zh") if lang == "zh" else item.get("tags_en")
        if not tags:
            tags = item.get("tags_en") or item.get("tags_zh") or []
        tag_str = ", ".join(tags[:4])
        lines.append(
            f"  {idx}. {item.get('id')} [{item.get('asset_type')}|{item.get('tier')}|{item.get('license_class')}] "
            f"{item.get('spec') or ''} | {item.get('work_title')}"
        )
        if tag_str:
            lines.append(f"     tags: {tag_str}")
    return "\n".join(lines)


def format_detail(data: dict[str, Any]) -> str:
    if data.get("pro_required"):
        return format_pro_required(data)
    if not data.get("ok"):
        return f"[ERROR] {data.get('error', 'detail_failed')}: {data.get('message', '')}"

    lines = [
        f"ID: {data.get('id')} ({data.get('asset_type')}, tier={data.get('tier')}, license={data.get('license_class')})",
        f"Title: {data.get('work_title')}",
        f"Spec: {data.get('spec')} | Style: {data.get('style')}",
    ]
    if data.get("dominant_colors"):
        lines.append(f"Colors: {', '.join(data['dominant_colors'])}")
    if data.get("tags_en"):
        lines.append(f"Tags(EN): {', '.join(data['tags_en'][:8])}")
    if data.get("pbr_spec"):
        p = data["pbr_spec"]
        lines.append(
            f"PBR: max_res={p.get('max_res')} normal={p.get('normal_convention') or p.get('normal_space')} "
            f"channels={','.join(p.get('channels') or [])}"
        )
    if data.get("timeline"):
        t = data["timeline"]
        lines.append(
            f"Timeline: {t.get('fps')}fps {t.get('frame_count')}f {t.get('duration_ms')}ms grid={t.get('grid')}"
        )
    if data.get("source_code_or_prompt"):
        keys = ", ".join(data["source_code_or_prompt"].keys())
        lines.append(f"Code/Prompt fields: {keys} (use --json for full source)")
    if data.get("available_variants"):
        lines.append(f"Variants: {', '.join(data['available_variants'])}")
    if data.get("LEGAL_NOTICE"):
        lines.append(f"License Notice: {data['LEGAL_NOTICE']}")
    return "\n".join(lines)


def format_download(data: dict[str, Any]) -> str:
    if data.get("pro_required"):
        return format_pro_required(data)
    if not data.get("ok"):
        return f"[ERROR] {data.get('error', 'download_failed')}: {data.get('message', '')}"

    lines = [
        f"Downloaded {data.get('id')} ({data.get('variant')}, license={data.get('license_class')}):"
    ]
    for f in data.get("saved_files") or []:
        lines.append(
            f"  - [{f.get('channel')}] {f.get('path')} "
            f"({f.get('size_bytes')} bytes, sha256={str(f.get('sha256', ''))[:16]}..., verified={f.get('sha256_verified')})"
        )
    if data.get("LEGAL_NOTICE"):
        lines.append(f"Notice: {data['LEGAL_NOTICE']}")
    return "\n".join(lines)


def format_verticals(data: dict[str, Any]) -> str:
    plans = data.get("plans") or {}
    cat = plans.get("catalog_summary") or {}
    lines = [
        f"RefMuse Catalog ({cat.get('curated_stills')} stills, {cat.get('pbr_materials')} PBR materials)",
        "Verticals:",
    ]
    for v in data.get("verticals") or []:
        lines.append(f"  - {v['vertical']}: {v['label']} — {v['description']}")
    lines.append(
        "Plans: Free anonymous/account (300 searches/day, 20 inspects/day) | "
        f"Pro {plans.get('pro', {}).get('price_usd_monthly', '$6.90/mo')} (5000 searches/day, 2K/4K PBR maps) -> https://refmuse.com/pricing"
    )
    return "\n".join(lines)


def format_health(data: dict[str, Any]) -> str:
    status = "OK" if data.get("ok") else "DEGRADED"
    return (
        f"RefMuse API [{status}] | base={data.get('base_url')} | "
        f"health={data.get('health_status')} | agent_api={data.get('agent_api_status')} | "
        f"latency={data.get('latency_ms')}ms | token_configured={data.get('token_configured')}"
    )
