"""Offline fixture by default. Pass --live to use public GET requests."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LIVE = "--live" in sys.argv
IDS = json.loads((ROOT / "packages/refmuse-mcp/src/models.json").read_text(encoding="utf8"))
assert IDS == json.loads((ROOT / "packages/refmuse-cli/src/refmuse_cli/models.json").read_text(encoding="utf8"))
assert len(IDS) == len(set(IDS)) == 575


def model(key):
    return dict(id=key, license="CC0-1.0", commercial_safe=True, vertical="models")

SCHEMA = "https://refmuse.com/spec/ai3d/v1.json"
ENGINES = {"ue5", "unity", "godot4", "threejs", "blender", "mcp"}


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        kind = url.path.split("/")[-1]
        args = {k: v[0] for k, v in parse_qs(url.query).items()}
        media = "application/json"
        if self.headers.get("Authorization"):
            return self.send_error(403)
        if kind == "ai3d" and self.headers.get("Accept") == "text/markdown":
            media = "text/markdown"
            body = "# AI3D 1.0 *.ai3d"
        elif kind == "v1.json":
            media = "application/schema+json"
            body = {"$id": SCHEMA, "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "oneOf": [{"type": "object"}]}
        elif kind == "search":
            assert args == dict(vertical="all", q="stone", limit="20", format="json")
            body = {"results": [model("unknown"), model(IDS[0]), dict(model(IDS[1]), license="unknown"),
                                dict(id="example", asset_type="game_art"), dict(id="ph_unknown")]}
        elif kind == "models":
            if args.get("q") == "error":
                return self.send_error(429)
            if args.get("q") == "wrong":
                media = "text/html"
            total = 7 if args.get("q") == "stone" else len(IDS)
            start = int(args["offset"])
            end = start + int(args["limit"])
            body = dict(vertical=kind, total=total, items=[model(key) for key in IDS[start:end]],
                        has_more=end < total, next_offset=end if end < total else None)
            if args.get("q") == "unknown":
                body["items"][0] = model("unknown")
            if args.get("q") in ("legacy", "incomplete", "duplicate", "mismatch"):
                rows = [model("unknown")] + [model(key) for key in IDS]
                rows[1]["title"] = rows[0]["title"] = "legacy"
                if args["q"] == "incomplete":
                    rows.pop()
                if args["q"] == "duplicate":
                    rows.append(rows[2])
                if args["q"] == "mismatch":
                    rows[1]["license"] = "unknown"
                body = dict(vertical=kind, total=len(rows), items=rows)
        else:
            rows = [{"id": "public", "exports": {k: "/" + k for k in ENGINES}}]
            if kind == "prompts":
                rows = [dict(id="public", access="free", locked=False, prompt="excluded", payload="excluded"),
                        dict(id="excluded", access="free", locked=True), dict(id="excluded", access="paid", locked=False)]
            body = dict(vertical=kind, total=len(rows), items=rows)
        self.send_response(200)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.end_headers()
        self.wfile.write((body if isinstance(body, str) else json.dumps(body)).encode())


def run(command, stdin=None):
    proc = subprocess.run(command, cwd=ROOT, env=env, input=stdin, capture_output=True,
                          encoding="utf8", timeout=45)
    assert proc.returncode in (0, 1), proc.stderr
    return proc.stdout


def call(client, cmd_name, **args):
    if client == "cli":
        cmd = [sys.executable, "-m", "refmuse_cli", cmd_name, "--json"]
        for key, value in args.items():
            flag = "--" + key.replace("_", "-")
            if cmd_name == "search" and key == "q":
                cmd.append(str(value))
            elif isinstance(value, bool):
                if value:
                    cmd.append(flag)
            elif isinstance(value, list):
                cmd.extend([flag, ",".join(str(x) for x in value)])
            else:
                cmd.extend([flag, str(value)])
        return json.loads(run(cmd))
    tool = {
        "search": "refmuse_search",
        "ai3d-spec": "refmuse_get_ai3d_spec",
        "build-sceneir-blueprint": "build_sceneir_blueprint",
    }.get(cmd_name, "refmuse_list_" + cmd_name)
    messages = [dict(id=1, method="initialize", params={"protocolVersion": "2025-03-26"}),
                dict(method="notifications/initialized"), dict(id=2, method="tools/list"),
                dict(id=3, method="tools/call", params={"name": tool, "arguments": args})]
    stdin = "".join(json.dumps(dict(jsonrpc="2.0", **msg)) + "\n" for msg in messages)
    output = run(["node", "packages/refmuse-mcp/bin/refmuse-mcp.mjs"], stdin)
    results = {r["id"]: r["result"] for r in map(json.loads, output.splitlines())}
    assert results[1]["protocolVersion"] == "2025-03-26"
    names = {t["name"] for t in results[2]["tools"]}
    assert len(names) == 11 and tool in names
    result = results[3]["structuredContent"]
    assert results[3]["isError"] != result["ok"]
    return result

def check(client):
    def get(cmd_name, **args):
        result = call(client, cmd_name, **args)
        assert result["ok"], result
        return result

    results = get("search", q="stone", limit=20)["results"]
    assert results and all(r["id"] in IDS for r in results if r.get("asset_type") == "models")
    if not LIVE:
        assert [r["id"] for r in results] == [IDS[0], "example"]
    page = get("models", limit=24, offset=0)
    total = page["total"]
    assert total == len(IDS)
    assert page["next_offset"] == 24 and page["has_more"] and len(page["items"]) == 24
    second = get("models", offset=page["next_offset"])
    assert len(second["items"]) == 24 and second["total"] == total
    assert len({r["id"] for r in page["items"] + second["items"]}) == 48
    last = get("models", offset=(total - 1) // 24 * 24)
    assert len(last["items"]) == (total - 1) % 24 + 1 and not last["has_more"] and last["next_offset"] is None
    filtered = get("models", q="stone")
    assert 0 < filtered["total"] < total
    for group in (page, second, last, filtered):
        assert all(r["id"] in IDS and r["license"] == "CC0-1.0" for r in group["items"])
    if not LIVE:
        assert page["pagination"] == "server" and filtered["total"] == 7
        legacy = get("models", q="legacy")
        assert legacy["total"] == 1 and legacy["items"][0]["id"] == IDS[0]
        for q in ("unknown", "incomplete", "duplicate", "mismatch"):
            assert "Incompatible upstream" in call(client, "models", q=q)["error"]
        for args in (dict(limit=0), dict(q="wrong"), dict(q="error")):
            assert not call(client, "models", **args)["ok"]
    animations = get("animations")
    assert animations["items"] and all(ENGINES <= set(r["exports"]) for r in animations["items"])
    demos = get("demos")
    assert demos["items"]
    prompts = get("prompts")
    assert prompts["items"] and "Locked" in prompts["notice"]
    assert all(set(r) <= {"id", "title", "category", "visibility", "model", "access"}
               and r["access"] == "free" for r in prompts["items"])
    if not LIVE:
        assert prompts["items"] == [{"id": "public", "access": "free"}]
    assert ".ai3d" in get("ai3d-spec")["markdown"]
    schema = get("ai3d-spec", format="schema")["schema"]
    assert schema["$id"] == SCHEMA
    bp = get(
        "build-sceneir-blueprint",
        genre="souls",
        kit_slug="dark-fantasy-stone-cliffs",
        model_slugs=["ph_namaqualand_cliff_01", "ph_boulder_01"],
        material_slugs=["wet_layered_dark_slate_cliff", "dry_stacked_mountain_granite_ashlar"],
        weather="rain",
        target_engine="ue58",
    )
    assert (
        bp["guardrails"]["passed"] == 16
        and bp["target_engine"] == "ue58"
        and bp["weather"] == "rain"
        and "--target ue58" in bp["cli_commands"][1]
        and bp["asset_licenses"]["summary_license"] == "MIXED"
    )
    bp_off = get("build-sceneir-blueprint", offline=True, weather="dusk", target_engine="usd")
    assert bp_off["offline"] and bp_off["asset_licenses"]["summary_license"] == "CC0-1.0"
    return dict(calls=11 if LIVE else 19, total=total, pagination=page["pagination"],
                search_models=sum(r.get("asset_type") == "models" for r in results),
                pages=[len(r["items"]) for r in (page, second, last)], stone=filtered["total"],
                animations=animations["total"], engines=sorted(ENGINES), demos=demos["total"],
                prompts=prompts["total"], schema=schema["$id"], branches=len(schema["oneOf"]))


if __name__ == "__main__":
    if not LIVE:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    env = dict(os.environ, PYTHONPATH=str(ROOT / "packages/refmuse-cli/src"), REFMUSE_API_TOKEN="",
               REFMUSE_BASE_URL="https://refmuse.com" if LIVE else "http://%s:%s" % server.server_address)
    print(json.dumps({client: check(client) for client in ("cli", "mcp")}, indent=2))

