# Datasheet for Bibleome Open Data

*Following Gebru et al. (2021), "Datasheets for Datasets".*

## 1. Motivation

- **Purpose**: Provide an open, reproducible, language-neutral, SQLite- and Parquet-ready research dataset combining Public Domain biblical texts, original-language Hebrew/Greek morphology, cross-reference networks, computational literary/structural signals, and citation-verified Observation-Interpretation-Application (OIA) study notes.
- **Creators**: The Bibleome Project ([https://bibleome.org](https://bibleome.org)).
- **Code/Data Decoupling**: Software lives in [`bibleome/bibleome`](https://github.com/bibleome/bibleome) (Apache-2.0); datasets are versioned separately in `bibleome/bibleome-data` and distributed as immutable GitHub Release Assets and Parquet snapshots to avoid bloating Git history.

## 2. Composition

The release is split into four modular packages so downstream users only download what they need:

### Package A: `bibleome-core-full.sqlite.gz`
Drop-in SQLite database conforming to the `bibleome` CLI schema (`bibleome.schema.SQLITE_DDL`) plus three computational research tables:

| Table | Approx. Rows | Description |
|---|---:|---|
| `translations` | 4 | Metadata for `web`, `cut`, `wlc`, `sblgnt` |
| `books` | 66 | Canonical 66-book metadata (OSIS, testament, genre) |
| `book_names` | 132 | Localized book titles (`en`, `zh-HK`) |
| `verses` | 93,352 | Verse texts across 4 core PD/open translations |
| `words` | 445,243 | Word-level Hebrew (WLC/MorphHB) & Greek (OpenGNT) tokens with lemma, Strong's number, morphology, and transliteration |
| `lexicon` | 12,150 | Strong's Hebrew & Greek lexicon entries |
| `cross_refs` | 344,509 | Verse-to-verse cross-references with community vote weights |
| `passages` | 5,883 | Computational pericope boundaries (`method='algo3'`) with multilingual titles, cut cues, and turning-verse annotations |
| `verse_metrics` | 35,853 | Per-verse translation loss (`loss`, `loss_pct`), context gap (`ctx_gap`, `ctx_gap_pct`), and cross-translation variance (`xt_var`, `xt_var_pct`) |
| `term_glosses` | 55,500 | Frequency-ranked target-language gloss distributions per Strong's number |
| `term_collisions` | 252 | Cases where distinct original-language Strong's terms collapse onto the same rendered word in a verse |
| `allusions` | 80,178 | Candidate and confirmed Old Testament allusions in New Testament passages |
| `bibleml_signals` | 85,142 | Structural literary signals (chiasm markers, inclusio, contrasts, reversals, quotation cues) |
| `chiasms` | 60 | Macro- and meso-level chiastic structures with statistical z-scores and lift |

### Package B: `bibleome-anchors.sqlite.gz`
- `verse_anchors` (~1,283,224 rows): Multi-level (`triple`, `double`, `single`) semantic/intertextual anchor pairs with cosine similarity and provenance tag (`via`).
- `word_alignments` (~199,681 rows): Token-level alignments linking `word_id` and `strong_no` to character spans in the reference translation (`cut`).

### Package C: `bibleome-translations-extra.pack.gz`
Gzipped JSON translation pack containing 9 additional Public Domain translations (271,091 verses total):
`asv`, `bbe`, `chiunl`, `cus`, `darby`, `kjv`, `lxx`, `webster`, `ylt`.

### Package D: `bibleome-oia-zh.jsonl.gz`
Gzipped JSON Lines (`.jsonl.gz`) stream of verified OIA (Observation-Interpretation-Application) passage study snapshots conforming to [Bibleome OIA Schema v1](https://bibleome.org/schemas/oia-v1.schema.json). Published on a rolling release cadence as coverage expands across all 5,883 pericopes.

## 3. Excluded Data & Privacy / Copyright Firewall

To maintain strict copyright compliance and operational security, the export pipeline operates on an **explicit table and translation allowlist**:

1. **No copyrighted commercial translations**: Only the 13 verified Public Domain / CC-BY / CC-BY-SA texts listed in `NOTICE` are permitted. Any unlisted translation code causes `scripts/audit_export.py` to fail with a non-zero exit code.
2. **No operational telemetry or internal state**: Access logs, job queues, internal application caches, user data, and retired/unverified drafts are completely excluded from exports.
3. **Zero secrets or infrastructure metadata**: Automated pre-release scans verify zero private IPv4 addresses, local filesystem paths, credentials, or API tokens in both release assets and repository scripts.

## 4. Preprocessing, Verification & Quality Gates

- **OIA Quality Gate**: Every record in `bibleome-oia-zh.jsonl.gz` must satisfy `citations_ok = 1`, `retired = 0`, highest active prompt version per `(passage_id, lang)`, and pass `bibleome.oia.validate_oia_payload(..., lang=lang)` — including structural JSON Schema v1 checks and script-integrity checks rejecting stray foreign-script tokens in CJK outputs.
- **Database Integrity**: SQLite snapshots are vacuumed, indexed, analyzed, checksummed (`SHA256SUMS`), and tested directly against `bibleome.app.create_app()` before release.
- **Zero-Trust Audit**: `scripts/audit_export.py` inspects every exported archive before publication.

## 5. Licensing & Attribution

- **Original Bibleome Computational Layers & OIA Snapshots**: [CC BY 4.0](LICENSE-DATA).
- **Scripts & Tooling**: [Apache-2.0](LICENSE).
- **Upstream Texts & Morphology**: Public Domain (11 texts), CC BY 4.0 (OpenScriptures MorphHB, OpenBible.info Cross References), and CC BY-SA 4.0 (OpenGNT Greek New Testament). Full details in [NOTICE](NOTICE).

## 6. Maintenance & Versioning

- **Core & Research Snapshots**: Versioned by calendar release tag (e.g., `data-v2026.12`).
- **Rolling OIA Snapshots**: Updated periodically via `scripts/release_oia_snapshot.py` as additional passages pass verification.
- **Issues & Corrections**: Report data errata via [GitHub Issues](https://github.com/bibleome/bibleome-data/issues).

## 7. Citation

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
