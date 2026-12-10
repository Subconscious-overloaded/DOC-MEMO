# 02 — Tech stack & model choices

Status: **proposal for R1** — final choices to be validated on the target machine (R1 requires
a small-sample trial on the actual hardware).

## 1. Language & runtime

- **Python 3.11+** for the whole pipeline (best library coverage for Docling, openpyxl,
  python-pptx, faster-whisper, Pydantic).
- **uv** for environment/lockfile management (fast, reproducible; wheels vendored for offline
  install — see §6).
- Frontend: minimal JS (see ADR-005). No heavy build chain if avoidable.

## 2. Document parsing

| Need | Choice | Why | Fallback / alternative |
|---|---|---|---|
| PDF → structured text/tables + bounding boxes | **Docling** (IBM, open source) | Purpose-built for RAG ingestion; keeps layout, tables, reading order; page+bbox locators; active project (ref [5] in brief) | MinerU2.5 (ref [7]) — heavier VLM-based, better on hard scans; GLM-OCR (ref [6]) — OCR-only upgrade path |
| Scanned PDF OCR | Docling's OCR backend (**RapidOCR** or Tesseract) | Offline, CPU-friendly, good enough for agreed samples | GLM-OCR if scan quality demands it (decide at R1 per client's "agree which scanned PDFs") |
| Excel | **openpyxl** | Cell-level access = exact cell locators; reads values + formulas | pandas for bulk tabular views in UI only |
| PowerPoint | **python-pptx** | Slide/shape/table/notes access with slide numbers | LibreOffice headless → PDF/image for the UI viewer |

Benchmark references for calibration: **OmniDocBench** (PDF parsing), **SpreadsheetBench**
(spreadsheet manipulation — informs how hard our Excel tasks should be).

## 3. Audio

| Need | Choice | Why | Alternative |
|---|---|---|---|
| ASR FR/EN + word timestamps | **whisper.cpp** (ref [12]) with `large-v3-turbo` (GGUF) | C/C++, CPU+GPU, mature, tiny footprint, offline; turbo model = fast enough for batch | **faster-whisper** (CTranslate2) — easier Python integration, similar speed; pick one at R1 after target-machine trial |
| Long-form alignment | WhisperX-style forced alignment (ref [13]) | Accurate segment boundaries for "open the moment" links | whisper.cpp's own word timestamps may suffice |
| VAD | **Silero VAD** | Tiny, offline, robust | built-in whisper.cpp VAD |
| Diarization (optional) | **pyannote community-1** | Best open diarization; "who said it" strengthens action-item extraction | Skip at R1 if access conditions are a blocker; record it as a decision |
| FR quality check | French Whisper fine-tune card (ref [14]) as *evaluator* reference, not necessarily as pipeline model | Québec French study shows multilingual Whisper drifts on French | hotword/glossary prompting first |

VRAM note: large-v3-turbo ≈ 6 GB — trivial on the target.

## 4. LLM (extraction, comparison, judging)

Serving: **Ollama** (primary recommendation for the pilot) or **vLLM** if batch throughput
matters on the target hardware. Both expose OpenAI-compatible APIs and support
**JSON-schema-constrained output** (guaranteed valid JSON — critical for the extraction step).

Model shortlist (all open-weight, permissive licenses, FR+EN capable):

| Candidate | Size (quant) | Fit | Notes |
|---|---|---|---|
| **Qwen3 32B (FP8/AWQ)** | ~35–40 GB | ✅ primary candidate | Strong structured-output/tool-call reliability at this class (best-in-class JSON adherence in 2026 community benchmarks); native 128K context helps long docs & transcripts |
| Qwen3 30B-A3B (MoE) | ~18–22 GB | ✅ speed option | 3B active params ⇒ very fast; quality near 30B class; great for high-volume batch passes |
| Llama 3.3 70B (Q4/FP8) | ~40–78 GB | ⚠️ backup | Strong general FR/EN, but weaker structured output than Qwen3 at equal size and heavier; license terms to review |
| Gemma 4 27B-A?B | ~18 GB | ⚠️ backup | Fine structured output via grammar constraints; watch thinking-mode routing quirks |

**Decision rule for R1:** run the same 20–30 extraction prompts (FR + EN, doc + transcript)
through Qwen3 32B and Qwen3 30B-A3B on the target machine; pick on quality × throughput.
The 96 GB VRAM envelope means we can even keep **two** models resident (e.g. 32B for hard
fields, 30B-A3B for bulk passes) — a nice-to-have, not a requirement.

Supporting models:

| Need | Choice | Notes |
|---|---|---|
| Embeddings (FR/EN) | **BGE-M3** | Multilingual, dense+sparse, ~2 GB, runs fine on CPU |
| Uncertainty | Self-consistency sampling (2–3 votes) on extracted values; abstention prompt design per Wen et al. (ref [16]) | Semantic entropy (ref [15]) = optional stretch; Suri et al. (ref [17]) inspires the "ask the expert" routing |
| Baseline (for comparison) | Same LLM with plain prompting + simple regex/rule extraction, no traceability | Required by §3.3 — keep it deliberately simple and frozen |

## 5. Storage & retrieval

| Need | Choice | Why |
|---|---|---|
| Relational store | **SQLite** (WAL mode) | Zero-ops, single file, perfect for one machine; jobs, sources, units, extractions, reviews, annotations |
| Full-text search | **FTS5** (SQLite built-in) | Keyword search, no extra service |
| Vector search | **LanceDB** (embedded) | No server process; file-based; good enough for pilot-scale corpora. (Qdrant/Chroma only if we outgrow it — unlikely.) |
| Hybrid retrieval | FTS5 + vector, simple rank merge | Enough for the lookup tasks in the evaluation |

## 6. Offline packaging & the isolation test

- All dependencies vendored: Python wheels (`uv pip download`), model weights, OCR data,
  frontend assets → an **offline install bundle** on a USB/disk, installed on the target.
- Setup script runs with network disabled; the **network-isolation test** (deliverable 4):
  run the full pipeline on a sample with outbound traffic blocked (firewall rule / no NIC link)
  and assert zero attempts (log + tcpdump evidence for the handover guide).
- Security posture follows the **ANSSI RAG recommendations** (ref [4]): least privilege,
  no telemetry, input sanitization, documented data flows — feeds directly into the handover guide.

## 7. VRAM / RAM budget (target ≤ 96 GB VRAM)

| Component | VRAM (approx) |
|---|---|
| LLM Qwen3 32B FP8 + KV cache (32K ctx, batch 1–4) | 40–50 GB |
| ASR whisper large-v3-turbo | 6 GB |
| Embeddings BGE-M3 | 2 GB (or CPU) |
| Diarization pyannote | 2–4 GB (or CPU) |
| Headroom (batching, second model, spikes) | ~30 GB |
| **Total** | **≈ 50–65 GB → fits with margin** |

System RAM 192 GB: comfortable (Docling parsing, LibreOffice conversions, OCR all fit easily).
Storage 8 TB: corpus + weights + indexes ≪ 1 TB for pilot scale.

## 8. Licensing check (all permissive — verify again at R1)

- Docling: MIT · python-pptx/openpyxl: MIT · whisper.cpp: MIT · faster-whisper: MIT/BSL (check)
- Whisper large-v3-turbo weights: MIT (per OpenAI model card) · pyannote community-1: check access
  conditions & license (ref [13] says conditions apply — flag at R1)
- Qwen3: Apache 2.0 · BGE-M3: MIT · Llama 3.3: community license (review if used)
- GLM-OCR: weights MIT, repo Apache 2.0 (if used)
