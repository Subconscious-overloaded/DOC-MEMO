# 00 — Project brief (summary)

> Source of truth: the client form (PI 2027 — DOC-MEMO, Télécom Physique Strasbourg /
> BRITSCH–HAGER–VU). This file is a working summary for the team; consult the original form
> for exact wording.

## One-liner

An **offline** assistant that extracts engineering knowledge (fields, decisions, action items)
from PDFs, Excel, PowerPoint and meeting recordings in **French and English**, with
**source traceability** (page / cell / slide / timestamp), **cross-source comparison**,
and **expert review** of discrepancies or uncertain results.

## Deliverables (from §3.1)

1. Offline tool: PDF/Excel/PPTX reading + FR/EN meeting transcription. Scanned-PDF scope agreed at R1.
2. Configurable extraction field list + annotated examples per source type (incl. decisions,
   action items, known disagreements).
3. Local interface: search, compare sources/revisions, record expert review outcomes;
   results link to original page/cell/slide/timestamp.
4. Offline demo on one partner machine: network-isolation test + setup/handover guide.
5. Academic deliverables: interim reports (ODF), slides (PDF), final report, poster, 2-min video.
   Two reviews in English.

## Success criteria (thresholds agreed at R1, §3.2)

| Metric | Assessment |
|---|---|
| Extraction quality/coverage | Precision & recall for doc/slide fields, meeting decisions, action items; FR/EN transcription checked on representative samples |
| Discrepancy detection | Known discrepancies found + false alerts on held-out examples, across sources and revisions |
| Expert workload / time saved | Review time recorded; same lookup/revision tasks with vs without prototype |
| Offline + traceability | **Zero outbound requests** in pilot test; page/cell/slide/timestamp references verified |

## Evaluation protocol (§3.3)

- R2: finalise annotated examples; split into dev/test; **related revisions stay in the same split**.
- Compare against a baseline built from simple rules or prompts.
- Transcription checked against hand-reviewed excerpts, both languages.
- Thresholds tuned on dev set, measured on test set.

## Out of scope (§3.4)

Cloud processing, model training, automatic regulatory certification.
Optional extensions (deferred): diagram interpretation, extra formats, fine-tuning,
second-domain transfer, larger-scale tests.

## Target machine (Appendix B)

- Single machine, offline, **≤ 96 GB VRAM**, **≤ 192 GB RAM**, **≤ 8 TB** local storage.
- Students pick how to parse, transcribe, extract and store (see `02-tech-stack.md`).
- R1: try the approach on the target machine with a small sample.

## Reviews & planning (Appendix C)

- R1 — 11 Feb 2027: pilot corpus, workflows, success criteria.
- R2 — Mar 2027: annotated examples final, baseline shown.
- R3 — 13 May 2027: first prototype (docs, slides, meeting audio).
- R4 — Oct 2027: open sources, compare, send discrepancy for review.
- R5 — Dec 2027: prototype vs baseline; fix main problems.
- R6 — Jan 2028: full offline demo + handover.

## Risks (Appendix D, as given by the client)

| Risk | Mitigation |
|---|---|
| Sensitive data | Confirm access/retention before import (incl. audio & transcripts); keep data offline; no sensitive material in public deliverables |
| Expert availability | Agree weekly expert time at R1; review the most pilot-relevant discrepancies first |
| Poor scan quality | Limit scanned PDFs to agreed samples; refer unreadable fields for review |
| Hallucinations / overconfidence | Link every result to its source; route uncertain/conflicting results to expert review |
| Scope creep | Agree corpus & workflows at R1; defer extensions until after pilot evaluation |

## Bibliography

Full list in the client form (§4, ~20 core references + ~50 extended). Most relevant for us:

- **Docling** (Livathinos 2025) — document conversion → our PDF/PPTX parser candidate.
- **whisper.cpp / WhisperX / French Whisper card** — transcription with timestamps.
- **pyannote community-1** — speaker diarization (access conditions apply).
- **SpreadsheetBench**, **OmniDocBench**, **GLM-OCR**, **MinerU2.5** — parsing/OCR benchmarks & alternatives.
- **Semantic entropy** (Farquhar 2024), **abstention survey** (Wen 2025), **structured uncertainty clarification** (Suri 2025) — uncertainty → expert review.
- **ANSSI RAG security recommendations (2026)** — offline/security checklist for the handover guide.
- **MLX LM / MLX-VLM / QLoRA** — only relevant for the optional fine-tuning follow-up (out of pilot scope).
