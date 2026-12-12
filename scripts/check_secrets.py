"""Refuse to commit anything that looks like a secret.

Run manually before committing, or install as a pre-commit hook:

    python scripts/check_secrets.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "data", "__pycache__", "node_modules", ".pytest_cache", "refs"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".db", ".db-wal", ".db-shm", ".pdf", ".zip"}

PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?i)api[_-]?key\s*[:=]\s*[\"'][^\"'\s]{16,}[\"']"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


def iter_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        yield path


def main() -> int:
    findings = []
    for path in iter_files():
        try:
            text = path.read_text("utf-8", errors="ignore")
        except OSError:
            continue
        for pattern in PATTERNS:
            for match in pattern.finditer(text):
                snippet = match.group(0)
                masked = snippet[:6] + "…" + snippet[-4:] if len(snippet) > 12 else "…"
                findings.append((path.relative_to(ROOT), masked))

    if findings:
        print("发现疑似密钥，拒绝继续：")
        for path, masked in findings:
            print(f"  {path}: {masked}")
        return 1

    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "apps/erp/data/llm.json"],
        cwd=ROOT,
    ).returncode
    if ignored != 0:
        print("警告：data/llm.json 没有被 gitignore 覆盖，请检查 .gitignore")
        return 1

    print("未发现密钥；data/llm.json 已被 gitignore 覆盖。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
