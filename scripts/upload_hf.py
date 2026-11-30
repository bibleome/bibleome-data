#!/usr/bin/env python3
"""Upload the exported Parquet dataset and Dataset Card to HuggingFace Hub.

Reads HF_TOKEN from environment or ~/.cache/huggingface/token.
Usage:
  HF_TOKEN=hf_... python3 scripts/upload_hf.py --repo-id bibleome/bibleome-open-data
"""

from __future__ import annotations

import argparse
import os
import sys

from huggingface_hub import HfApi


def main() -> int:
    ap = argparse.ArgumentParser(description="Upload hf_dataset/ to HuggingFace Datasets")
    ap.add_argument("--folder", default="hf_dataset")
    ap.add_argument("--repo-id", default="bibleome/bibleome-open-data")
    ap.add_argument("--commit-message", default="Publish Bibleome Open Data snapshot")
    args = ap.parse_args()

    if not os.path.isdir(args.folder):
        print(f"[error] folder not found: {args.folder}", file=sys.stderr)
        return 1

    api = HfApi(token=os.environ.get("HF_TOKEN") or None)
    me = api.whoami()
    print("[hf] authenticated as:", me.get("name"))
    api.create_repo(repo_id=args.repo_id, repo_type="dataset", exist_ok=True)
    url = api.upload_folder(
        folder_path=args.folder,
        repo_id=args.repo_id,
        repo_type="dataset",
        commit_message=args.commit_message,
    )
    print("[hf] uploaded:", url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
