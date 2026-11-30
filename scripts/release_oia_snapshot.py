#!/usr/bin/env python3
"""Rolling OIA snapshot exporter + auditor + optional GitHub Release uploader.

Usage:
  BIBLEOME_MYSQL_HOST=... BIBLEOME_MYSQL_USER=... BIBLEOME_MYSQL_PASSWORD=... \\
      python3 scripts/release_oia_snapshot.py --tag data-v2026.12 [--upload]

When --upload is specified, reads GITHUB_TOKEN from the environment and updates
bibleome-oia-zh.jsonl.gz and SHA256SUMS on the target GitHub Release.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

from build_manifest import build_manifest
from export_oia_jsonl import export_oia_jsonl


def _gh_request(url: str, token: str, method: str = "GET", data: bytes | None = None, content_type: str = "application/json") -> dict:
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": content_type,
            "User-Agent": "bibleome-data-releaser",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def upload_asset(repo_slug: str, tag: str, file_path: str, token: str) -> str:
    rel = _gh_request(f"https://api.github.com/repos/{repo_slug}/releases/tags/{tag}", token)
    rel_id = rel["id"]
    name = os.path.basename(file_path)

    # Replace existing asset with the same filename if present
    for asset in rel.get("assets", []):
        if asset.get("name") == name:
            _gh_request(f"https://api.github.com/repos/{repo_slug}/releases/assets/{asset['id']}", token, method="DELETE")

    with open(file_path, "rb") as f:
        blob = f.read()
    upload_url = f"https://uploads.github.com/repos/{repo_slug}/releases/{rel_id}/assets?name={name}"
    res = _gh_request(upload_url, token, method="POST", data=blob, content_type="application/octet-stream")
    return str(res.get("browser_download_url", ""))


def main() -> int:
    ap = argparse.ArgumentParser(description="Refresh and optionally publish rolling OIA snapshot")
    ap.add_argument("--dist", default="dist")
    ap.add_argument("--tag", default="data-v2026.12")
    ap.add_argument("--lang", default="zh-HK")
    ap.add_argument("--repo-slug", default="bibleome/bibleome-data")
    ap.add_argument("--manifest", default="manifest.json")
    ap.add_argument("--upload", action="store_true")
    args = ap.parse_args()

    out_gz = os.path.join(args.dist, "bibleome-oia-zh.jsonl.gz")
    exp = export_oia_jsonl(out_gz, lang_filter=args.lang)
    print("[export]", json.dumps(exp, ensure_ascii=False))

    # Run zero-trust audit
    audit = subprocess.run(
        [sys.executable, os.path.join(os.path.dirname(__file__), "audit_export.py"), "--dist", args.dist],
        check=False,
    )
    if audit.returncode != 0:
        print("[error] audit_export.py failed; aborting release.", file=sys.stderr)
        return 1

    manifest = build_manifest(args.dist, args.tag, args.repo_slug, args.manifest)
    print("[manifest] updated", args.manifest, "oia_zh=", manifest["assets"].get("oia_zh", {}).get("counts"))

    if args.upload:
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            print("[error] GITHUB_TOKEN env var is required for --upload", file=sys.stderr)
            return 2
        for fn in ("bibleome-oia-zh.jsonl.gz", "SHA256SUMS"):
            fp = os.path.join(args.dist, fn)
            if os.path.isfile(fp):
                url = upload_asset(args.repo_slug, args.tag, fp, token)
                print("[uploaded]", fn, "->", url)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
