# 01 — Architecture

Status: **proposal for R1 discussion** — not yet agreed with supervisors.

## 1. Design principles

1. **Offline by construction.** Every component runs on the target machine. No component may
   call an external API; model weights are downloaded once during setup and bundled.
   The network-isolation test (deliverable 4) must pass by design, not by patching.
2. **Traceability first.** Every extracted value carries a *locator* into the original file
   (page + bounding box, sheet + cell range, slide number, audio time range). No locator ⇒
   the result is not shown as verified, only as a candidate.
3. **Uncertainty is a feature.** Extraction can answer `not_found` / `uncertain`; such results
   automatically enter the expert review queue (this is a pilot success criterion, not a nicety).
4. **Batches, not chat.** The core is a batch pipeline; the UI is a viewer/review tool on top.
   This keeps the 600 h budget focused on quality and traceability instead of interactive polish.
5. **Boring, replaceable parts.** Parsers, ASR, LLM, embeddings sit behind small interfaces so
   the team can swap one without rewriting the pipeline (e.g. Docling → MinerU, whisper.cpp →
   faster-whisper).

## 2. System overview

```
                        ┌────────────────────────────────────────────────────┐
                        │              Target machine (offline)              │
                        │                                                    │
 ingest folder ──► ① JOB QUEUE / ORCHESTRATOR (Python workers)               │
                        │                                                    │
                        │  ② PARSERS                 ③ AUDIO PIPELINE        │
                        │   PDF → Docling (+OCR)      VAD → ASR (FR/EN)      │
                        │   XLSX → openpyxl           → alignment → diarize  │
                        │   PPTX → python-pptx        → timestamped segments │
                        │            │                     │                 │
                        │            ▼                     ▼                 │
                        │        ④ NORMALIZER → SourceUnit stream            │
                        │        (unified text + locator per source type)    │
                        │            │                                       │
                        │            ▼                                       │
                        │        ⑤ EXTRACTION (local LLM, guided JSON)       │
                        │        doc/slide fields · decisions · action items │
                        │        + evidence spans + confidence/abstention    │
                        │            │                                       │
                        │            ▼                                       │
                        │        ⑥ STORE                                      │
                        │        SQLite (sources, units, extractions,         │
                        │                 comparisons, reviews, jobs)         │
                        │        LanceDB (embeddings) + FTS5 (keywords)       │
                        │            │                                       │
                        │            ▼                                       │
                        │        ⑦ COMPARISON / DISCREPANCY ENGINE            │
                        │        same field across sources & revisions        │
                        │        deterministic diff + LLM semantic check      │
                        │            │                                       │
                        │            ▼                                       │
                        │        ⑧ REVIEW QUEUE                               │
                        │        uncertain / conflicting → expert             │
                        │            │                                       │
                        │            ▼                                       │
                        │        ⑨ WEB UI (FastAPI + viewer)                  │
                        │        search · compare · open original source ·    │
                        │        record review outcome                        │
                        └────────────────────────────────────────────────────┘
                                     ▲
                        ⑩ EVALUATION HARNESS (offline, reads the same store)
                           annotated dev/test sets · precision/recall · baseline comparison
```

## 3. Components

### ① Ingestion & orchestration

- Watched **ingest folder**: drop a file (or a batch) in, it gets processed. No fancy upload UX.
- A simple job table in SQLite + a worker process pool is enough; no Redis/Celery/Kafka.
  Jobs: `parse → normalize → extract → index`, with status, retry and per-stage logs.
- File registry: every ingested file gets an ID, SHA-256, type, revision link
  (e.g. `spec_v1.pdf`, `spec_v2.pdf` of the same document) — revisions are first-class,
  because cross-revision comparison is a core requirement.

### ② Parsers

| Input | Tool | Output granularity |
|---|---|---|
| PDF (born-digital) | **Docling** | Text blocks, tables, page + bounding boxes |
| PDF (scanned) | Docling OCR backend (RapidOCR/Tesseract); scope agreed at R1 | same, OCR-flagged |
| Excel | **openpyxl** (values) + optional formula view | sheet, cell range, value |
| PowerPoint | **python-pptx** | slide, shape/text frame, table cell, speaker notes |
| Meeting audio | see ③ | timestamped segments |

Parsers must never throw away layout info: the locator is the product.

### ③ Audio pipeline

