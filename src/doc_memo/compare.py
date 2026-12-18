"""Comparison / discrepancy engine (docs/01 §3⑦).

Two layers:
  1. Deterministic: normalized value comparison (numbers with units, dates, enums, strings).
     Hard conflicts are reliable and cheap — this is what the pilot measures first.
  2. Semantic (LLM judge): "same meaning?" for text values — implemented as a stub here;
     the prompt/judge lands in phase 3 (R4) once the deterministic layer is measured.

Grouping rule: extractions are compared within (field_key, revision family). Revision
families come from files.revision_of (see store) — related revisions stay comparable,
which the evaluation protocol requires (§3.3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any


class ComparisonKind(str, Enum):
    IDENTICAL = "identical"
    CONFLICT = "conflict"        # deterministic mismatch
    UNCERTAIN = "uncertain"      # one side uncertain / semantic judge pending


@dataclass
class Comparison:
    field_key: str
    left: dict[str, Any]    # {source_id, value, extraction_id}
    right: dict[str, Any]
    kind: ComparisonKind
    detail: dict[str, Any]


_NUM_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)")


def _normalize_number(value: Any) -> float | None:
    """Extract a comparable number from '16 bar', '16,5 bar', 16.5 …"""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = _NUM_RE.search(value.replace(" ", ""))
        if m:
            return float(m.group(1).replace(",", "."))
    return None


def _normalize_string(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def compare_values(field_key: str, left: dict, right: dict, value_type: str = "string") -> Comparison:
    """Deterministic comparison of two extraction results for the same field."""
    lv, rv = left.get("value"), right.get("value")
    l_status, r_status = left.get("status", "ok"), right.get("status", "ok")

    # Uncertainty on either side ⇒ not a hard conflict; route to review instead.
    if "uncertain" in (l_status, r_status):
        return Comparison(field_key, left, right, ComparisonKind.UNCERTAIN,
                          detail={"reason": "one side uncertain"})
    if lv is None or rv is None:
        kind = ComparisonKind.IDENTICAL if lv == rv else ComparisonKind.CONFLICT
        return Comparison(field_key, left, right, kind, detail={"missing": lv is None or rv is None})

    if value_type == "number":
        ln, rn = _normalize_number(lv), _normalize_number(rv)
        if ln is not None and rn is not None:
            kind = ComparisonKind.IDENTICAL if ln == rn else ComparisonKind.CONFLICT
            return Comparison(field_key, left, right, kind, detail={"left_num": ln, "right_num": rn})
    elif value_type == "enum":
        kind = (ComparisonKind.IDENTICAL if _normalize_string(lv) == _normalize_string(rv)
                else ComparisonKind.CONFLICT)
        return Comparison(field_key, left, right, kind, detail={})

    # string / date / fallback
    kind = (ComparisonKind.IDENTICAL if _normalize_string(lv) == _normalize_string(rv)
            else ComparisonKind.CONFLICT)
    return Comparison(field_key, left, right, kind, detail={})


def semantic_judge_stub(field_key: str, left_text: str, right_text: str) -> ComparisonKind:
    """PLACEHOLDER (phase 3 / R4): LLM judge for 'same meaning?' on text values.

    Until implemented, treat non-identical strings as CONFLICT (conservative: better a
    false alert sent to review than a missed discrepancy — the metrics distinguish them).
    """
    return ComparisonKind.IDENTICAL if _normalize_string(left_text) == _normalize_string(right_text) \
        else ComparisonKind.CONFLICT
