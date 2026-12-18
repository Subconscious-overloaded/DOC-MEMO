"""Extraction engine: SourceUnits + field specs → FieldExtraction with evidence.

Pattern (ADR-002, docs/01 §3⑤):
  1. Build a JSON schema from the configured FieldSpec list.
  2. Call the local OpenAI-compatible endpoint with grammar-constrained output
     (`response_format=json_schema`) ⇒ syntactically valid JSON guaranteed.
  3. The model must return, per field: value OR not_found/uncertain + reason, and for
     every value at least one *evidence quote* copied verbatim from the provided text.
  4. We verify the quotes actually appear in the source (anti-hallucination check).
     A quote that doesn't match downgrades the result to 'uncertain' → review queue.

The LLM is config-driven (config.llm) — swap Ollama ↔ vLLM ↔ model without code changes.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .config import FieldSpec, LLMConfig
from .models import (
    Evidence,
    ExtractionMethod,
    FieldExtraction,
    FieldStatus,
    SourceType,
)

PROMPT_VERSION = "v0.1"

SYSTEM_PROMPT = """You are an information-extraction engine for engineering documents \
and meeting transcripts (French and English).

Rules:
1. Extract ONLY what is explicitly stated in the provided text. Never infer, never use \
outside knowledge.
2. For each requested field, respond with status "ok" (value found), "not_found" (the text \
does not contain it), or "uncertain" (partially stated, ambiguous, or conflicting).
3. Every "ok" value MUST include at least one evidence quote: an exact, verbatim substring \
of the provided text that supports the value. Copy it character-for-character.
4. Keep values in their original unit and language. Do not convert units.
5. Respond with JSON only, matching the given schema."""

_FIELD_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok", "not_found", "uncertain"]},
        "value": {},  # filled per field type below
        "evidence_quotes": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Verbatim quotes from the source text supporting the value",
        },
        "uncertain_reason": {"type": ["string", "null"]},
    },
    "required": ["status", "evidence_quotes"],
}


def _typed_schema(spec: FieldSpec) -> dict[str, Any]:
    base = json.loads(json.dumps(_FIELD_RESULT_SCHEMA))  # deep copy
    t = spec.type
    if t == "number":
        base["properties"]["value"] = {"type": ["number", "null"]}
    elif t == "boolean":
        base["properties"]["value"] = {"type": ["boolean", "null"]}
    elif t == "enum":
        base["properties"]["value"] = {
            "type": ["string", "null"],
            "enum": [*(spec.enum_values or []), None],
        }
    else:  # string, date
        base["properties"]["value"] = {"type": ["string", "null"]}
    if spec.unit:
        base["properties"]["value"] = {
            **(base["properties"]["value"] or {}),
            "description": f"numeric value in {spec.unit}" if t == "number" else None,
        }
    return base


def build_extraction_schema(field_specs: list[FieldSpec]) -> dict[str, Any]:
    """Top-level schema: {field_key: FieldResult} for the fields that apply to a source."""
    return {
        "type": "object",
        "properties": {
            spec.key: _typed_schema(spec) for spec in field_specs
        },
        "required": list(spec_key_list(field_specs)),
    }


def spec_key_list(field_specs: list[FieldSpec]) -> list[str]:
    return [s.key for s in field_specs]


def _fields_for(source_type: SourceType, specs: list[FieldSpec]) -> list[FieldSpec]:
    return [s for s in specs if source_type.value in s.applies_to]


def _normalize_quote(q: str) -> str:
    return re.sub(r"\s+", " ", q).strip().lower()


def _quote_found(quote: str, text: str) -> bool:
    """Verbatim check modulo whitespace/case — evidence must really be in the source."""
    return _normalize_quote(quote) in _normalize_quote(text)


class Extractor:
    def __init__(self, llm: LLMConfig):
        from openai import OpenAI  # lazy

        self.llm = llm
        self.client = OpenAI(base_url=llm.base_url, api_key=llm.api_key, timeout=llm.timeout_s)

    def extract(
        self,
        source_id: str,
        chunks: list[tuple[str, str]],  # (source_unit_id, text)
        field_specs: list[FieldSpec],
        source_type: SourceType,
        unit_locator_by_id: dict[str, Any] | None = None,
    ) -> list[FieldExtraction]:
        """Run extraction over the given chunks. One LLM call per chunk (batch-friendly)."""
        applicable = _fields_for(source_type, field_specs)
        if not applicable or not chunks:
            return []
        schema = build_extraction_schema(applicable)
        results: list[FieldExtraction] = []

        for unit_id, text in chunks:
            user_prompt = (
                f"Source type: {source_type.value}\n"
                f"Fields to extract (JSON keys): {', '.join(s.key for s in applicable)}\n\n"
                f"--- SOURCE TEXT (id={unit_id}) ---\n{text}\n--- END SOURCE TEXT ---\n\n"
                "Return one result object per field key."
            )
            raw = self._call(schema, user_prompt)
            results.extend(self._validate(source_id, unit_id, applicable, raw, text))
        return results

    def _call(self, schema: dict, user_prompt: str) -> dict:
        resp = self.client.chat.completions.create(
            model=self.llm.model,
            temperature=self.llm.temperature,
            max_tokens=self.llm.max_tokens,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format={  # grammar-constrained decoding (Ollama format / vLLM guided_json)
                "type": "json_schema",
                "json_schema": {"name": "extraction", "schema": schema, "strict": True},
            },
        )
        return json.loads(resp.choices[0].message.content)

    def _validate(
        self,
        source_id: str,
        unit_id: str,
        specs: list[FieldSpec],
        raw: dict,
        text: str,
    ) -> list[FieldExtraction]:
        out: list[FieldExtraction] = []
        for spec in specs:
            r = raw.get(spec.key) or {}
            status_raw = r.get("status", "not_found")
            quotes = [q for q in (r.get("evidence_quotes") or []) if q.strip()]
            value = r.get("value")

            status = FieldStatus.NOT_FOUND
            uncertain_reason = r.get("uncertain_reason")
            evidence: list[Evidence] = []

            if status_raw == "ok" and value is not None:
                verified = [q for q in quotes if _quote_found(q, text)]
                if verified:
                    status = FieldStatus.OK
                    evidence = [
                        Evidence(source_unit_id=unit_id, quote=q) for q in verified
                    ]
                else:
                    # Model claimed a value but no quote verifies ⇒ downgrade to uncertain.
                    status = FieldStatus.UNCERTAIN
                    uncertain_reason = (
                        uncertain_reason
                        or "evidence quotes not found verbatim in source (hallucination guard)"
                    )
            elif status_raw == "uncertain":
                status = FieldStatus.UNCERTAIN
                evidence = [Evidence(source_unit_id=unit_id, quote=q) for q in quotes]

            out.append(
                FieldExtraction(
                    source_id=source_id,
                    field_key=spec.key,
                    status=status,
                    value=value if status is not FieldStatus.NOT_FOUND else None,
                    evidence=evidence,
                    uncertain_reason=uncertain_reason,
                    model=self.llm.model,
                    prompt_version=PROMPT_VERSION,
                )
            )
        return out
