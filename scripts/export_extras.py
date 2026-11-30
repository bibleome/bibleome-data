#!/usr/bin/env python3
"""Export bibleome-anchors.sqlite.gz and bibleome-translations-extra.pack.gz."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sqlite3
import tempfile

from common import ANCHORS_SQLITE_DDL, EXTRA_TRANSLATIONS, connect_mysql


def export_anchors(out_gz: str) -> dict[str, int]:
    os.makedirs(os.path.dirname(os.path.abspath(out_gz)), exist_ok=True)
    counts: dict[str, int] = {}

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "bibleome-anchors.sqlite")
        sconn = sqlite3.connect(db_path)
        sconn.execute("PRAGMA journal_mode=OFF")
        sconn.execute("PRAGMA synchronous=OFF")
        sconn.execute("PRAGMA temp_store=MEMORY")
        for stmt in ANCHORS_SQLITE_DDL:
            sconn.execute(stmt)
        sconn.commit()

        mconn = connect_mysql()
        try:
            mcur = mconn.cursor()

            # 1. verse_anchors
            mcur.execute(
                "SELECT book_no, chapter, verse, a_book, a_chapter, a_verse, level, COALESCE(cos,0.0), COALESCE(via,'') "
                "FROM verse_anchors"
            )
            va_total = 0
            while True:
                batch = mcur.fetchmany(100000)
                if not batch:
                    break
                norm_va = [
                    (int(r[0]), int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5]), str(r[6]), float(r[7]), str(r[8]))
                    for r in batch
                ]
                sconn.executemany(
                    "INSERT INTO verse_anchors (book_no, chapter, verse, a_book, a_chapter, a_verse, level, cos, via) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    norm_va,
                )
                va_total += len(norm_va)
            counts["verse_anchors"] = va_total

            # 2. word_alignments (mapped from alignments -> translation='cut')
            mcur.execute(
                "SELECT word_id, book_no, chapter, verse, COALESCE(strong_no,''), "
                "COALESCE(zh_span,''), COALESCE(zh_start,0), COALESCE(zh_end,0), COALESCE(src,'stat') "
                "FROM alignments ORDER BY word_id"
            )
            wa_total = 0
            while True:
                batch = mcur.fetchmany(50000)
                if not batch:
                    break
                rows = [
                    ("cut", int(r[0]), int(r[1]), int(r[2]), int(r[3]), r[4], r[5], int(r[6]), int(r[7]), r[8])
                    for r in batch
                ]
                sconn.executemany(
                    "INSERT OR IGNORE INTO word_alignments "
                    "(translation, word_id, book_no, chapter, verse, strong_no, span_text, span_start, span_end, src) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    rows,
                )
                wa_total += len(rows)
            counts["word_alignments"] = wa_total

        finally:
            mconn.close()

        sconn.commit()
        sconn.execute("ANALYZE")
        sconn.execute("VACUUM")
        sconn.close()

        with open(db_path, "rb") as fin, gzip.open(out_gz, "wb", compresslevel=9) as fout:
            shutil.copyfileobj(fin, fout, length=1024 * 1024)

    return counts


def export_extra_translations(out_gz: str) -> dict[str, int]:
    os.makedirs(os.path.dirname(os.path.abspath(out_gz)), exist_ok=True)
    extra_codes = tuple(sorted(EXTRA_TRANSLATIONS.keys()))
    ph = ",".join(["%s"] * len(extra_codes))

    translations_meta = [
        {
            "code": code,
            "name": name,
            "lang": lang,
            "direction": direction,
            "license": lic,
            "source": src,
            "is_original": bool(is_orig),
        }
        for code, (name, lang, direction, lic, src, is_orig) in sorted(EXTRA_TRANSLATIONS.items())
    ]

    counts: dict[str, int] = {code: 0 for code in extra_codes}
    mconn = connect_mysql()
    try:
        mcur = mconn.cursor()
        mcur.execute(
            f"SELECT translation, book_no, chapter, verse, text FROM verses "
            f"WHERE translation IN ({ph}) ORDER BY translation, book_no, chapter, verse",
            extra_codes,
        )
        # Compact JSONL-inside-gz format: line 1 = metadata header, subsequent lines = [tr, b, c, v, text]
        with gzip.open(out_gz, "wt", encoding="utf-8", compresslevel=9) as fout:
            fout.write(
                json.dumps(
                    {
                        "format": "bibleome-pack-bundle-v1",
                        "license": "Public Domain",
                        "translations": translations_meta,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            while True:
                batch = mcur.fetchmany(25000)
                if not batch:
                    break
                for tr, bno, ch, v, txt in batch:
                    counts[tr] = counts.get(tr, 0) + 1
                    fout.write(json.dumps([tr, int(bno), int(ch), int(v), txt], ensure_ascii=False) + "\n")
    finally:
        mconn.close()

    return counts


def main() -> int:
    ap = argparse.ArgumentParser(description="Export anchors SQLite and extra PD translation bundle")
    ap.add_argument("--anchors-out", default="dist/bibleome-anchors.sqlite.gz")
    ap.add_argument("--extra-out", default="dist/bibleome-translations-extra.pack.gz")
    args = ap.parse_args()

    a_counts = export_anchors(args.anchors_out)
    e_counts = export_extra_translations(args.extra_out)
    print(
        json.dumps(
            {
                "anchors": {
                    "file": args.anchors_out,
                    "size_mb": round(os.path.getsize(args.anchors_out) / (1024 * 1024), 2),
                    "rows": a_counts,
                },
                "translations_extra": {
                    "file": args.extra_out,
                    "size_mb": round(os.path.getsize(args.extra_out) / (1024 * 1024), 2),
                    "total_verses": sum(e_counts.values()),
                    "by_translation": e_counts,
                },
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