1. **VAD** (Silero or whisper.cpp's built-in) to segment.
2. **ASR**: Whisper **large-v3-turbo** via whisper.cpp (or faster-whisper), FR/EN, with
   word-level timestamps; language auto-detect per segment (mixed FR/EN meetings are realistic).
3. **Diarization**: pyannote community-1 (optional at R1; needed if "who decided what" matters).
4. Output: timestamped transcript segments with speaker labels → feed ④/⑤.
5. Quality control: glossary/hotword prompting for engineering terms; hand-reviewed excerpts
   per the evaluation protocol.

### ④ Normalizer — the `SourceUnit`

The pivot of the whole design. Everything downstream consumes one shape:

```jsonc
{
  "source_id": "src_017",           // file + revision
  "type": "pdf|cell|slide|audio",
  "locator": {                       // exact, clickable reference
    "page": 7, "bbox": [x0,y0,x1,y1],       // PDF
    "sheet": "Budget", "cells": "B2:F14",   // Excel
    "slide": 12, "shape": 3,                 // PPTX
    "start_s": 842.1, "end_s": 866.7         // audio
  },
  "text": "...",
  "lang": "fr|en|mixed",
  "extraction": "ocr|native|asr"
}
```

### ⑤ Extraction (the LLM part)

- Local LLM behind an OpenAI-compatible endpoint (see ADR-002), called with a **JSON schema**
  (guided/grammar-constrained decoding ⇒ syntactically valid output guaranteed).
- **Field list is configuration** (YAML/JSON per document type), agreed at R1 — deliverable 2.
  The LLM extracts each configured field and must return either a value **with an evidence
  span** (quote from the SourceUnit) or `not_found` / `uncertain` + reason.
- Meeting analysis: decisions & action items extracted from transcript segments; each carries
  the timestamp range and (if diarization is on) the speaker.
- Anti-hallucination posture (client risk table): no evidence span ⇒ result downgraded to
  candidate and routed to review. Optional cheap uncertainty signal: 2–3 sample self-consistency
  vote (semantic-entropy-lite); full semantic entropy only if time allows.

### ⑥ Storage

- **SQLite** as the single source of truth: files, source units, extractions, comparisons,
  reviews, jobs, annotations. One file, trivially backupable, zero-ops — right-sized for a
  single-machine pilot.
- **LanceDB** (embedded vector store) for embeddings of source units → semantic search.
- **FTS5** (built into SQLite) for keyword search. Hybrid retrieval = FTS5 + vector, merged.
- Embeddings: **BGE-M3** (strong FR+EN, runs on CPU/GPU, ~2 GB).

### ⑦ Comparison / discrepancy engine

- Group extractions by `(field_key, document_family, revision)`.
- **Deterministic layer**: exact/normalized value comparison (numbers with units, dates,
  enums) → hard conflicts.
- **Semantic layer**: LLM judge for "same meaning?" on text values → soft conflicts.
- Every conflict gets a severity + both sides' locators → review queue.
- This is also where "known discrepancies" from the annotated set are measured (R2+).

### ⑧ Review queue & UI (⑨)

- Web app: FastAPI backend, lightweight frontend (see ADR-005).
- Views: search (hybrid) · source browser (PDF.js page render, Excel grid, slide image,
  audio player synced to transcript) · comparison view (two sources/revisions side by side)
  · review queue (approve / correct / reject, with a free-text outcome — the outcome data
  feeds the "expert workload" metric).
- Every result row deep-links to the exact locator ("open original page/cell/slide/moment").

### ⑩ Evaluation harness

- Reads the same SQLite store; runs the annotated dev/test sets through the pipeline and the
  **baseline** (simple rules + plain prompting, no traceability machinery).
- Computes precision/recall per source type and task, discrepancy detection recall/false-alert
  rate, and records review-time measurements for the time-saved criterion.
- Lives in-repo from day one — the annotated data format is defined at R2, the harness before.

## 4. Data & confidentiality

- Pilot corpus stays on the target machine (or an offline laptop disk); `.gitignore` blocks
  `data/`, `corpus/`, `annotations/` and all document/audio extensions from ever being committed.
- Model weights: downloaded once on a connected machine, transferred to the target, checksummed.
  License check per model (all chosen models are permissive — see ADR-002).
- Retention/access for meeting audio confirmed with supervisors **before** R1 import (client risk table).

## 5. What we deliberately do NOT build (for the pilot)

- No user accounts/auth (single machine, local network) — localhost bind only.
- No fine-tuning, no automatic schema induction, no second domain.
- No advanced diagram/schematic interpretation (explicitly optional in the brief).
- No distributed processing, no Kubernetes, no cloud anything.
