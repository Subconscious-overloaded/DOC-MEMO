# ADR-001 — Offline-first, batch-oriented architecture

- **Status:** proposed (pending R1)
- **Date:** 2026-12-10
- **Deciders:** student team (to be confirmed with supervisors at R1)

## Context

The client requires a pilot that runs on a single partner machine with **zero outbound
requests**, processes files in batches, and serves engineers through a local interface.
The brief explicitly excludes cloud processing and model training.

## Decision

1. Every runtime component (parsing, OCR, ASR, LLM, embeddings, storage, UI) runs locally on
   the target machine. No component may depend on an external service at runtime.
2. Model weights and dependencies are prepared on a connected machine, transferred, and
   checksummed; installation works from an offline bundle.
3. The system is **batch-first**: ingestion → processing → stored results. The UI reads the
   same store; it is not on the critical path of processing.
4. Offline compliance is *verified*, not assumed: the isolation test (outbound traffic blocked,
   zero connection attempts logged) is part of the deliverable-4 checklist, following the
   ANSSI RAG security recommendations.

## Consequences

- (+) Isolation test passes by design; no last-minute "remove the telemetry" work.
- (+) Batch-first simplifies orchestration (job table + workers, no message broker).
- (−) No interactive/real-time features (acceptable: the brief asks for batch + lookup UI).
- (−) Setup/handover must document the offline bundle process carefully (mitigation: script it).
