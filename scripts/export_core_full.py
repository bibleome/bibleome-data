#!/usr/bin/env python3
"""Export bibleome-core-full.sqlite.gz from a read-only MySQL source."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sqlite3
import tempfile
from typing import Any

from common import CORE_SQLITE_DDL, CORE_TRANSLATIONS, connect_mysql


def export_core_full(out_gz: str) -> dict[str, int]:
    os.makedirs(os.path.dirname(os.path.abspath(out_gz)), exist_ok=True)
    counts: dict[str, int] = {}

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "bibleome-core-full.sqlite")
        sconn = sqlite3.connect(db_path)
        sconn.execute("PRAGMA journal_mode=OFF")
        sconn.execute("PRAGMA synchronous=OFF")
        sconn.execute("PRAGMA temp_store=MEMORY")
        for stmt in CORE_SQLITE_DDL:
            sconn.execute(stmt)
        sconn.commit()

        mconn = connect_mysql()
        try:
            mcur = mconn.cursor()

            # 1. translations (4 core PD/CC-BY texts)
            tr_rows = [
                (code, name, lang, direction, lic, src, is_orig, "{}")
                for code, (name, lang, direction, lic, src, is_orig) in CORE_TRANSLATIONS.items()
            ]
            sconn.executemany(
                "INSERT INTO translations (code, name, lang, direction, license, source, is_original, metadata_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                tr_rows,
            )
            counts["translations"] = len(tr_rows)

            # 2. books & book_names
            mcur.execute("SELECT book_no, osis, name_en, name_zh, testament, genre FROM books ORDER BY book_no")
            b_rows = []
            bn_rows = []
            for book_no, osis, name_en, name_zh, testament, genre in mcur.fetchall():
                b_rows.append((int(book_no), osis, testament, genre or ""))
                if name_en:
                    bn_rows.append((int(book_no), "en", name_en, osis))
                if name_zh:
                    bn_rows.append((int(book_no), "zh-HK", name_zh, name_zh[:2]))
            sconn.executemany("INSERT INTO books (book_no, osis, testament, genre) VALUES (?, ?, ?, ?)", b_rows)
            sconn.executemany("INSERT INTO book_names (book_no, lang, name, short_name) VALUES (?, ?, ?, ?)", bn_rows)
            counts["books"] = len(b_rows)
            counts["book_names"] = len(bn_rows)

            # 3. verses (core 4 translations only)
            core_codes = tuple(sorted(CORE_TRANSLATIONS.keys()))
            ph = ",".join(["%s"] * len(core_codes))
            mcur.execute(
                f"SELECT translation, book_no, chapter, verse, text FROM verses "
                f"WHERE translation IN ({ph}) ORDER BY translation, book_no, chapter, verse",
                core_codes,
            )
            v_total = 0
            while True:
                batch = mcur.fetchmany(20000)
                if not batch:
                    break
                sconn.executemany(
                    "INSERT INTO verses (translation, book_no, chapter, verse, text) VALUES (?, ?, ?, ?, ?)",
                    batch,
                )
                v_total += len(batch)
            counts["verses"] = v_total

            # 4. words
            mcur.execute(
                "SELECT word_id, source, book_no, chapter, verse, position, surface, "
                "COALESCE(lemma,''), COALESCE(strong_no,''), COALESCE(morph,''), COALESCE(translit,'') "
                "FROM words ORDER BY word_id"
            )
            w_total = 0
            while True:
                batch = mcur.fetchmany(50000)
                if not batch:
                    break
                sconn.executemany(
                    "INSERT INTO words (word_id, source, book_no, chapter, verse, position, surface, lemma, strong_no, morph, translit) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    batch,
                )
                w_total += len(batch)
            counts["words"] = w_total

            # 5. lexicon
            mcur.execute(
                "SELECT strong_no, COALESCE(original,''), COALESCE(translit,''), COALESCE(definition,'') "
                "FROM lexicon ORDER BY strong_no"
            )
            lex_rows = mcur.fetchall()
            sconn.executemany(
                "INSERT INTO lexicon (strong_no, original, translit, definition) VALUES (?, ?, ?, ?)",
                lex_rows,
            )
            counts["lexicon"] = len(lex_rows)

            # 6. cross_refs
            mcur.execute(
                "SELECT id, from_book, from_ch, from_v, to_book, to_ch, to_v, COALESCE(to_v_end,0), COALESCE(votes,1) "
                "FROM cross_refs ORDER BY id"
            )
            x_total = 0
            while True:
                batch = mcur.fetchmany(50000)
                if not batch:
                    break
                sconn.executemany(
                    "INSERT INTO cross_refs (id, from_book, from_ch, from_v, to_book, to_ch, to_v, to_v_end, votes) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    batch,
                )
                x_total += len(batch)
            counts["cross_refs"] = x_total

            # 7. passages (method='algo3')
            mcur.execute(
                "SELECT passage_id, book_no, chapter, v_start, v_end, n_verses, method, "
                "title_en, title_zh, title_auto, COALESCE(cut_score,0.0), COALESCE(turning_verse,0), COALESCE(cut_cue,'') "
                "FROM passages WHERE method='algo3' ORDER BY passage_id"
            )
            p_rows = []
            for pid, bno, ch, vs, ve, nv, method, t_en, t_zh, t_auto, cs, tv, cc in mcur.fetchall():
                t_obj: dict[str, Any] = {}
                if t_en:
                    t_obj["en"] = t_en
                zh_label = t_zh or t_auto
                if zh_label:
                    t_obj["zh-HK"] = zh_label
                p_rows.append(
                    (
                        int(pid),
                        int(bno),
                        int(ch),
                        int(vs),
                        int(ve),
                        int(nv or (ve - vs + 1)),
                        method or "algo3",
                        json.dumps(t_obj, ensure_ascii=False),
                        float(cs or 0.0),
                        int(tv or 0),
                        cc or "",
                    )
                )
            sconn.executemany(
                "INSERT INTO passages (passage_id, book_no, chapter, v_start, v_end, n_verses, method, title_json, cut_score, turning_verse, cut_cue) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                p_rows,
            )
            counts["passages"] = len(p_rows)

            # 8. verse_metrics
            mcur.execute(
                "SELECT book_no, chapter, verse, COALESCE(loss,0.0), COALESCE(loss_pct,0.0), "
                "COALESCE(ctx_gap,0.0), COALESCE(ctx_gap_pct,0.0), COALESCE(xt_var,0.0), COALESCE(xt_var_pct,0.0) "
                "FROM verse_metrics ORDER BY book_no, chapter, verse"
            )
            vm_rows = [
                (int(r[0]), int(r[1]), int(r[2]), float(r[3]), float(r[4]), float(r[5]), float(r[6]), float(r[7]), float(r[8]))
                for r in mcur.fetchall()
            ]
            sconn.executemany(
                "INSERT INTO verse_metrics (book_no, chapter, verse, loss, loss_pct, ctx_gap, ctx_gap_pct, xt_var, xt_var_pct) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                vm_rows,
            )
            counts["verse_metrics"] = len(vm_rows)

            # 9. term_glosses (language-neutral mapping from zh_gloss)
            mcur.execute("SELECT strong_no, zh, COALESCE(n,1), COALESCE(rk,1) FROM zh_gloss ORDER BY strong_no, rk")
            tg_rows = [(s, "zh-HK", 0, z, int(n), int(rk)) for s, z, n, rk in mcur.fetchall() if s and z]
            sconn.executemany(
                "INSERT OR IGNORE INTO term_glosses (strong_no, lang, book_no, gloss, freq, rank_no) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                tg_rows,
            )
            counts["term_glosses"] = len(tg_rows)

            # 10. term_collisions (language-neutral mapping from same_zh)
            mcur.execute("SELECT book_no, chapter, verse, zh, strongs, conf FROM same_zh ORDER BY book_no, chapter, verse")
            tc_rows = [
                ("cut", int(b), int(c), int(v), z, st, 1.0 if conf == "high" else 0.5)
                for b, c, v, z, st, conf in mcur.fetchall()
            ]
            sconn.executemany(
                "INSERT OR IGNORE INTO term_collisions (translation, book_no, chapter, verse, rendered_term, strongs, conf) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                tc_rows,
            )
            counts["term_collisions"] = len(tc_rows)

            # 11. allusions
            mcur.execute(
                "SELECT nt_book, nt_ch, nt_v, ot_book, ot_ch, ot_v, COALESCE(passage_id,0), COALESCE(cos,0.0), COALESCE(confirmed,0) "
                "FROM allusions"
            )
            al_total = 0
            while True:
                batch = mcur.fetchmany(50000)
                if not batch:
                    break
                norm_al = [
                    (int(r[0]), int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5]), int(r[6]), float(r[7]), int(r[8]))
                    for r in batch
                ]
                sconn.executemany(
                    "INSERT INTO allusions (nt_book, nt_ch, nt_v, ot_book, ot_ch, ot_v, passage_id, cos, confirmed) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    norm_al,
                )
                al_total += len(norm_al)
            counts["allusions"] = al_total

            # 12. bibleml_signals
            mcur.execute(
                "SELECT id, book_no, chapter, verse, kind, COALESCE(sub,''), COALESCE(status,''), "
                "COALESCE(pos_start,0), COALESCE(pos_end,0), COALESCE(payload,'{}'), COALESCE(bl_version,'') "
                "FROM bibleml_signals ORDER BY id"
            )
            sig_total = 0
            while True:
                batch = mcur.fetchmany(30000)
                if not batch:
                    break
                norm = [
                    (
                        int(r[0]), int(r[1]), int(r[2]), int(r[3]), r[4], r[5], r[6], int(r[7]), int(r[8]),
                        r[9] if isinstance(r[9], str) else json.dumps(r[9], ensure_ascii=False),
                        r[10],
                    )
                    for r in batch
                ]
                sconn.executemany(
                    "INSERT INTO bibleml_signals (id, book_no, chapter, verse, kind, sub, status, pos_start, pos_end, payload, bl_version) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    norm,
                )
                sig_total += len(norm)
            counts["bibleml_signals"] = sig_total

            # 13. chiasms
            mcur.execute(
                "SELECT chiasm_id, book_no, ref, COALESCE(z,0.0), COALESCE(lift,0.0), COALESCE(n_units,0), COALESCE(units,'[]') "
                "FROM chiasms ORDER BY chiasm_id"
            )
            ch_rows = [
                (
                    int(r[0]), int(r[1]), r[2], float(r[3]), float(r[4]), int(r[5]),
                    r[6] if isinstance(r[6], str) else json.dumps(r[6], ensure_ascii=False),
                )
                for r in mcur.fetchall()
            ]
            sconn.executemany(
                "INSERT INTO chiasms (chiasm_id, book_no, ref, z, lift, n_units, units) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ch_rows,
            )
            counts["chiasms"] = len(ch_rows)

        finally:
            mconn.close()

        sconn.commit()
        sconn.execute("ANALYZE")
        sconn.execute("VACUUM")
        sconn.close()

        with open(db_path, "rb") as fin, gzip.open(out_gz, "wb", compresslevel=9) as fout:
            shutil.copyfileobj(fin, fout, length=1024 * 1024)

    return counts


def main() -> int:
    ap = argparse.ArgumentParser(description="Export bibleome-core-full.sqlite.gz")
    ap.add_argument("--out", default="dist/bibleome-core-full.sqlite.gz")
    args = ap.parse_args()
    counts = export_core_full(args.out)
    size_mb = os.path.getsize(args.out) / (1024 * 1024)
    print(json.dumps({"file": args.out, "size_mb": round(size_mb, 2), "rows": counts}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
