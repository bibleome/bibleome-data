#!/usr/bin/env python3
"""Export verified OIA Schema v1 snapshots to bibleome-oia-zh.jsonl.gz."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
from typing import Any

from common import connect_mysql

_STRAY_SCRIPT_ZH_RE = re.compile(
    r"[\u3040-\u30ff\uac00-\ud7af\u0900-\u097f\u0980-\u09ff\u0c00-\u0c7f\u0400-\u04ff\u0e00-\u0e7f]+"
)
_STRAY_SCRIPT_EN_RE = re.compile(
    r"[\u0900-\u097f\u0980-\u09ff\u0c00-\u0c7f\u0400-\u04ff\u0e00-\u0e7f]+"
)


def _validate_oia(data: Any, lang: str) -> tuple[bool, list[str]]:
    try:
        from bibleome.oia import validate_oia_payload

        return validate_oia_payload(data, lang=lang)
    except Exception:
        pass

    errors: list[str] = []
    if not isinstance(data, dict):
        return False, ["root must be a JSON object"]
    for k in ("meta", "observations", "theses", "tensions", "glossary", "segments", "applications"):
        if k not in data:
            errors.append(f"missing top-level key: {k}")
    low = (lang or "").lower()
    pat = _STRAY_SCRIPT_ZH_RE if low.startswith("zh") else (_STRAY_SCRIPT_EN_RE if low.startswith("en") else None)
    if pat is not None:
        hits = list(dict.fromkeys(pat.findall(json.dumps(data, ensure_ascii=False))))
        if hits:
            errors.append(f"stray foreign-script tokens: {', '.join(hits[:5])}")
    return len(errors) == 0, errors


def export_oia_jsonl(out_gz: str, lang_filter: str = "zh-HK") -> dict[str, Any]:
    os.makedirs(os.path.dirname(os.path.abspath(out_gz)), exist_ok=True)

    mconn = connect_mysql()
    try:
        mcur = mconn.cursor()
        # Select highest prompt_ver (and latest ai_id) per (passage_id, lang) among verified active rows
        mcur.execute(
            """
            SELECT a.ai_id, a.passage_id, p.book_no, p.chapter, p.v_start, p.v_end,
                   a.lang, a.content, a.model, a.prompt_ver, a.citations_ok, a.created_at
            FROM passage_ai a
            JOIN passages p ON p.passage_id = a.passage_id
            WHERE a.kind = 'interpret'
              AND a.citations_ok = 1
              AND a.retired = 0
              AND a.lang = %s
            ORDER BY a.passage_id ASC, a.prompt_ver DESC, a.ai_id DESC
            """,
            (lang_filter,),
        )
        rows = mcur.fetchall()
    finally:
        mconn.close()

    dedup: dict[int, tuple[Any, ...]] = {}
    for r in rows:
        pid = int(r[1])
        if pid not in dedup:
            dedup[pid] = r

    exported = 0
    skipped: list[dict[str, Any]] = []
    with gzip.open(out_gz, "wt", encoding="utf-8", compresslevel=9) as fout:
        for pid in sorted(dedup.keys()):
            ai_id, passage_id, bno, ch, vs, ve, lang, raw_content, model, pver, cit_ok, created_at = dedup[pid]
            content = json.loads(raw_content) if isinstance(raw_content, str) else raw_content
            ok, errs = _validate_oia(content, lang=lang)
            if not ok:
                skipped.append({"passage_id": int(passage_id), "lang": lang, "errors": errs[:3]})
                continue
            rec = {
                "passage_id": int(passage_id),
                "book_no": int(bno),
                "chapter": int(ch),
                "v_start": int(vs),
                "v_end": int(ve),
                "lang": lang,
                "schema_ver": "v1",
                "model": str(model or "bibleome-oia"),
                "prompt_ver": int(pver or 0),
                "citations_ok": bool(cit_ok),
                "created_at": str(created_at),
                "content": content,
            }
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            exported += 1

    return {
        "file": out_gz,
        "lang": lang_filter,
        "candidates": len(dedup),
        "exported": exported,
        "skipped_count": len(skipped),
        "skipped": skipped,
        "size_mb": round(os.path.getsize(out_gz) / (1024 * 1024), 3),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Export verified OIA snapshots to JSONL.gz")
    ap.add_argument("--out", default="dist/bibleome-oia-zh.jsonl.gz")
    ap.add_argument("--lang", default="zh-HK")
    args = ap.parse_args()
    res = export_oia_jsonl(args.out, lang_filter=args.lang)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
