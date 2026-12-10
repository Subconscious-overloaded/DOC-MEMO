# 03 — Feasibility, risks & open questions

## 1. Is 600 student-hours enough?

3 students × 200 h ≈ **600 h** over the PI window (Feb → Jun 2027, ~20 h/student/week).
Rough effort model for the pilot (±40%):

| Workstream | Estimate (h) | Notes |
|---|---|---|
| Repo, env, offline packaging scaffolding | 30 | uv, wheel vendoring, install script |
| PDF/XLSX/PPTX parsers + SourceUnit normalizer | 90 | Docling/openpyxl/python-pptx integration; locators |
| Audio pipeline (ASR + VAD + alignment; diarization optional) | 80 | whisper.cpp/faster-whisper integration |
| Extraction layer (schemas, guided JSON, prompts, abstention) | 100 | the hardest quality work; FR+EN prompting |
| Meeting decisions/action-items extraction | 50 | on top of transcript pipeline |
| Storage + hybrid retrieval | 40 | SQLite schema, LanceDB, FTS5 |
| Comparison/discrepancy engine | 60 | deterministic + LLM judge |
| Web UI (search, source viewer, compare, review queue) | 120 | biggest single chunk; keep it utilitarian |
| Evaluation harness + baseline + annotated data tooling | 60 | data format, dev/test split, metrics |
| Target-machine trial, isolation test, handover guide | 40 | R1 trial + R6 demo prep |
| Reports, slides, poster, video, reviews (academic) | 60 | distributed across the term |
| **Total** | **≈ 730 h** | **~20% over budget** |

**Conclusion: feasible but tight.** The overrun is absorbed by:

- Cutting UI polish (utilitarian tables, no design work) — already assumed.
- Deferring diarization to "optional" (saves ~25 h) unless experts need speaker attribution.
- Reusing Docling's defaults instead of tuning; limiting scanned-PDF scope (client allows this).
- The PFE follow-up (5–6 months) is the natural pressure valve for anything that slips —
  R4–R6 fall in the PFE window anyway, so PI-scope slippage is partially recoverable.

**Biggest schedule risks:** (a) extraction quality on FR technical text, (b) UI time overrun,
(c) annotation time competing with engineering time. Mitigations in §3.

## 2. Technical feasibility by requirement

| Requirement | Feasible? | Confidence | Comment |
|---|---|---|---|
| Offline PDF/Excel/PPTX reading | Yes | High | Mature open-source tools; Docling is exactly this |
| FR/EN meeting transcription offline | Yes | High | whisper large-v3-turbo is strong; FR technical vocab needs glossary prompting + hand-checked excerpts (client's protocol already assumes this) |
| Field extraction with traceability | Yes | Medium-high | Guided-JSON + evidence spans is the right pattern; quality depends on model choice + prompt iteration → R1 trial on target machine decides |
| Decisions/action items from transcripts | Yes | Medium | Well-trodden task, but recall on real messy meetings is the risk; annotated set size matters |
| Discrepancy detection across sources/revisions | Partially | Medium | Deterministic diffs are reliable; *semantic* conflicts will have false alerts → that's exactly what the metric measures; thresholds tuned on dev set |
| Expert-review routing for uncertainty | Yes | High | Abstention + review queue is straightforward engineering |
| Zero outbound requests | Yes | High | Everything chosen is local; enforce via firewall test, not trust |
| 96 GB VRAM / 192 GB RAM / 8 TB | Yes | High | Budget ≈ 50–65 GB VRAM (see 02-tech-stack §7) |
| Compare vs baseline, report metrics | Yes | High | Harness designed in from day one |

**Verdict: the pilot as specified is achievable offline on the target hardware within the
student budget, provided scope discipline holds** (no diagrams, no fine-tuning, no second domain).

## 3. Risks & mitigations (beyond the client's list)

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-A | Extraction quality on FR engineering text below agreed threshold | Med | High | R1 trial with real corpus samples *before* committing; prompt/glossary iteration; model swap path (32B ↔ 30B-A3B ↔ 70B); abstention keeps bad results out of "verified" |
| R-B | Annotated dataset too small → metrics unreliable | Med | High | Agree minimum set sizes at R1/R2 with supervisors; use dev/test split discipline; related revisions in same split (client rule); synthetic-augment only with supervisor sign-off |
| R-C | UI eats the budget | Med | Med | Timebox UI at 120 h; ship thin vertical slices (search → viewer → review); reuse a component library; no custom design |
| R-D | Mixed FR/EN meetings break language detection | Med | Med | Segment-level lang ID; "mixed" as a first-class SourceUnit lang; hand-check excerpts per protocol |
| R-E | Diarization access/license blocks (pyannote conditions) | Low | Med | Treat diarization as optional at R1; action items can carry speaker="unknown" initially |
| R-F | Scanned PDF quality poor | Med | Low | Client already scopes this down; OCR-flag + route to review |
| R-G | Target machine differs from dev machines (drivers, CUDA, Ollama/vLLM support) | Med | Med | R1 explicitly requires a target-machine trial; dev on similar-spec hardware; containerize if drivers allow (check with TPS IT) |
| R-H | Scope creep (diagrams, more formats, fine-tuning) | High | Med | Client's own mitigation: defer all extensions until after pilot evaluation; ADR process in this repo |
| R-I | Expert time unavailable → review queue untested | Med | Med | Agree weekly expert hours at R1 (client mitigation); simulate reviews internally as fallback |
| R-J | Confidentiality breach via repo/deliverables | Low | High | .gitignore blocks data by extension; pre-commit check; public deliverables reviewed against corpus |

## 4. Open questions for R1 (with supervisors)

1. **Domain & corpus**: which engineering domain, and the approved file set (target: 20–50 docs,
   3–6 meetings, 2–3 revision pairs)? Who signs off "representative"?
2. **Field list**: draft 10–20 fields per document type for R1 agreement (deliverable 2).
3. **Scanned PDFs**: which ones, and what quality bar counts as "readable"?
4. **Thresholds**: propose precision/recall floors per task (e.g. fields P/R ≥ 0.8 on test set,
   discrepancy recall ≥ 0.7 with false-alert rate ≤ 0.2 — numbers to negotiate).
5. **Expert hours**: how many h/week, and which review categories matter most?
6. **Diarization**: needed for action items ("who owns this"), or nice-to-have?
7. **Target machine access**: when can we trial on it? GPU model/driver baseline? Container policy?
8. **Annotation tooling**: acceptable to build a small in-UI annotation view (serves double duty
   as the review queue) instead of external tools?
9. **Baseline definition**: confirm "simple rules or prompts" — propose frozen plain-prompt
   extraction + regex rules, no traceability, same LLM.
10. **Data retention**: deletion/return policy for audio & transcripts after R6.

## 5. Decision log

Key choices are recorded as ADRs in `docs/decisions/`. Anything that changes after R1
agreement gets a new/updated ADR with date and rationale — this is also the seed material
for the final report's "design decisions" section.
