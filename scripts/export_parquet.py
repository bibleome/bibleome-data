#!/usr/bin/env python3
"""Export audited Bibleome Open Data packages to Apache Parquet + HuggingFace Dataset Card."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sqlite3
import tempfile
from typing import Any

import pandas as pd


DATASET_CARD_TEMPLATE = """---
license: cc-by-4.0
license_details: >-
  Original Bibleome annotations and OIA snapshots are CC BY 4.0.
  Public Domain Bible texts remain Public Domain.
  OpenScriptures MorphHB and OpenBible.info Cross References are CC BY 4.0.
  OpenGNT Greek New Testament morphology is CC BY-SA 4.0.
language:
  - en
  - zh
  - he
  - grc
multilinguality:
  - multilingual
pretty_name: Bibleome Open Data
size_categories:
  - 100K<n<1M
tags:
  - bible
  - scripture
  - morphology
  - hebrew
  - greek
  - computational-linguistics
  - intertextuality
  - oia
configs:
  - config_name: scripture
    data_files:
      - split: train
        path: data/scripture/*.parquet
  - config_name: morphology
    data_files:
      - split: train
        path: data/morphology/*.parquet
  - config_name: cross_refs
    data_files:
      - split: train
        path: data/cross_refs/*.parquet
  - config_name: signals
    data_files:
      - split: train
        path: data/signals/*.parquet
  - config_name: oia_zh
    data_files:
      - split: train
        path: data/oia_zh/*.parquet
---

# Bibleome Open Data

Multilingual computational Bible dataset from the **[Bibleome Project](https://bibleome.org)**, mirrored in Apache Parquet format from [github.com/bibleome/bibleome-data](https://github.com/bibleome/bibleome-data) (`{tag}`).

## Subsets

| Config | Rows | Description |
|---|---:|---|
| `scripture` | {n_scripture:,} | All 13 Public Domain / CC-BY translations (`web`, `cut`, `wlc`, `sblgnt`, `kjv`, `asv`, `ylt`, `darby`, `bbe`, `webster`, `cus`, `chiunl`, `lxx`) across 66 books |
| `morphology` | {n_morphology:,} | Word-level Hebrew (WLC/MorphHB) & Greek (OpenGNT) tokens with lemma, Strong's number, morphology, and transliteration |
| `cross_refs` | {n_cross_refs:,} | OpenBible.info verse-to-verse cross-references with vote weights |
| `signals` | {n_signals:,} | Computational BibleML literary/structural signals (chiasms, contrasts, inclusios, quotation cues) |
| `oia_zh` | {n_oia_zh:,} | Citation-verified OIA Schema v1 passage study notes (`zh-HK`, rolling snapshots) |

## Quickstart

```python
from datasets import load_dataset

scripture = load_dataset("bibleome/bibleome-open-data", "scripture", split="train")
morph = load_dataset("bibleome/bibleome-open-data", "morphology", split="train")
oia = load_dataset("bibleome/bibleome-open-data", "oia_zh", split="train")
```

For the full drop-in SQLite database and local interactive reader:

```bash
pip install bibleome
bibleome init --full
bibleome serve
```

## Licensing & Attribution

- **Bibleome Original Computational Layers & OIA Snapshots**: CC BY 4.0
- **11 Scripture Translations**: Public Domain
- **OpenScriptures MorphHB & OpenBible.info Cross References**: CC BY 4.0
- **OpenGNT Greek New Testament (`sblgnt` & NT morphology)**: CC BY-SA 4.0

## Citation

```bibtex
@dataset{{bibleome_open_data_2026,
  title        = {{Bibleome Open Data: Multilingual Scripture, Morphology, Computational Signals, and Verified OIA Snapshots}},
  author       = {{{{Bibleome Contributors}}}},
  year         = {{2026}},
  publisher    = {{Bibleome Project}},
  version      = {{{tag}}},
  url          = {{https://github.com/bibleome/bibleome-data}}
}}
```
"""


def export_parquet(dist_dir: str, out_dir: str, tag: str) -> dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    data_dir = os.path.join(out_dir, "data")
    for sub in ("scripture", "morphology", "cross_refs", "signals", "oia_zh"):
        os.makedirs(os.path.join(data_dir, sub), exist_ok=True)

    counts: dict[str, int] = {}
    core_gz = os.path.join(dist_dir, "bibleome-core-full.sqlite.gz")
    extra_gz = os.path.join(dist_dir, "bibleome-translations-extra.pack.gz")
    oia_gz = os.path.join(dist_dir, "bibleome-oia-zh.jsonl.gz")

    with tempfile.TemporaryDirectory() as tmpdir:
        core_db = os.path.join(tmpdir, "core.sqlite")
        with gzip.open(core_gz, "rb") as fin, open(core_db, "wb") as fout:
            shutil.copyfileobj(fin, fout, length=1024 * 1024)

        conn = sqlite3.connect(core_db)
        try:
            # 1. scripture = core 4 + extra 9 translations (all 13 PD/open texts)
            df_core_v = pd.read_sql_query(
                "SELECT v.translation, v.book_no, b.osis, v.chapter, v.verse, v.text "
                "FROM verses v JOIN books b ON b.book_no = v.book_no "
                "ORDER BY v.translation, v.book_no, v.chapter, v.verse",
                conn,
            )
            osis_map = dict(conn.execute("SELECT book_no, osis FROM books").fetchall())

            extra_rows: list[tuple[str, int, str, int, int, str]] = []
            if os.path.isfile(extra_gz):
                with gzip.open(extra_gz, "rt", encoding="utf-8") as fin:
                    _ = fin.readline()  # header
                    for line in fin:
                        tr, bno, ch, v, txt = json.loads(line)
                        extra_rows.append((tr, int(bno), osis_map.get(int(bno), ""), int(ch), int(v), txt))
            df_extra_v = pd.DataFrame(extra_rows, columns=["translation", "book_no", "osis", "chapter", "verse", "text"])
            df_scripture = pd.concat([df_core_v, df_extra_v], ignore_index=True)
            df_scripture.to_parquet(os.path.join(data_dir, "scripture", "train-00000-of-00001.parquet"), index=False)
            counts["scripture"] = len(df_scripture)

            # 2. morphology
            df_words = pd.read_sql_query(
                "SELECT word_id, source, book_no, chapter, verse, position, surface, lemma, strong_no, morph, translit "
                "FROM words ORDER BY word_id",
                conn,
            )
            df_words.to_parquet(os.path.join(data_dir, "morphology", "train-00000-of-00001.parquet"), index=False)
            counts["morphology"] = len(df_words)

            # 3. cross_refs
            df_xref = pd.read_sql_query(
                "SELECT id, from_book, from_ch, from_v, to_book, to_ch, to_v, to_v_end, votes "
                "FROM cross_refs ORDER BY id",
                conn,
            )
            df_xref.to_parquet(os.path.join(data_dir, "cross_refs", "train-00000-of-00001.parquet"), index=False)
            counts["cross_refs"] = len(df_xref)

            # 4. signals
            df_sig = pd.read_sql_query(
                "SELECT id, book_no, chapter, verse, kind, sub, status, pos_start, pos_end, payload, bl_version "
                "FROM bibleml_signals ORDER BY id",
                conn,
            )
            df_sig.to_parquet(os.path.join(data_dir, "signals", "train-00000-of-00001.parquet"), index=False)
            counts["signals"] = len(df_sig)
        finally:
            conn.close()

    # 5. oia_zh
    oia_rows = []
    if os.path.isfile(oia_gz):
        with gzip.open(oia_gz, "rt", encoding="utf-8") as fin:
            for line in fin:
                rec = json.loads(line)
                oia_rows.append(
                    {
                        "passage_id": int(rec["passage_id"]),
                        "book_no": int(rec["book_no"]),
                        "chapter": int(rec["chapter"]),
                        "v_start": int(rec["v_start"]),
                        "v_end": int(rec["v_end"]),
                        "lang": rec["lang"],
                        "schema_ver": rec["schema_ver"],
                        "model": rec["model"],
                        "prompt_ver": int(rec.get("prompt_ver", 0)),
                        "citations_ok": bool(rec["citations_ok"]),
                        "created_at": rec["created_at"],
                        "title": (rec.get("content", {}).get("meta") or {}).get("title", ""),
                        "principle": (rec.get("content", {}).get("meta") or {}).get("principle", ""),
                        "content_json": json.dumps(rec["content"], ensure_ascii=False),
                    }
                )
    df_oia = pd.DataFrame(oia_rows)
    df_oia.to_parquet(os.path.join(data_dir, "oia_zh", "train-00000-of-00001.parquet"), index=False)
    counts["oia_zh"] = len(df_oia)

    card = DATASET_CARD_TEMPLATE.format(
        tag=tag,
        n_scripture=counts["scripture"],
        n_morphology=counts["morphology"],
        n_cross_refs=counts["cross_refs"],
        n_signals=counts["signals"],
        n_oia_zh=counts["oia_zh"],
    )
    with open(os.path.join(out_dir, "README.md"), "w", encoding="utf-8") as f:
        f.write(card)

    return {"out_dir": out_dir, "counts": counts}


def main() -> int:
    ap = argparse.ArgumentParser(description="Export Parquet dataset + HuggingFace Dataset Card")
    ap.add_argument("--dist", default="dist")
    ap.add_argument("--out", default="hf_dataset")
    ap.add_argument("--tag", default="data-v2026.12")
    args = ap.parse_args()
    res = export_parquet(args.dist, args.out, args.tag)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
