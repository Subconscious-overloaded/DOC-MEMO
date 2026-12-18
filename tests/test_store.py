"""Tests for the SQLite store — no external services needed."""

from pathlib import Path

import pytest

from doc_memo.models import (
    AudioLocator,
    Evidence,
    FieldExtraction,
    FieldStatus,
    Locator,
    SourceType,
    SourceUnit,
)
from doc_memo.store import Store


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "test.sqlite3")
    yield s
    s.close()


@pytest.fixture
def sample_file(tmp_path: Path) -> Path:
    f = tmp_path / "sample.txt"
    f.write_text("hello")
    return f


class TestFiles:
    def test_register_and_idempotency(self, store: Store, sample_file: Path):
        id1 = store.register_file(sample_file, SourceType.PDF)
        id2 = store.register_file(sample_file, SourceType.PDF)
        assert id1 == id2  # same content ⇒ same id (dedup by sha256)

    def test_revision_link(self, store: Store, tmp_path: Path):
        v1, v2 = tmp_path / "v1.pdf", tmp_path / "v2.pdf"
        v1.write_bytes(b"rev1")
        v2.write_bytes(b"rev2")
        id1 = store.register_file(v1, SourceType.PDF, revision_label="v1")
        id2 = store.register_file(v2, SourceType.PDF, revision_of=id1, revision_label="v2")
        row = store.conn.execute("SELECT revision_of FROM files WHERE id=?", (id2,)).fetchone()
        assert row["revision_of"] == id1


class TestUnits:
    def test_add_and_fetch(self, store: Store, sample_file: Path):
        fid = store.register_file(sample_file, SourceType.AUDIO)
        u = SourceUnit(
            source_id=fid,
            type=SourceType.AUDIO,
            locator=Locator(audio=AudioLocator(start_s=1.0, end_s=2.5)),
            text="décision validée",
            lang="fr",
        )
        ids = store.add_units([u])
        fetched = store.units_for(fid)
        assert len(fetched) == 1
        assert fetched[0].id == ids[0]
        assert fetched[0].text == "décision validée"
        assert fetched[0].locator.audio.end_s == 2.5


class TestExtractions:
    def test_roundtrip(self, store: Store, sample_file: Path):
        fid = store.register_file(sample_file, SourceType.PDF)
        e = FieldExtraction(
            source_id=fid,
            field_key="pressure_rating",
            status=FieldStatus.OK,
            value=16,
            evidence=[Evidence(source_unit_id="1", quote="16 bar")],
        )
        eid = store.add_extraction(e)
        rows = store.extractions_for("pressure_rating")
        assert len(rows) == 1
        assert rows[0]["id"] == eid
        assert rows[0]["status"] == "ok"


class TestJobs:
    def test_enqueue_next_finish(self, store: Store):
        jid = store.enqueue("ingest", {"path": "x.pdf"})
        job = store.next_job()
        assert job["id"] == jid
        assert job["status"] == "running"
        assert store.next_job() is None  # no other pending
        store.finish_job(jid, "done")
        row = store.conn.execute("SELECT status FROM jobs WHERE id=?", (jid,)).fetchone()
        assert row["status"] == "done"
