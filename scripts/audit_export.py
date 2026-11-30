#!/usr/bin/env python3
"""Zero-trust pre-release auditor for Bibleome Open Data archives and repository files.

Fails with non-zero exit code if any violation is detected:
  1. Unauthorized tables in exported SQLite snapshots.
  2. Unauthorized translation codes (non-Public Domain / non-allowlisted).
  3. Private RFC1918/VPN IPv4 addresses, local home paths, or credential prefixes.
  4. Invalid OIA Schema v1 payloads or stray foreign-script leaks in OIA JSONL.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import shutil
import sqlite3
import tempfile
from typing import Any

from common import ALL_ALLOWED_TRANSLATIONS, ALLOWED_ANCHOR_TABLES, ALLOWED_CORE_TABLES

SECRET_AND_INFRA_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_ipv4_192", re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b")),
    ("private_ipv4_10", re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")),
    ("github_pat", re.compile(r"\b(?:github_pat_|ghp_|gho_|ghu_)[A-Za-z0-9_]{12,}\b")),
    ("openai_or_api_key", re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,})\b")),
    ("hf_token", re.compile(r"\bhf_[A-Za-z0-9]{16,}\b")),
    ("local_home_path", re.compile(r"/home/[a-zA-Z0-9_-]+/")),
]

_STRAY_SCRIPT_ZH_RE = re.compile(
    r"[\u3040-\u30ff\uac00-\ud7af\u0900-\u097f\u0980-\u09ff\u0c00-\u0c7f\u0400-\u04ff\u0e00-\u0e7f]+"
)


def scan_text(label: str, text: str, violations: list[str]) -> None:
    for name, pat in SECRET_AND_INFRA_PATTERNS:
        m = pat.search(text)
        if m:
            violations.append(f"[{label}] matched forbidden pattern '{name}': {m.group(0)[:40]}")


def audit_sqlite_gz(path: str, allowed_tables: set[str], check_translations: bool, violations: list[str]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        raw_db = os.path.join(tmpdir, "check.sqlite")
        with gzip.open(path, "rb") as fin, open(raw_db, "wb") as fout:
            shutil.copyfileobj(fin, fout, length=1024 * 1024)

        conn = sqlite3.connect(raw_db)
        try:
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            tables = [r[0] for r in cur.fetchall()]
            extra = set(tables) - allowed_tables
            if extra:
                violations.append(f"[{os.path.basename(path)}] unauthorized tables: {sorted(extra)}")

            row_counts: dict[str, int] = {}
            for t in tables:
                if t.startswith("sqlite_"):
                    continue
                cur.execute(f'SELECT COUNT(*) FROM "{t}"')
                row_counts[t] = int(cur.fetchone()[0])

            if check_translations:
                cur.execute("SELECT DISTINCT translation FROM verses")
                trs = {r[0] for r in cur.fetchall()}
                bad_trs = trs - ALL_ALLOWED_TRANSLATIONS
                if bad_trs:
                    violations.append(f"[{os.path.basename(path)}] unauthorized verse translations: {sorted(bad_trs)}")

                cur.execute("SELECT code FROM translations")
                meta_trs = {r[0] for r in cur.fetchall()}
                bad_meta = meta_trs - ALL_ALLOWED_TRANSLATIONS
                if bad_meta:
                    violations.append(f"[{os.path.basename(path)}] unauthorized translations metadata: {sorted(bad_meta)}")

            return {"tables": tables, "row_counts": row_counts}
        finally:
            conn.close()


def audit_extra_pack_gz(path: str, violations: list[str]) -> dict[str, Any]:
    seen_trs: set[str] = set()
    total_rows = 0
    with gzip.open(path, "rt", encoding="utf-8") as fin:
        header_line = fin.readline()
        header = json.loads(header_line)
        if header.get("format") != "bibleome-pack-bundle-v1":
            violations.append(f"[{os.path.basename(path)}] invalid header format: {header.get('format')}")
        for tr in header.get("translations", []):
            code = tr.get("code", "")
            if code not in ALL_ALLOWED_TRANSLATIONS:
                violations.append(f"[{os.path.basename(path)}] unauthorized translation in header: {code}")
        for line in fin:
            item = json.loads(line)
            tr = item[0]
            seen_trs.add(tr)
            if tr not in ALL_ALLOWED_TRANSLATIONS:
                violations.append(f"[{os.path.basename(path)}] unauthorized verse translation: {tr}")
                break
            total_rows += 1
    return {"translations": sorted(seen_trs), "verses": total_rows}


def audit_oia_jsonl_gz(path: str, violations: list[str]) -> dict[str, Any]:
    count = 0
    langs: set[str] = set()
    with gzip.open(path, "rt", encoding="utf-8") as fin:
        for idx, line in enumerate(fin, 1):
            scan_text(f"{os.path.basename(path)}:L{idx}", line, violations)
            rec = json.loads(line)
            lang = rec.get("lang", "")
            langs.add(lang)
            if not rec.get("citations_ok"):
                violations.append(f"[{os.path.basename(path)}:L{idx}] citations_ok is not truthy")
            content = rec.get("content")
            if not isinstance(content, dict):
                violations.append(f"[{os.path.basename(path)}:L{idx}] content must be dict")
                continue
            for k in ("meta", "observations", "theses", "tensions", "glossary", "segments", "applications"):
                if k not in content:
                    violations.append(f"[{os.path.basename(path)}:L{idx}] missing OIA key: {k}")
            if lang.lower().startswith("zh"):
                hits = _STRAY_SCRIPT_ZH_RE.findall(json.dumps(content, ensure_ascii=False))
                if hits:
                    violations.append(f"[{os.path.basename(path)}:L{idx}] stray foreign-script tokens: {hits[:3]}")
            count += 1
    return {"records": count, "langs": sorted(langs)}


def audit_repo_files(repo_root: str, violations: list[str]) -> int:
    scanned = 0
    skip_dirs = {".git", "dist", "hf_dataset", "__pycache__", ".venv", "venv"}
    for root, dirs, files in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            if fn.endswith((".gz", ".sqlite", ".db", ".parquet", ".png", ".jpg", ".pyc")):
                continue
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, repo_root)
            try:
                with open(fp, encoding="utf-8") as f:
                    txt = f.read()
            except UnicodeDecodeError:
                continue
            scan_text(rel, txt, violations)
            scanned += 1
    return scanned


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit Bibleome Open Data exports and repository")
    ap.add_argument("--dist", default="dist")
    ap.add_argument("--repo", default=".")
    args = ap.parse_args()

    violations: list[str] = []
    report: dict[str, Any] = {}

    report["repo_files_scanned"] = audit_repo_files(args.repo, violations)

    core_path = os.path.join(args.dist, "bibleome-core-full.sqlite.gz")
    if os.path.isfile(core_path):
        report["core"] = audit_sqlite_gz(core_path, ALLOWED_CORE_TABLES, True, violations)

    anchors_path = os.path.join(args.dist, "bibleome-anchors.sqlite.gz")
    if os.path.isfile(anchors_path):
        report["anchors"] = audit_sqlite_gz(anchors_path, ALLOWED_ANCHOR_TABLES, False, violations)

    extra_path = os.path.join(args.dist, "bibleome-translations-extra.pack.gz")
    if os.path.isfile(extra_path):
        report["extra_translations"] = audit_extra_pack_gz(extra_path, violations)

    oia_path = os.path.join(args.dist, "bibleome-oia-zh.jsonl.gz")
    if os.path.isfile(oia_path):
        report["oia_zh"] = audit_oia_jsonl_gz(oia_path, violations)

    report["violations_count"] = len(violations)
    report["violations"] = violations
    report["passed"] = len(violations) == 0

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
