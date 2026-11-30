# Bibleome Open Data

[![License: CC BY 4.0](https://img.shields.io/badge/Data-CC%20BY%204.0-blue.svg)](LICENSE-DATA)
[![License: Apache 2.0](https://img.shields.io/badge/Scripts-Apache%202.0-green.svg)](LICENSE)

Versioned, modular, self-verifying open datasets for the **[Bibleome](https://bibleome.org)** computational Bible engine.

This repository keeps **zero large binary files in Git history**. All compressed SQLite snapshots, extra translation packs, and verified OIA JSONL streams are published as immutable **GitHub Release Assets** with SHA-256 verification and mirrored in Apache Parquet format on **[HuggingFace Datasets (`bibleome/bibleome-open-data`)](https://huggingface.co/datasets/bibleome/bibleome-open-data)** for ML/NLP workflows.

## Release Packages

| Package | Contents | License | Primary Use |
|---|---|---|---|
| `bibleome-core-full.sqlite.gz` | All 66 books, 4 core texts (`web`, `cut`, `wlc`, `sblgnt`), 445k `words`, 12k `lexicon`, 344k `cross_refs`, 5,883 `passages`, 35.8k `verse_metrics`, 55.5k `term_glosses`, 252 `term_collisions`, 80k `allusions`, 85k `bibleml_signals`, 60 `chiasms` | PD / CC BY 4.0 / CC BY-SA 4.0 (OpenGNT) | Drop-in full database for `bibleome init --full` & `bibleome serve` |
| `bibleome-anchors.sqlite.gz` | 1.28M `verse_anchors` semantic links + 200k `word_alignments` | CC BY 4.0 | Research graph analysis & cross-lingual alignment |
| `bibleome-translations-extra.pack.gz` | 9 additional Public Domain translations (`kjv`, `asv`, `ylt`, `darby`, `bbe`, `webster`, `cus`, `chiunl`, `lxx` — 271k verses) | Public Domain | One-command expansion via `bibleome pack download extra` |
| `bibleome-oia-zh.jsonl.gz` | Citation-verified OIA Schema v1 study notes (`zh-HK`, rolling snapshots) | CC BY 4.0 | Import into local Bibleome via `bibleome oia import-jsonl` |
| `SHA256SUMS` | SHA-256 checksums for all release assets | CC0 / Public Domain | Integrity verification |

## Quickstart with `bibleome` CLI

```bash
pip install bibleome

# 1. Download, SHA-256 verify, and extract the full 66-book SQLite database
bibleome init --full

# 2. (Optional) Add 9 extra Public Domain translations (KJV, ASV, YLT, LXX, etc.)
bibleome pack download extra

# 3. (Optional) Import verified OIA study snapshots
bibleome oia import-jsonl https://github.com/bibleome/bibleome-data/releases/latest/download/bibleome-oia-zh.jsonl.gz

# 4. Launch the interactive web reader & API locally
bibleome serve
```

## Complementary Hosted Read-Only API

If you only need lightweight lookups or LLM tool calls without downloading full archives, the public read-only OpenAPI specification is available at:

- `https://bibleome.com/api/openapi.json` (27 read-only endpoints, no API key required, rate-limited).

## Documentation & Governance

- **[DATASHEET.md](DATASHEET.md)** — Full dataset documentation (composition, provenance, quality gates, excluded data, and BibTeX).
- **[LICENSE-DATA](LICENSE-DATA)** & **[NOTICE](NOTICE)** — Licensing terms and upstream attributions.
- **[manifest.json](manifest.json)** — Machine-readable pointer to the latest release assets, sizes, row counts, and SHA-256 checksums.

## Citation

```bibtex
@dataset{bibleome_open_data_2026,
  title        = {Bibleome Open Data: Multilingual Scripture, Morphology, Computational Signals, and Verified OIA Snapshots},
  author       = {{Bibleome Contributors}},
  year         = {2026},
  publisher    = {GitHub / Bibleome Project},
  version      = {data-v2026.12},
  url          = {https://github.com/bibleome/bibleome-data}
}
```
