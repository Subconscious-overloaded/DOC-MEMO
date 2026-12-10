# ADR-002 — Local model serving: Ollama/vLLM + Qwen3 family

- **Status:** proposed (pending R1 target-machine trial)
- **Date:** 2026-12-10

## Context

We need a local LLM for (a) schema-guided field extraction, (b) meeting decision/action-item
extraction, (c) semantic comparison judging. Requirements: strong FR+EN, reliable structured
JSON output, long context (whole documents/transcripts), permissive license, fits ≤ 96 GB VRAM
alongside ASR and embedding models.

## Decision

- **Serving:** Ollama as primary (simplest offline ops, JSON-schema `format` parameter,
  OpenAI-compatible API). vLLM as alternative if batch throughput on the target machine
  demands it. Application code talks only to the OpenAI-compatible endpoint ⇒ swappable.
- **Primary model:** **Qwen3 32B** (FP8/AWQ, ~35–40 GB) — best-in-class structured-output
  reliability in its class per 2026 community benchmarks, native long context, Apache 2.0.
- **Speed alternative:** **Qwen3 30B-A3B** (MoE, ~18–22 GB) for bulk passes if throughput is
  the bottleneck; the 96 GB envelope allows both resident.
- **Fallback:** Llama 3.3 70B (license review needed) or Gemma 4 class if Qwen3 underperforms
  on FR technical text during the R1 trial.
- **Extraction contract:** every field extraction returns a value **with an evidence span**
  or `not_found`/`uncertain`; grammar-constrained decoding guarantees valid JSON; abstention
  wording informed by the abstention survey (Wen et al.) and clarification work (Suri et al.).

## Consequences

- (+) Guaranteed-valid JSON ⇒ no parser-failure retries in the pipeline.
- (+) Two-model residency option gives a quality/speed lever without hardware changes.
- (−) Model choice is deferred to the R1 trial — the pipeline must not hardcode model names
  (config-driven endpoint + model id).
- (−) Ollama/vLLM version drift on an offline machine: pin exact versions in the bundle.
