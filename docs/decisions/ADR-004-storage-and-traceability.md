# ADR-004 — Storage & traceability: SQLite + LanceDB + FTS5

- **Status:** proposed
- **Date:** 2026-12-10

## Context

The pilot stores: file registry (with revisions), source units with locators, extractions with
evidence spans, comparisons, review outcomes, annotations and job state. Scale: pilot corpus
(tens of documents, a few hours of audio) — thousands to low millions of rows, single machine,
zero-ops preference. Traceability ("open the original page/cell/slide/moment") is a success
criterion, so locators must be first-class stored data, not recomputed on the fly.

## Decision

- **SQLite (WAL)** as the single relational store: `files`, `source_units`, `extractions`,
  `comparisons`, `reviews`, `annotations`, `jobs`. Locators stored as typed JSON per source
  type, validated by Pydantic on write.
- **LanceDB** (embedded, file-based) for BGE-M3 embeddings → semantic search. No server process.
- **FTS5** (SQLite built-in) for keyword search; hybrid retrieval = FTS5 + vector with a simple
  rank merge.
- No PostgreSQL, no Redis, no dedicated vector DB server: justified by pilot scale and the
  single-machine, handover-friendly constraint. Migration path documented if the pilot grows.

## Consequences

- (+) One backup file + one LanceDB directory = the whole state; trivial for handover.
- (+) Locator integrity enforced at the schema level ⇒ traceability criterion measurable.
- (−) Single-writer concurrency limit (fine for batch + light UI use; WAL helps readers).
- (−) If corpus scale grows 100×, revisit (Qdrant/Postgres+pgvector) — documented, not feared.
