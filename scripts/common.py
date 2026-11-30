"""Shared helpers, allowlists, and SQLite DDL for Bibleome Open Data export scripts.

All database connection parameters are read strictly from environment variables:
  BIBLEOME_MYSQL_HOST
  BIBLEOME_MYSQL_PORT (default: 3306)
  BIBLEOME_MYSQL_USER
  BIBLEOME_MYSQL_PASSWORD
  BIBLEOME_MYSQL_DB   (default: bibleome)
"""

from __future__ import annotations

import os
from typing import Any

# Strictly allowlisted Public Domain / CC-BY / CC-BY-SA translations
CORE_TRANSLATIONS: dict[str, tuple[str, str, str, str, str, int]] = {
    # code: (name, lang, direction, license, source, is_original)
    "web": ("World English Bible", "en", "ltr", "Public Domain", "https://worldenglish.bible/", 0),
    "cut": ("和合本（繁體，1919）", "zh-HK", "ltr", "Public Domain", "Chinese Union Version 1919", 0),
    "wlc": ("Westminster Leningrad Codex", "he", "rtl", "CC BY 4.0 / Public Domain", "OpenScriptures MorphHB", 1),
    "sblgnt": ("OpenGNT Greek New Testament", "el", "ltr", "CC BY-SA 4.0", "OpenGNT", 1),
}

EXTRA_TRANSLATIONS: dict[str, tuple[str, str, str, str, str, int]] = {
    "kjv": ("King James Version (1769)", "en", "ltr", "Public Domain", "Public Domain", 0),
    "asv": ("American Standard Version (1901)", "en", "ltr", "Public Domain", "Public Domain", 0),
    "ylt": ("Young's Literal Translation (1898)", "en", "ltr", "Public Domain", "Public Domain", 0),
    "darby": ("Darby Bible Translation (1890)", "en", "ltr", "Public Domain", "Public Domain", 0),
    "bbe": ("Bible in Basic English (1965)", "en", "ltr", "Public Domain", "Public Domain", 0),
    "webster": ("Webster's Bible Translation (1833)", "en", "ltr", "Public Domain", "Public Domain", 0),
    "cus": ("和合本（簡體，1919）", "zh-CN", "ltr", "Public Domain", "Chinese Union Version 1919", 0),
    "chiunl": ("和合本（上帝版，1919）", "zh-HK", "ltr", "Public Domain", "Chinese Union Version 1919", 0),
    "lxx": ("Septuagint (LXX Greek OT)", "el", "ltr", "Public Domain", "Septuagint Public Domain", 1),
}

ALL_ALLOWED_TRANSLATIONS: set[str] = set(CORE_TRANSLATIONS) | set(EXTRA_TRANSLATIONS)

