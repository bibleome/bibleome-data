#!/usr/bin/env python3
"""Generate dist/SHA256SUMS and repository manifest.json for a release tag."""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from typing import Any

ASSET_SPECS = [
    (
        "core_full",
        "bibleome-core-full.sqlite.gz",
        "Full 66-book SQLite database (4 core texts, morphology, lexicon, cross-refs, passages, metrics, signals, allusions, chiasms)",
        "Public Domain / CC BY 4.0 / CC BY-SA 4.0 (OpenGNT)",
    ),
    (
        "anchors",
        "bibleome-anchors.sqlite.gz",
        "Semantic verse anchor graph (1.28M links) and token-level word alignments (200k rows)",
        "CC BY 4.0",
    ),
    (
        "translations_extra",
        "bibleome-translations-extra.pack.gz",
        "9 additional Public Domain translations (KJV, ASV, YLT, Darby, BBE, Webster, CUS, CHIUNL, LXX)",
        "Public Domain",
    ),
    (
        "oia_zh",
        "bibleome-oia-zh.jsonl.gz",
        "Citation-verified OIA Schema v1 passage study snapshots (zh-HK, rolling release)",
        "CC BY 4.0",
    ),
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def inspect_counts(key: str, path: str) -> dict[str, int]:
    if key in ("core_full", "anchors"):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = os.path.join(tmpdir, "db.sqlite")
            with gzip.open(path, "rb") as fin, open(raw, "wb") as fout:
                shutil.copyfileobj(fin, fout, length=1024 * 1024)
            conn = sqlite3.connect(raw)
            try:
                cur = conn.cursor()
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
                out: dict[str, int] = {}
                for (t,) in cur.fetchall():
                    cur.execute(f'SELECT COUNT(*) FROM "{t}"')
                    out[t] = int(cur.fetchone()[0])
                return out
            finally:
                conn.close()
    if key == "translations_extra":
        with gzip.open(path, "rt", encoding="utf-8") as fin:
            header = json.loads(fin.readline())
            verses = sum(1 for _ in fin)
        return {"translations": len(header.get("translations", [])), "verses": verses}
    if key == "oia_zh":
        with gzip.open(path, "rt", encoding="utf-8") as fin:
            records = sum(1 for _ in fin)
        return {"records": records}
    return {}


def build_manifest(dist_dir: str, tag: str, repo_slug: str, out_manifest: str) -> dict[str, Any]:
    base_url = f"https://github.com/{repo_slug}/releases/download/{tag}"
    sums_lines: list[str] = []
    assets: dict[str, Any] = {}

    for key, filename, desc, lic in ASSET_SPECS:
        fp = os.path.join(dist_dir, filename)
        if not os.path.isfile(fp):
            continue
        digest = sha256_file(fp)
        size = os.path.getsize(fp)
        sums_lines.append(f"{digest}  {filename}")
        assets[key] = {
            "filename": filename,
            "url": f"{base_url}/{filename}",
            "sha256": digest,
            "size_bytes": size,
            "size_mb": round(size / (1024 * 1024), 2),
            "license": lic,
            "description": desc,
            "counts": inspect_counts(key, fp),
        }

    sums_path = os.path.join(dist_dir, "SHA256SUMS")
    with open(sums_path, "w", encoding="utf-8") as f:
        f.write("\n".join(sums_lines) + "\n")

    manifest = {
        "schema_version": 1,
        "release_tag": tag,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repository": f"https://github.com/{repo_slug}",
        "checksums_url": f"{base_url}/SHA256SUMS",
        "assets": assets,
    }
    with open(out_manifest, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.write("\n")

    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Build dist/SHA256SUMS and manifest.json")
    ap.add_argument("--dist", default="dist")
    ap.add_argument("--tag", default="data-v2026.12")
    ap.add_argument("--repo-slug", default="bibleome/bibleome-data")
    ap.add_argument("--out", default="manifest.json")
    args = ap.parse_args()

    manifest = build_manifest(args.dist, args.tag, args.repo_slug, args.out)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
