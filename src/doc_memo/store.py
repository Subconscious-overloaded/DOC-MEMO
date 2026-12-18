"""SQLite store: files, source units, extractions, comparisons, reviews, jobs.

One file, zero-ops (ADR-004). WAL mode so the UI can read while a batch writes.
Locators are stored as validated JSON (see models.Locator).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import FieldExtraction, SourceType, SourceUnit

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id          TEXT PRIMARY KEY,          -- e.g. 'src_017'
    path        TEXT NOT NULL,             -- original file path (on this machine)
    sha256      TEXT NOT NULL,
    source_type TEXT NOT NULL,             -- pdf|excel|powerpoint|audio
    title       TEXT,
    revision_of TEXT REFERENCES files(id), -- cross-revision comparison (core requirement)
    revision_label TEXT,                   -- e.g. 'v2', '2027-03-01'
    ingested_at TEXT NOT NULL,
    meta        TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS source_units (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id   TEXT NOT NULL REFERENCES files(id),
    type        TEXT NOT NULL,
    locator     TEXT NOT NULL,             -- JSON (Locator model)
    text        TEXT NOT NULL,
    lang        TEXT NOT NULL DEFAULT 'unknown',
    extraction  TEXT NOT NULL DEFAULT 'native',
    meta        TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_units_source ON source_units(source_id);

CREATE TABLE IF NOT EXISTS extractions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id       TEXT NOT NULL REFERENCES files(id),
    field_key       TEXT NOT NULL,
    status          TEXT NOT NULL,          -- ok|not_found|uncertain
    value           TEXT,                   -- JSON-encoded value
    evidence        TEXT NOT NULL DEFAULT '[]',  -- JSON list of Evidence
    uncertain_reason TEXT,
    model           TEXT,
    prompt_version  TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_extr_field ON extractions(field_key);
CREATE INDEX IF NOT EXISTS idx_extr_source ON extractions(source_id);

CREATE TABLE IF NOT EXISTS comparisons (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    field_key   TEXT NOT NULL,
    left_id     TEXT NOT NULL,             -- extraction id
    right_id    TEXT NOT NULL,             -- extraction id
    kind        TEXT NOT NULL,             -- identical|conflict|uncertain
    detail      TEXT NOT NULL DEFAULT '{}',-- JSON: values, semantic-judge result
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_type    TEXT NOT NULL,          -- 'extraction'|'comparison'
    subject_id      TEXT NOT NULL,
    outcome         TEXT NOT NULL,          -- approved|corrected|rejected|needs_data
    corrected_value TEXT,                   -- JSON when outcome=corrected
    comment         TEXT,
    reviewer        TEXT,
    review_seconds  REAL,                   -- feeds the 'expert workload' metric (§3.2)
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,             -- ingest|extract|compare|embed
    payload     TEXT NOT NULL DEFAULT '{}',
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending|running|done|failed
    error       TEXT,
    attempts    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


class Store:
    def __init__(self, db_path: str | Path):
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    # ── files ────────────────────────────────────────────────────────────

    def register_file(
        self,
        path: Path,
        source_type: SourceType,
        title: str | None = None,
        revision_of: str | None = None,
        revision_label: str | None = None,
        meta: dict | None = None,
    ) -> str:
        digest = sha256_file(path)
        # idempotent: same content + type ⇒ same file id
        row = self.conn.execute(
            "SELECT id FROM files WHERE sha256=? AND source_type=?", (digest, source_type.value)
        ).fetchone()
        if row:
            return row["id"]
        file_id = f"src_{digest[:12]}"
        self.conn.execute(
            "INSERT INTO files (id, path, sha256, source_type, title, revision_of,"
            " revision_label, ingested_at, meta) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                file_id, str(path), digest, source_type.value, title, revision_of,
                revision_label, _now(), json.dumps(meta or {}),
            ),
        )
        self.conn.commit()
        return file_id

    def list_files(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM files ORDER BY ingested_at").fetchall()

    # ── source units ─────────────────────────────────────────────────────

    def add_units(self, units: list[SourceUnit]) -> list[int]:
        ids = []
        for u in units:
            cur = self.conn.execute(
                "INSERT INTO source_units (source_id, type, locator, text, lang, extraction, meta)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    u.source_id, u.type.value, u.locator.model_dump_json(), u.text,
                    u.lang, u.extraction.value, json.dumps(u.meta),
                ),
            )
            ids.append(cur.lastrowid)
        self.conn.commit()
        return ids

    def units_for(self, source_id: str) -> list[SourceUnit]:
        rows = self.conn.execute(
            "SELECT * FROM source_units WHERE source_id=? ORDER BY id", (source_id,)
        ).fetchall()
        return [
            SourceUnit(
                id=r["id"], source_id=r["source_id"], type=r["type"],
                locator=json.loads(r["locator"]), text=r["text"], lang=r["lang"],
                extraction=r["extraction"], meta=json.loads(r["meta"]),
            )
            for r in rows
        ]

    # ── extractions ──────────────────────────────────────────────────────

    def add_extraction(self, e: FieldExtraction) -> int:
        cur = self.conn.execute(
            "INSERT INTO extractions (source_id, field_key, status, value, evidence,"
            " uncertain_reason, model, prompt_version, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                e.source_id, e.field_key, e.status.value,
                json.dumps(e.value, ensure_ascii=False) if e.value is not None else None,
                json.dumps([ev.model_dump() for ev in e.evidence], ensure_ascii=False),
                e.uncertain_reason, e.model, e.prompt_version, _now(),
            ),
        )
        self.conn.commit()
        return cur.lastrowid

    def extractions_for(self, field_key: str | None = None) -> list[sqlite3.Row]:
        if field_key:
            return self.conn.execute(
                "SELECT * FROM extractions WHERE field_key=? ORDER BY id", (field_key,)
            ).fetchall()
        return self.conn.execute("SELECT * FROM extractions ORDER BY id").fetchall()

    # ── jobs ─────────────────────────────────────────────────────────────

    def enqueue(self, kind: str, payload: dict) -> int:
        cur = self.conn.execute(
            "INSERT INTO jobs (kind, payload, status, created_at, updated_at) VALUES (?,?,?,?,?)",
            (kind, json.dumps(payload), "pending", _now(), _now()),
        )
        self.conn.commit()
        return cur.lastrowid

    def next_job(self) -> sqlite3.Row | None:
        row = self.conn.execute(
            "SELECT * FROM jobs WHERE status='pending' ORDER BY id LIMIT 1"
        ).fetchone()
        if row:
            self.conn.execute(
                "UPDATE jobs SET status='running', updated_at=? WHERE id=?", (_now(), row["id"])
            )
            self.conn.commit()
            return self.conn.execute(  # return the post-update state
                "SELECT * FROM jobs WHERE id=?", (row["id"],)
            ).fetchone()
        return None

    def finish_job(self, job_id: int, status: str, error: str | None = None) -> None:
        self.conn.execute(
            "UPDATE jobs SET status=?, error=?, updated_at=? WHERE id=?",
            (status, error, _now(), job_id),
        )
        self.conn.commit()