# Core SQLite DDL matching bibleome.schema.SQLITE_DDL + 3 computational research tables
CORE_SQLITE_DDL: list[str] = [
    """CREATE TABLE IF NOT EXISTS translations (
        code TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        lang TEXT NOT NULL,
        direction TEXT NOT NULL DEFAULT 'ltr',
        license TEXT NOT NULL DEFAULT 'Public Domain',
        source TEXT NOT NULL DEFAULT '',
        is_original INTEGER NOT NULL DEFAULT 0,
        metadata_json TEXT NOT NULL DEFAULT '{}'
    )""",
    """CREATE TABLE IF NOT EXISTS books (
        book_no INTEGER PRIMARY KEY,
        osis TEXT NOT NULL UNIQUE,
        testament TEXT NOT NULL,
        genre TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS book_names (
        book_no INTEGER NOT NULL,
        lang TEXT NOT NULL,
        name TEXT NOT NULL,
        short_name TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (book_no, lang)
    )""",
    """CREATE TABLE IF NOT EXISTS verses (
        translation TEXT NOT NULL,
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        text TEXT NOT NULL,
        PRIMARY KEY (translation, book_no, chapter, verse)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_verses_bcv ON verses(book_no, chapter, verse)",
    """CREATE TABLE IF NOT EXISTS words (
        word_id INTEGER PRIMARY KEY,
        source TEXT NOT NULL,
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        position INTEGER NOT NULL,
        surface TEXT NOT NULL,
        lemma TEXT NOT NULL DEFAULT '',
        strong_no TEXT NOT NULL DEFAULT '',
        morph TEXT NOT NULL DEFAULT '',
        translit TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_words_bcv ON words(book_no, chapter, verse, position)",
    "CREATE INDEX IF NOT EXISTS idx_words_strong ON words(strong_no)",
    """CREATE TABLE IF NOT EXISTS lexicon (
        strong_no TEXT PRIMARY KEY,
        original TEXT NOT NULL DEFAULT '',
        translit TEXT NOT NULL DEFAULT '',
        definition TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS cross_refs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_book INTEGER NOT NULL,
        from_ch INTEGER NOT NULL,
        from_v INTEGER NOT NULL,
        to_book INTEGER NOT NULL,
        to_ch INTEGER NOT NULL,
        to_v INTEGER NOT NULL,
        to_v_end INTEGER NOT NULL DEFAULT 0,
        votes INTEGER NOT NULL DEFAULT 1
    )""",
    "CREATE INDEX IF NOT EXISTS idx_xref_from ON cross_refs(from_book, from_ch, from_v)",
    """CREATE TABLE IF NOT EXISTS passages (
        passage_id INTEGER PRIMARY KEY,
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        v_start INTEGER NOT NULL,
        v_end INTEGER NOT NULL,
        n_verses INTEGER NOT NULL DEFAULT 1,
        method TEXT NOT NULL DEFAULT 'curated',
        title_json TEXT NOT NULL DEFAULT '{}',
        cut_score REAL DEFAULT 0.0,
        turning_verse INTEGER DEFAULT 0,
        cut_cue TEXT DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_passages_bc ON passages(book_no, chapter, v_start)",
    """CREATE TABLE IF NOT EXISTS verse_metrics (
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        loss REAL DEFAULT 0.0,
        loss_pct REAL DEFAULT 0.0,
        ctx_gap REAL DEFAULT 0.0,
        ctx_gap_pct REAL DEFAULT 0.0,
        xt_var REAL DEFAULT 0.0,
        xt_var_pct REAL DEFAULT 0.0,
        PRIMARY KEY (book_no, chapter, verse)
    )""",
    """CREATE TABLE IF NOT EXISTS term_glosses (
        strong_no TEXT NOT NULL,
        lang TEXT NOT NULL,
        book_no INTEGER NOT NULL DEFAULT 0,
        gloss TEXT NOT NULL,
        freq INTEGER NOT NULL DEFAULT 1,
        rank_no INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY (strong_no, lang, book_no, gloss)
    )""",
    """CREATE TABLE IF NOT EXISTS word_alignments (
        translation TEXT NOT NULL,
        word_id INTEGER NOT NULL,
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        strong_no TEXT NOT NULL DEFAULT '',
        span_text TEXT NOT NULL,
        span_start INTEGER NOT NULL DEFAULT 0,
        span_end INTEGER NOT NULL DEFAULT 0,
        src TEXT NOT NULL DEFAULT 'stat',
        PRIMARY KEY (translation, word_id)
    )""",
    """CREATE TABLE IF NOT EXISTS term_collisions (
        translation TEXT NOT NULL,
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        rendered_term TEXT NOT NULL,
        strongs TEXT NOT NULL,
        conf REAL NOT NULL DEFAULT 0.0,
        PRIMARY KEY (translation, book_no, chapter, verse, rendered_term)
    )""",
    """CREATE TABLE IF NOT EXISTS passage_oia (
        oia_id INTEGER PRIMARY KEY AUTOINCREMENT,
        passage_id INTEGER NOT NULL,
        lang TEXT NOT NULL,
        schema_ver TEXT NOT NULL DEFAULT 'v1',
        model TEXT NOT NULL DEFAULT 'external',
        content_json TEXT NOT NULL,
        citations_ok INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_oia_pid_lang ON passage_oia(passage_id, lang)",
    # Research computational layers
    """CREATE TABLE IF NOT EXISTS allusions (
        nt_book INTEGER NOT NULL,
        nt_ch INTEGER NOT NULL,
        nt_v INTEGER NOT NULL,
        ot_book INTEGER NOT NULL,
        ot_ch INTEGER NOT NULL,
        ot_v INTEGER NOT NULL,
        passage_id INTEGER DEFAULT 0,
        cos REAL DEFAULT 0.0,
        confirmed INTEGER NOT NULL DEFAULT 0
    )""",
    "CREATE INDEX IF NOT EXISTS idx_allusions_nt ON allusions(nt_book, nt_ch, nt_v)",
    "CREATE INDEX IF NOT EXISTS idx_allusions_ot ON allusions(ot_book, ot_ch, ot_v)",
    """CREATE TABLE IF NOT EXISTS bibleml_signals (
        id INTEGER PRIMARY KEY,
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        kind TEXT NOT NULL,
        sub TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT '',
        pos_start INTEGER DEFAULT 0,
        pos_end INTEGER DEFAULT 0,
        payload TEXT NOT NULL DEFAULT '{}',
        bl_version TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_signals_bcv ON bibleml_signals(book_no, chapter, verse)",
    """CREATE TABLE IF NOT EXISTS chiasms (
        chiasm_id INTEGER PRIMARY KEY,
        book_no INTEGER NOT NULL,
        ref TEXT NOT NULL,
        z REAL DEFAULT 0.0,
        lift REAL DEFAULT 0.0,
        n_units INTEGER DEFAULT 0,
        units TEXT NOT NULL DEFAULT '[]'
    )""",
]

ANCHORS_SQLITE_DDL: list[str] = [
    """CREATE TABLE IF NOT EXISTS verse_anchors (
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        a_book INTEGER NOT NULL,
        a_chapter INTEGER NOT NULL,
        a_verse INTEGER NOT NULL,
        level TEXT NOT NULL,
        cos REAL DEFAULT 0.0,
        via TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_anchors_src ON verse_anchors(book_no, chapter, verse)",
    "CREATE INDEX IF NOT EXISTS idx_anchors_dst ON verse_anchors(a_book, a_chapter, a_verse)",
    """CREATE TABLE IF NOT EXISTS word_alignments (
        translation TEXT NOT NULL,
        word_id INTEGER NOT NULL,
        book_no INTEGER NOT NULL,
        chapter INTEGER NOT NULL,
        verse INTEGER NOT NULL,
        strong_no TEXT NOT NULL DEFAULT '',
        span_text TEXT NOT NULL,
        span_start INTEGER NOT NULL DEFAULT 0,
        span_end INTEGER NOT NULL DEFAULT 0,
        src TEXT NOT NULL DEFAULT 'stat',
        PRIMARY KEY (translation, word_id)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_align_bcv ON word_alignments(translation, book_no, chapter, verse)",
]

ALLOWED_CORE_TABLES: set[str] = {
    "translations",
    "books",
    "book_names",
    "verses",
    "words",
    "lexicon",
    "cross_refs",
    "passages",
    "verse_metrics",
    "term_glosses",
    "word_alignments",
    "term_collisions",
    "passage_oia",
    "allusions",
    "bibleml_signals",
    "chiasms",
    "sqlite_sequence",
    "sqlite_stat1",
}

ALLOWED_ANCHOR_TABLES: set[str] = {
    "verse_anchors",
    "word_alignments",
    "sqlite_sequence",
    "sqlite_stat1",
}


def connect_mysql() -> Any:
    import pymysql

    host = os.environ.get("BIBLEOME_MYSQL_HOST")
    user = os.environ.get("BIBLEOME_MYSQL_USER")
    password = os.environ.get("BIBLEOME_MYSQL_PASSWORD")
    db = os.environ.get("BIBLEOME_MYSQL_DB", "bibleome")
    port = int(os.environ.get("BIBLEOME_MYSQL_PORT", "3306"))
    if not host or not user or password is None:
        raise RuntimeError(
            "Missing required MySQL environment variables: "
            "BIBLEOME_MYSQL_HOST, BIBLEOME_MYSQL_USER, BIBLEOME_MYSQL_PASSWORD"
        )
    return pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=db,
        charset="utf8mb4",
    )
