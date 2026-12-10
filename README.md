# DOC-MEMO

**An offline multimodal assistant for engineering knowledge.**

Engineering project (PI) 2027 — Télécom Physique Strasbourg, with BRITSCH / HAGER / VU.
Status: **design phase** — this repository currently contains documentation and architecture
decisions. No code yet.

## What it does

DOC-MEMO lets engineers find and verify engineering information across documents and meetings
**fully offline**, on a single machine:

- **Ingest** PDFs, Excel workbooks, PowerPoint decks and meeting recordings (French + English).
- **Extract** agreed fields from documents/slides; extract **decisions and action items** from meeting transcripts.
- **Trace** every result back to the original page, cell, slide or timestamp — the user can open the source and check.
- **Compare** sources and revisions; flag discrepancies and uncertain results to an **expert reviewer**.
- **Evaluate** against a simple baseline on a small annotated set (precision/recall, discrepancy detection, expert time saved).

Explicitly out of scope for the pilot: cloud processing, model training/fine-tuning,
automatic regulatory certification.

## Hard constraints

| Constraint | Value |
|---|---|
| Deployment | Single partner machine, **air-gapped** (zero outbound requests) |
| GPU memory | ≤ 96 GB VRAM |
| System RAM | ≤ 192 GB |
| Storage | ≤ 8 TB local |
| Languages | French and English (documents + audio) |
| Team / budget | 3 students × 200 h (PI), Feb → Jun 2027; possible PFE follow-up |

## Repository layout

```
DOC-MEMO/
├── README.md                 ← you are here
├── docs/
│   ├── 00-project-brief.md   ← client brief (summary + pointers)
│   ├── 01-architecture.md    ← system design: pipeline, components, data model
│   ├── 02-tech-stack.md      ← chosen libraries, models, serving, VRAM budget
│   ├── 03-feasibility.md     ← effort estimates, risks, mitigations, open questions
│   └── decisions/            ← architecture decision records (ADRs)
│       ├── ADR-001-offline-first.md
│       ├── ADR-002-model-serving.md
│       ├── ADR-003-document-parsing.md
│       ├── ADR-004-storage-and-traceability.md
│       └── ADR-005-ui.md
└── (code to come — see docs/04-plan-and-worksplit.md)
```

## Reading order

1. `docs/00-project-brief.md` — what the client asked for.
2. `docs/01-architecture.md` — how we plan to build it.
3. `docs/02-tech-stack.md` — which tools and models, and why.
4. `docs/03-feasibility.md` — can 3 students do this in 600 h? Risks.
5. `docs/decisions/` — the reasoning behind each key choice (update via ADRs).

## Milestones (from the brief)

| Review | Date | Goal |
|---|---|---|
| R1 | 11 Feb 2027 | Agree pilot corpus, workflows, success criteria |
| R2 | Mar 2027 | Annotated examples finalised; baseline performance shown |
| R3 | 13 May 2027 | First prototype: extraction from docs, slides, meeting audio |
| R4 | Oct 2027 | Source opening, comparison, discrepancy → review flow |
| R5 | Dec 2027 | Prototype vs baseline comparison; fix main issues |
| R6 | Jan 2028 | Full offline demo + handover (setup guide, academic materials) |

## Confidentiality

Pilot data (documents, recordings, transcripts, annotations) is **confidential** and never
committed to this repository (see `.gitignore`). Public deliverables (poster, video) are written
without sensitive data.
