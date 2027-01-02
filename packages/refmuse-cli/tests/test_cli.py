"""Unit tests for refmuse-cli (stdlib unittest, local HTTP mock, security guards)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from refmuse_cli.cli import main
from refmuse_cli.client import RefMuseClient
from refmuse_cli.security import (
    DEFAULT_MAX_JSON_BYTES,
    assert_allowed_download_url,
    is_auth_safe_base_url,
    prepare_safe_out_dir,
    redact_secrets,
    resolve_safe_target_file,
    sanitize_filename,
)

CLI_PKG_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_BYTES = b"RefMuse Python CLI synthetic preview bytes"
SAMPLE_SHA256 = hashlib.sha256(SAMPLE_BYTES).hexdigest()
TEST_TOKEN = __import__("uuid").uuid4().hex


def _create_dir_link(link_path: Path, target_path: Path) -> None:
    try:
        os.symlink(target_path, link_path, target_is_directory=True)
    except OSError:
        if os.name == "nt":
            proc = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError("Failed to create NTFS junction for security test")
        else:
            raise


class _MockHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):  # noqa: A002
        return

    def _send_json(self, status: int, data: dict) -> None:
        raw = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        origin = f"http://127.0.0.1:{self.server.server_port}"

        if parsed.path == "/health":
            self._send_json(200, {"ok": True, "categories": ["test"]})
            return

        if parsed.path == "/api/v1/agent/inspect/ast_oversized_chunked":
            # Chunked HTTP/1.1 transfer with NO Content-Length header exceeding 4 MiB.
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()

            def write_chunk(data: bytes) -> None:
                self.wfile.write(f"{len(data):x}\r\n".encode("ascii") + data + b"\r\n")

            try:
                write_chunk(b'{"id":"ast_oversized_chunked","blob":"')
                block = b"A" * (256 * 1024)
                chunks_needed = (DEFAULT_MAX_JSON_BYTES + 512 * 1024) // len(block) + 1
                for _ in range(chunks_needed):
                    write_chunk(block)
                write_chunk(b'"}')
                self.wfile.write(b"0\r\n\r\n")
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            return

        if parsed.path == "/api/v1/agent/search":
            vertical = qs.get("vertical", ["all"])[0]
            self._send_json(
                200,
                {
                    "query": qs.get("q", [""])[0],
                    "vertical": vertical,
                    "count": 1,
                    "has_more": False,
                    "fallback_or": False,
                    "elapsed_ms": 3,
                    "results": [
                        {
                            "id": "ast_pbr_test001",
                            "asset_type": "pbr_material" if vertical == "all" else vertical,
                            "tier": "pro",
                            "license_class": "refmuse_owned",
                            "work_title": "Mossy Basalt Wall",
                            "style": "photoreal_pbr",
                            "spec": "2048x2048",
                            "tags_en": ["stone", "moss", "pbr"],
                            "tags_zh": ["苔藓石墙"],
                            "dominant_colors": ["#334422"],
                            "LEGAL_NOTICE": "RefMuse owned. Cleared for game production.",
                        }
                    ],
                },
            )
            return

        if parsed.path == "/api/v1/agent/inspect/ast_pbr_test001":
            self._send_json(
                200,
                {
                    "id": "ast_pbr_test001",
                    "asset_type": "pbr_material",
                    "tier": "pro",
                    "license_class": "refmuse_owned",
                    "work_title": "Mossy Basalt Wall",
                    "style": "photoreal_pbr",
                    "spec": "2048x2048",
                    "dominant_colors": ["#334422"],
                    "tags_en": ["stone", "moss"],
                    "tags_zh": ["苔藓石墙"],
                    "LEGAL_NOTICE": "RefMuse owned. Cleared for game production.",
                    "usage_policy": {"mode": "production_asset", "allow_commercial_bundle": True},
                    "normal_convention": "OpenGL (+Y)",
                    "pbr_spec": {
                        "max_res": "2k",
                        "normal_space": "OpenGL (+Y)",
                        "channels": ["albedo", "normal", "roughness", "ao", "height"],
                    },
                },
            )
            return

        if parsed.path == "/api/v1/agent/pull/ast_pbr_test001":
            variant = qs.get("variant", ["preview"])[0]
            if variant == "maps":
                self._send_json(
                    403,
                    {
                        "error": "plan_restricted",
                        "LEGAL_NOTICE": "RefMuse owned. Cleared for game production.",
                        "upgrade_hint": "Pro includes higher resolution files and additional channels.",
                    },
                )
                return
            self._send_json(
                200,
                {
                    "id": "ast_pbr_test001",
                    "asset_type": "pbr_material",
                    "variant": "preview",
                    "license_class": "refmuse_owned",
                    "LEGAL_NOTICE": "RefMuse owned. Cleared for game production.",
                    "usage_policy": {"mode": "production_asset", "allow_commercial_bundle": True},
                    "base64_included": False,
                    "channels": {
                        "preview": {
                            "filename": "ast_pbr_test001_preview.jpg",
                            "download_url": f"{origin}/api/v1/agent/files/ok",
                            "sha256": SAMPLE_SHA256,
                            "size_bytes": len(SAMPLE_BYTES),
                            "width": 1036,
                            "height": 512,
                        }
                    },
                },
            )
            return

        if parsed.path == "/api/v1/agent/pull/ast_ssrf_bad":
            self._send_json(
                200,
                {
                    "id": "ast_ssrf_bad",
                    "variant": "preview",
                    "channels": {
                        "preview": {
                            "filename": "bad.jpg",
                            "download_url": "https://evil.example.invalid/file.jpg",
                            "sha256": SAMPLE_SHA256,
                        }
                    },
                },
            )
            return

        if parsed.path == "/api/v1/agent/pull/ast_redir_bad":
            self._send_json(
                200,
                {
                    "id": "ast_redir_bad",
                    "variant": "preview",
                    "channels": {
                        "preview": {
                            "filename": "redir.jpg",
                            "download_url": f"{origin}/api/v1/agent/files/redir_bad",
                            "sha256": SAMPLE_SHA256,
                        }
                    },
                },
            )
            return

        if parsed.path == "/api/v1/agent/files/ok":
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(SAMPLE_BYTES)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(SAMPLE_BYTES)
            return

        if parsed.path == "/api/v1/agent/files/redir_bad":
            self.send_response(302)
            self.send_header("Location", "https://evil.example.invalid/steal.jpg")
            self.send_header("Connection", "close")
            self.end_headers()
            return

        self._send_json(404, {"error": "not_found"})


class SecurityTests(unittest.TestCase):
    def test_traversal_drive_relative_and_reserved_device_guards(self) -> None:
        for bad_dir in ("../outside", "C:foo", "D:nested/bar", "out/NUL", "out/CON.txt", "out/COM1/sub"):
            with self.assertRaises(ValueError, msg=f"Expected ValueError for out_dir={bad_dir}"):
                prepare_safe_out_dir(bad_dir)

        for bad_name in ("../evil.png", "dir/evil.png", "C:evil.png", "CON", "PRN", "AUX", "NUL.txt", "LPT9.jpg"):
            with self.assertRaises(ValueError, msg=f"Expected ValueError for filename={bad_name}"):
                sanitize_filename(bad_name)

        self.assertEqual(sanitize_filename("good-file_01.jpg"), "good-file_01.jpg")

    def test_symlink_junction_ancestor_and_dangling_target_guards(self) -> None:
        with tempfile.TemporaryDirectory(prefix="refmuse-cli-sec-") as tmp:
            tmp_path = Path(tmp)
            outside_dir = tmp_path / "outside_dir"
            outside_sub = outside_dir / "existing_sub"
            outside_sub.mkdir(parents=True)
            controlled = tmp_path / "controlled_out"
            controlled.mkdir()

            junc = controlled / "junc"
            _create_dir_link(junc, outside_dir)

            # Direct junction leaf
            with self.assertRaises(ValueError):
                prepare_safe_out_dir(str(junc))
            # Ancestor-chain junction -> existing real subdirectory
            with self.assertRaises(ValueError):
                prepare_safe_out_dir(str(junc / "existing_sub"))
            # Ancestor-chain junction -> non-existent subdirectory
            with self.assertRaises(ValueError):
                prepare_safe_out_dir(str(junc / "new_sub"))

            # Dangling link at target filename path
            vanished = tmp_path / "vanished_target"
            vanished.mkdir()
            dangling = controlled / "dangling_preview.jpg"
            _create_dir_link(dangling, vanished)
            vanished.rmdir()
            self.assertFalse(os.path.exists(dangling))
            with self.assertRaises(ValueError):
                resolve_safe_target_file(str(controlled), "dangling_preview.jpg")

    def test_ssrf_auth_http_safety_and_redaction(self) -> None:
        self.assertEqual(
            assert_allowed_download_url("https://refmuse.com/api/v1/agent/files/tok"),
            "https://refmuse.com/api/v1/agent/files/tok",
        )
        with self.assertRaises(ValueError):
            assert_allowed_download_url("http://refmuse.com/api/v1/agent/files/tok")
        with self.assertRaises(ValueError):
            assert_allowed_download_url("https://127.0.0.1/secret")

        self.assertTrue(is_auth_safe_base_url("https://refmuse.com"))
        self.assertTrue(is_auth_safe_base_url("http://127.0.0.1:8080"))
        self.assertTrue(is_auth_safe_base_url("http://localhost:8080"))
        self.assertTrue(is_auth_safe_base_url("http://[::1]:8080"))
        self.assertFalse(is_auth_safe_base_url("http://refmuse.com"))
        self.assertFalse(is_auth_safe_base_url("http://198.51.100.10:8080"))

        insecure_client = RefMuseClient(base_url="http://example.com", api_token=TEST_TOKEN)
        with self.assertRaises(ValueError):
            insecure_client.search("test")

        redacted = redact_secrets(f"Authorization: Bearer {TEST_TOKEN} raw={TEST_TOKEN}", TEST_TOKEN)
        self.assertNotIn(TEST_TOKEN, redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_package_license_bundled(self) -> None:
        lic = (CLI_PKG_ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", lic)
        self.assertIn("Copyright (c) 2026 RefMuse", lic)
        pyproject = (CLI_PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('license = { file = "LICENSE" }', pyproject)


class CliIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        cls.base_url = f"http://127.0.0.1:{cls.httpd.server_port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _run_cli(self, argv: list[str], token: str = "") -> tuple[int, str, str]:
        client = RefMuseClient(base_url=self.base_url, api_token=token)
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv, client=client)
        return code, out.getvalue(), err.getvalue()

    def test_health_and_token_redaction(self) -> None:
        code, stdout, _ = self._run_cli(["health", "--json"], token=TEST_TOKEN)
        self.assertEqual(code, 0)
        self.assertNotIn(TEST_TOKEN, stdout)
        data = json.loads(stdout)
        self.assertTrue(data["ok"])
        self.assertTrue(data["token_configured"])

    def test_oversized_chunked_json_aborted_at_4mib(self) -> None:
        client = RefMuseClient(base_url=self.base_url)
        with self.assertRaises(RuntimeError) as ctx:
            client.get_detail("ast_oversized_chunked")
        self.assertIn("safety limit", str(ctx.exception).lower())

    def test_search_detail_and_verticals(self) -> None:
        code, stdout, _ = self._run_cli(["search", "moss", "--vertical", "pbr_material", "--limit", "2", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(stdout)
        self.assertEqual(data["count"], 1)
        self.assertFalse(data["base64_included"])

        code_d, stdout_d, _ = self._run_cli(["detail", "ast_pbr_test001", "--json"])
        self.assertEqual(code_d, 0)
        detail = json.loads(stdout_d)
        self.assertEqual(detail["normal_convention"], "OpenGL (+Y)")

        code_v, stdout_v, _ = self._run_cli(["verticals", "--json"])
        self.assertEqual(code_v, 0)
        verts = json.loads(stdout_v)
        self.assertIn("pbr_material", verts["supported_vertical_params"])

    def test_download_pro_required_and_ssrf_block(self) -> None:
        with tempfile.TemporaryDirectory(prefix="refmuse-cli-dl-") as tmp:
            code, stdout, _ = self._run_cli(["download", "ast_pbr_test001", "--out", tmp, "--json"])
            self.assertEqual(code, 0)
            self.assertNotIn("base64,", stdout)
            dl = json.loads(stdout)
            self.assertTrue(dl["ok"])
            f = dl["saved_files"][0]
            self.assertEqual(f["size_bytes"], len(SAMPLE_BYTES))
            self.assertEqual(f["sha256"], SAMPLE_SHA256)
            self.assertTrue(f["sha256_verified"])
            self.assertTrue(Path(f["path"]).is_file())

            code_pro, stdout_pro, _ = self._run_cli(
                ["download", "ast_pbr_test001", "--out", tmp, "--variant", "maps", "--res", "2k", "--json"]
            )
            self.assertEqual(code_pro, 2)
            pro_data = json.loads(stdout_pro)
            self.assertTrue(pro_data["pro_required"])
            self.assertEqual(pro_data["pricing_url"], "https://refmuse.com/pricing")

            code_ssrf, stdout_ssrf, _ = self._run_cli(["download", "ast_ssrf_bad", "--out", tmp, "--json"])
            self.assertEqual(code_ssrf, 1)
            self.assertIn("SSRF", stdout_ssrf)

            code_redir, stdout_redir, _ = self._run_cli(["download", "ast_redir_bad", "--out", tmp, "--json"])
            self.assertEqual(code_redir, 1)
            self.assertIn("SSRF", stdout_redir)

    def test_resolve_safe_target_file_rejects_traversal(self) -> None:
        with tempfile.TemporaryDirectory(prefix="refmuse-cli-path-") as tmp:
            with self.assertRaises(ValueError):
                resolve_safe_target_file(tmp, "../escape.png")

    def test_build_sceneir_blueprint_cli_and_guardrails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="refmuse-cli-sceneir-") as tmp:
            code, stdout, _ = self._run_cli(
                [
                    "build-sceneir-blueprint",
                    "--name",
                    "Courtyard_CLI",
                    "--weather",
                    "afternoon,rain,morning,dusk",
                    "--out-dir",
                    tmp,
                    "--json",
                ]
            )
            self.assertEqual(code, 0)
            res = json.loads(stdout)
            self.assertTrue(res["ok"])
            self.assertEqual(res["guardrails"]["passed"], 16)
            self.assertEqual(len(res["env1_blocks"]), 4)
            self.assertTrue(Path(res["saved_path"]).is_file())
            self.assertEqual(len(res["cli_commands"]), 2)
            self.assertIn("github:RefMuse/aimap#v0.2.0-preview.1", res["cli_commands"][0])

            code_dyn, stdout_dyn, _ = self._run_cli(
                [
                    "build-sceneir-blueprint",
                    "--genre",
                    "souls",
                    "--kit-slug",
                    "dark-fantasy-stone-cliffs",
                    "--model-slugs",
                    "ph_namaqualand_cliff_01,ph_boulder_01",
                    "--material-slugs",
                    "wet_layered_dark_slate_cliff,dry_stacked_mountain_granite_ashlar",
                    "--weather",
                    "rain",
                    "--target-engine",
                    "ue58",
                    "--json",
                ]
            )
            self.assertEqual(code_dyn, 0)
            dyn = json.loads(stdout_dyn)
            self.assertEqual(dyn["genre"], "souls")
            self.assertEqual(dyn["target_engine"], "ue58")
            self.assertIn("--target ue58", dyn["cli_commands"][1])
            self.assertIn("--weather rain", dyn["cli_commands"][1])
            self.assertEqual(dyn["asset_licenses"]["summary_license"], "MIXED")
            self.assertIn(
                "https://refmuse.com/api/v1/sceneir/public-assets/materials/wet_layered_dark_slate_cliff.ai2d",
                json.dumps(dyn["scene_ir_json"]),
            )

            code_off, stdout_off, _ = self._run_cli(
                ["build-sceneir-blueprint", "--offline", "--weather", "dusk", "--target-engine", "usd", "--json"]
            )
            self.assertEqual(code_off, 0)
            off = json.loads(stdout_off)
            self.assertTrue(off["offline"])
            self.assertEqual(off["asset_licenses"]["summary_license"], "CC0-1.0")
            self.assertIn("--target usd", off["cli_commands"][1])

            bad_spec = Path(tmp) / "bad.json"
            bad_spec.write_text(json.dumps({"lights": [{"type": "sun"}, {"type": "directional"}]}), encoding="utf-8")
            bad_code, bad_out, _ = self._run_cli(
                ["build_sceneir_blueprint", "--spec-file", str(bad_spec), "--json"]
            )
            self.assertEqual(bad_code, 2)
            bad_res = json.loads(bad_out)
            self.assertEqual(bad_res["code"], "ERR_ART_GUARD_DUPLICATE_DIRECTIONAL_SUN")


if __name__ == "__main__":
    unittest.main()
