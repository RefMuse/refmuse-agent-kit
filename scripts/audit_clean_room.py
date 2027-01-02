#!/usr/bin/env python3
"""Deterministic static clean-room leak and syntax auditor for refmuse-agent-kit.

Verifies:
1. Zero local filesystem absolute paths (Windows drive paths, Unix user home paths).
2. Zero private database filenames, cloud storage bucket URLs, or internal RFC1918 IPs.
3. Zero real API secrets / Bearer tokens / Base64 data URI image blobs.
4. Zero syntax errors across all .json, .py, and .mjs files.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Generic clean-room leak rules (intentionally avoid embedding any private project literals).
LEAK_PATTERNS: list[tuple[str, re.Pattern[str], bool]] = [
    ("restricted", re.compile(r"y[y]u6{3}|refmuse[ _-]+pr[o]\b|ue[ ]?5[ _-]*plug[in]+|\bf[a]b\b|qu[i]xel", re.I), False),
    ("personal_contact", re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|github[.]com/(?!RefMuse/(?:ai3d|ai2d|aimap|refmuse-agent-kit)\b)", re.I), False),
    ("credential", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY|github_pat_\w{20,}|npm_\w{20,}|Bearer[ ]+[\w.-]{16,}", re.I), False),
    ("windows_abs_path", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\[^\s\"'<>|]+"), False),
    ("unix_user_home_path", re.compile(r"(?:/[Uu]sers/[A-Za-z0-9._-]+/|/[h]ome/[A-Za-z0-9._-]+/)"), False),
    ("sqlite_or_db_file", re.compile(r"\b[A-Za-z0-9_-]+\.(?:sqlite3?|db)\b", re.IGNORECASE), False),
    ("cloud_bucket_endpoint", re.compile(r"(?:cloudflarestorage\.com|\.r2\.dev|s3\.[a-z0-9-]+\.amazonaws\.com)", re.IGNORECASE), False),
    ("private_rfc1918_ip", re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"), False),
    ("secret_token_prefix", re.compile(r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"), False),
    ("base64_image_blob", re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]{64,}"), False),
    ("loopback_endpoint_outside_tests", re.compile(r"(?:https?://127\.0\.0\.1\b|\b127\.0\.0\.1:\d+)"), True),
]


def is_test_or_audit_file(rel_posix: str) -> bool:
    return (
        rel_posix == "scripts/audit_clean_room.py"
        or "/test/" in f"/{rel_posix}"
        or "/tests/" in f"/{rel_posix}"
    )


def iter_repo_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in {".git", "__pycache__", "node_modules"})
        for name in sorted(filenames):
            files.append(Path(dirpath) / name)
    return files


def audit_file_leaks(path: Path, rel_posix: str) -> list[dict[str, object]]:
    try:
        content = rel_posix + "\n" + path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [{"file": rel_posix, "rule": "non_text"}]

    findings: list[dict[str, object]] = []
    skip_loopback = is_test_or_audit_file(rel_posix)

    for lineno, line in enumerate(content.splitlines(), start=1):
        for rule_name, pattern, test_exempt in LEAK_PATTERNS:
            if test_exempt and skip_loopback:
                continue
            match = pattern.search(line)
            if match:
                findings.append(
                    {
                        "type": "leak",
                        "rule": rule_name,
                        "file": rel_posix,
                        "line": lineno,
                    }
                )
    return findings


def audit_syntax(files: list[Path]) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []
    node_bin = shutil.which("node")

    for path in files:
        rel_posix = path.relative_to(ROOT).as_posix()
        ext = path.suffix.lower()
        if ext == ".json":
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                findings.append({"type": "syntax", "file": rel_posix, "error": str(exc)})
        elif ext == ".py":
            try:
                ast.parse(path.read_text(encoding="utf-8"), filename=rel_posix)
            except SyntaxError as exc:
                findings.append({"type": "syntax", "file": rel_posix, "error": str(exc)})
        elif ext == ".mjs":
            if not node_bin:
                findings.append({"type": "syntax", "file": rel_posix, "error": "node binary not found for --check"})
                continue
            proc = subprocess.run(
                [node_bin, "--check", str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                findings.append(
                    {
                        "type": "syntax",
                        "file": rel_posix,
                        "error": (proc.stderr or proc.stdout).strip(),
                    }
                )
    return findings


def main() -> int:
    files = iter_repo_files(ROOT)
    findings: list[dict[str, object]] = []
    for path in files:
        rel_posix = path.relative_to(ROOT).as_posix()
        findings.extend(audit_file_leaks(path, rel_posix))
    findings.extend(audit_syntax(files))

    report = {
        "ok": len(findings) == 0,
        "files_scanned": len(files),
        "finding_count": len(findings),
        "findings": findings,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
