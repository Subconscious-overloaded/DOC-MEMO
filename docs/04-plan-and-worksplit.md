# 04 — Plan & work split (proposal for R1)

> To be agreed with supervisors and co-built by the team at R1. Hours are PI budget only
> (200 h/student, Feb → Jun 2027 ≈ 20 h/student/week). R4–R6 fall mostly in the PFE window.

## 1. Work split (3 students)

| Student | Owns | Key deliverables |
|---|---|---|
| **S1 — Documents** | Parsers (PDF/XLSX/PPTX), OCR scope, SourceUnit normalizer, doc/slide field extraction, evidence spans | Deliverable 1 (doc part), 2 (field list + annotated doc examples) |
| **S2 — Audio & meetings** | ASR pipeline (VAD/alignment/diarization), FR/EN QC, decisions & action-items extraction, transcript annotations | Deliverable 1 (audio part), 2 (meeting annotations) |
| **S3 — Platform & evaluation** | SQLite/LanceDB/FTS5, hybrid search, comparison engine, review queue, Web UI, evaluation harness + baseline, offline packaging | Deliverables 3, 4; eval protocol tooling |

Shared: R1 corpus definition, R2 annotation format, academic deliverables (rotating author),
code review on every PR.

Cross-training rule: each student can run and debug one component outside their own
(no single points of failure).

## 2. Timeline mapped to reviews

### Phase 0 — now → R1 (11 Feb 2027): ~60 h total
- [ ] Repo, env scaffolding, offline wheel vendoring (S3)
- [ ] Trial Docling + whisper.cpp + Qwen3 on a small public sample; then **on the target machine** (all)
- [ ] Draft field list (10–20 fields/doc type) + draft corpus proposal → R1 agreement
- [ ] Propose thresholds + annotation format → R1/R2 agreement
- **R1 exit criteria:** corpus agreed, fields agreed, thresholds proposed, target-machine trial done, work split signed.

### Phase 1 — R1 → R2 (Mar 2027): ~150 h total
- [ ] Parsers + normalizer producing SourceUnits from the real corpus (S1)
- [ ] ASR pipeline producing timestamped FR/EN transcripts (S2)
- [ ] SQLite schema + storage of units (S3)
- [ ] Annotation tooling (in-UI or script) + annotate dev/test sets; split keeping revisions together
- [ ] Baseline (plain prompts + rules) running on dev set
- **R2 exit criteria:** annotated examples final, baseline numbers shown, dev/test split frozen.

### Phase 2 — R2 → R3 (13 May 2027): ~180 h total
- [ ] Guided-JSON extraction for doc/slide fields with evidence spans + abstention (S1)
- [ ] Decisions/action items from transcripts (S2)
- [ ] Hybrid search + basic source viewer (S3)
- [ ] Eval harness v1: precision/recall on dev set; iterate prompts/models
- **R3 exit criteria:** end-to-end batch run on the pilot corpus; extraction visible in UI with locators.

### Phase 3 — R3 → R4 (Oct 2027, PFE window): ~150 h
- [ ] Comparison across sources/revisions; discrepancy engine (deterministic + LLM judge)
- [ ] Review queue: approve/correct/reject + outcome recording
- [ ] Deep links: open page/cell/slide/timestamp from every result
- **R4 exit criteria:** the full "find → open source → compare → flag discrepancy → review" flow demoed.

### Phase 4 — R4 → R5/R6: ~120 h + PFE
- [ ] Test-set measurement; fix main problems; time-saved study with the expert
- [ ] Network-isolation test + offline install bundle + handover/setup guide (ANSSI-aligned)
- [ ] Final report, poster, 2-min video (no sensitive data), reviews in English
- **R6 exit criteria:** full offline demo on partner machine; handover package delivered.

## 3. Working agreements

- Trunk-based: short-lived branches (`feat/…`, `fix/…`), small PRs, review before merge.
- Every architectural change → ADR update in `docs/decisions/`.
- Weekly 30-min team sync + written notes; supervisor checkpoints before each review.
- Definition of done for a component: works on target machine (or documented delta), has a
  smoke test, locator output verified, no secrets/data committed.
- Time tracking: simple shared sheet per student (feeds the "effort" honesty check and the final report).
