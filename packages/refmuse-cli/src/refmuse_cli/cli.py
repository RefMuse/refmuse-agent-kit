"""Command-line interface for `refmuse`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from .client import RefMuseClient, VALID_VERTICALS, VERSION
from .sceneir_blueprint import SceneIrGuardError
from .formatting import (
    format_detail,
    format_download,
    format_health,
    format_search,
    format_verticals,
    to_json,
)
from .security import redact_secrets


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="refmuse",
        description="RefMuse public game art, PBR material, animation, and VFX/shader CLI (zero dependencies, zero Base64).",
    )
    parser.add_argument("--version", action="version", version=f"refmuse-cli {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="Search RefMuse public assets")
    p_search.add_argument("query", nargs="?", default="", help="Search keywords (optional)")
    p_search.add_argument("--vertical", choices=VALID_VERTICALS, default=None, help="Vertical filter")
    p_search.add_argument("--limit", type=int, default=5, help="Max results (1-20, default 5)")
    p_search.add_argument("--offset", type=int, default=0, help="Pagination offset")
    p_search.add_argument("--style", default=None, help="Optional style filter")
    p_search.add_argument(
        "--license",
        dest="license_class",
        choices=("editorial_ref_only", "refmuse_owned", "cc0", "ccby"),
        default=None,
        help="Optional license filter",
    )
    p_search.add_argument("--commercial-only", action="store_true", help="Only return commercially usable assets")
    p_search.add_argument("--lang", choices=("auto", "en", "zh"), default="auto", help="Preferred tag language for text output")
    p_search.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output")

    p_detail = sub.add_parser("detail", help="Inspect full metadata and available shader/prompt code for an asset ID")
    p_detail.add_argument("id", help="Asset ID (e.g. ast_ga_..., ast_pbr_..., ast_vfx_...)")
    p_detail.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output")

    p_dl = sub.add_parser("download", help="Safely download permitted asset files to disk (never Base64)")
    p_dl.add_argument("id", help="Asset ID")
    p_dl.add_argument("--out", required=True, help="Destination local directory (no '..' or symlinks)")
    p_dl.add_argument(
        "--variant",
        choices=("preview", "maps", "master", "contact_strip", "video"),
        default="preview",
        help="Variant to download (default: preview)",
    )
    p_dl.add_argument("--channels", default=None, help="CSV PBR channels (e.g. albedo,normal,roughness,ao,height)")
    p_dl.add_argument("--res", choices=("1k", "2k", "4k"), default=None, help="PBR texture resolution")
    p_dl.add_argument(
        "--usage-mode",
        choices=("reference_only", "production_asset"),
        default=None,
        help="Optional usage mode matching asset policy",
    )
    p_dl.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output")

    p_vert = sub.add_parser("verticals", help="List supported verticals, catalog stats, and Free vs. Pro limits")
    p_vert.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output")

    p_health = sub.add_parser("health", help="Check RefMuse public API health and latency")
    p_health.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output")

    for kind in ("models", "animations", "demos", "prompts"):
        catalog = sub.add_parser(kind, help=f"List public {kind} metadata")
        catalog.add_argument("--q", default="")
        catalog.add_argument("--limit", type=int, default=24)
        catalog.add_argument("--offset", type=int, default=0)
        catalog.add_argument("--json", dest="as_json", action="store_true")
    spec = sub.add_parser("ai3d-spec", help="Read *.ai3d Markdown or JSON Schema")
    spec.add_argument("--format", choices=("markdown", "schema"), default="markdown")
    spec.add_argument("--json", dest="as_json", action="store_true", help="Include discovery metadata")

    for bp_cmd in ("build-sceneir-blueprint", "build_sceneir_blueprint"):
        bp = sub.add_parser(
            bp_cmd,
            help="Build and validate a 16/16-guardrail SceneIR JSON blueprint for aimap pack-scene & compile",
        )
        bp.add_argument("--genre", default=None, help="Scene genre preset (courtyard, souls, sekiro, xianxia, dungeon, scifi)")
        bp.add_argument("--kit-slug", dest="kit_slug", default=None, help="RefMuse Game-Dev Arsenal Kit slug")
        bp.add_argument("--model-slugs", dest="model_slugs", default=None, help="Comma-separated Clean-120 CC0 model slugs")
        bp.add_argument("--material-slugs", dest="material_slugs", default=None, help="Comma-separated 5-channel PBR .ai2d material slugs")
        bp.add_argument(
            "--target-engine",
            dest="target_engine",
            default=None,
            help="Target compiler backend (ue58, usd-blender, usd, both)",
        )
        bp.add_argument("--offline", action="store_true", help="Emit verified local CC0 relative fixtures")
        bp.add_argument("--name", default=None, help="Optional explicit scene identifier")
        bp.add_argument("--root", default=None, help="Optional relative asset root directory")
        bp.add_argument(
            "--weather",
            default=None,
            help="Comma-separated ENV1 weather presets (morning,afternoon,rain,dusk)",
        )
        bp.add_argument("--spec-file", default=None, help="Optional JSON file with custom SceneIR overrides")
        bp.add_argument("--out-dir", default=None, help="Optional safe destination directory to write <name>.ir.json")
        bp.add_argument("--filename", default=None, help="Optional output filename inside --out-dir")
        bp.add_argument("--json", dest="as_json", action="store_true", help="Emit full JSON blueprint envelope")
    return parser


def main(argv: Sequence[str] | None = None, client: RefMuseClient | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    active_client = client or RefMuseClient()

    try:
        if args.command in ("models", "animations", "demos", "prompts"):
            result = active_client.catalog(args.command, args.q, args.limit, args.offset)
            rendered = to_json(result)
        elif args.command == "ai3d-spec":
            result = active_client.get_spec(args.format)
            rendered = to_json(result) if args.as_json else (
                result["markdown"] if args.format == "markdown" else to_json(result["schema"]))
        elif args.command == "search":
            result = active_client.search(
                q=args.query,
                vertical=args.vertical,
                limit=args.limit,
                offset=args.offset,
                style=args.style,
                license_class=args.license_class,
                commercial_only=args.commercial_only,
            )
            rendered = to_json(result) if args.as_json else format_search(result, lang=args.lang)
        elif args.command == "detail":
            result = active_client.get_detail(args.id)
            rendered = to_json(result) if args.as_json else format_detail(result)
        elif args.command == "download":
            result = active_client.download(
                asset_id=args.id,
                out_dir=args.out,
                variant=args.variant,
                channels=args.channels,
                res=args.res,
                usage_mode=args.usage_mode,
            )
            rendered = to_json(result) if args.as_json else format_download(result)
        elif args.command == "verticals":
            result = active_client.list_verticals()
            rendered = to_json(result) if args.as_json else format_verticals(result)
        elif args.command == "health":
            result = active_client.health()
            rendered = to_json(result) if args.as_json else format_health(result)
        elif args.command in ("build-sceneir-blueprint", "build_sceneir_blueprint"):
            bp_opts: dict[str, object] = {}
            if args.spec_file:
                bp_opts.update(json.loads(Path(args.spec_file).read_text(encoding="utf-8-sig")))
            if args.genre is not None:
                bp_opts["genre"] = args.genre
            if args.kit_slug is not None:
                bp_opts["kit_slug"] = args.kit_slug
            if args.model_slugs is not None:
                bp_opts["model_slugs"] = args.model_slugs
            if args.material_slugs is not None:
                bp_opts["material_slugs"] = args.material_slugs
            if args.target_engine is not None:
                bp_opts["target_engine"] = args.target_engine
            if args.offline:
                bp_opts["offline"] = True
            if args.name is not None:
                bp_opts["name"] = args.name
            if args.root is not None:
                bp_opts["root"] = args.root
            if args.weather is not None:
                bp_opts["weather"] = args.weather
            if args.out_dir is not None:
                bp_opts["out_dir"] = args.out_dir
            if args.filename is not None:
                bp_opts["filename"] = args.filename
            result = active_client.build_sceneir_blueprint(bp_opts)
            rendered = to_json(result) if args.as_json else to_json(result["scene_ir_json"])
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except SceneIrGuardError as exc:
        err_obj = {"ok": False, "error": exc.code, "code": exc.code, "fix": exc.fix}
        if getattr(args, "as_json", False):
            print(to_json(err_obj))
        else:
            print(to_json(err_obj), file=sys.stderr)
        return 2
    except Exception as exc:
        safe_msg = redact_secrets(str(exc), active_client.api_token)
        if getattr(args, "as_json", False):
            print(to_json({"ok": False, "error": safe_msg}))
        else:
            print(f"[ERROR] {safe_msg}", file=sys.stderr)
        return 1

    print(rendered)
    if result.get("pro_required"):
        return 2
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
