"""Core data models: SourceUnit (the traceability pivot) and Extraction.

Design rule (docs/01-architecture.md §3④, ADR-004): every piece of text the system
handles carries a *locator* into the original file. A value without a locator is a
candidate, not a verified result. Locators are validated on write.
"""

from __future__ import annotations

import enum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SourceType(str, enum.Enum):
    PDF = "pdf"
    EXCEL = "excel"
    POWERPOINT = "powerpoint"
    AUDIO = "audio"


class ExtractionMethod(str, enum.Enum):
    NATIVE = "native"  # born-digital text / cell values / slide text
    OCR = "ocr"        # recognized from a scan
    ASR = "asr"        # recognized from audio


class PdfLocator(BaseModel):
    page: int = Field(ge=1)
    bbox: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1 (points)


class CellLocator(BaseModel):
    sheet: str
    first_cell: str  # e.g. "B2"
    last_cell: str | None = None  # None ⇒ single cell


class SlideLocator(BaseModel):
    slide: int = Field(ge=1)
    shape_index: int | None = None


class AudioLocator(BaseModel):
    start_s: float = Field(ge=0)
    end_s: float | None = None
    speaker: str | None = None


class Locator(BaseModel):
    """Typed locator — exactly one variant is populated, matching the source type."""

    pdf: PdfLocator | None = None
    cell: CellLocator | None = None
    slide: SlideLocator | None = None
    audio: AudioLocator | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "Locator":
        populated = [f for f in ("pdf", "cell", "slide", "audio") if getattr(self, f) is not None]
        if len(populated) != 1:
            raise ValueError(f"Locator must have exactly one variant populated, got {populated}")
        return self

    @property
    def kind(self) -> str:
        for f in ("pdf", "cell", "slide", "audio"):
            if getattr(self, f) is not None:
                return f
        raise RuntimeError("unreachable")

    def human(self) -> str:
        """Short human label for the UI ('p.7', 'Budget!B2:F14', 'slide 12', '14:02–14:21')."""
        if self.pdf:
            return f"p.{self.pdf.page}"
        if self.cell:
            c = self.cell
            return f"{c.sheet}!{c.first_cell}" + (f":{c.last_cell}" if c.last_cell else "")
        if self.slide:
            return f"slide {self.slide.slide}"
        if self.audio:
            a = self.audio
            fmt = lambda s: f"{int(s // 60)}:{int(s % 60):02d}"  # noqa: E731
            return f"{fmt(a.start_s)}" + (f"–{fmt(a.end_s)}" if a.end_s else "")
        raise RuntimeError("unreachable")


class SourceUnit(BaseModel):
    """One traceable chunk of content: the uniform input to extraction and search."""

    id: int | None = None  # assigned by the store on insert (SQLite rowid)
    source_id: str  # file registry id (file + revision)
    type: SourceType
    locator: Locator
    text: str
    lang: Literal["fr", "en", "mixed", "unknown"] = "unknown"
    extraction: ExtractionMethod = ExtractionMethod.NATIVE
    meta: dict[str, Any] = Field(default_factory=dict)


class FieldStatus(str, enum.Enum):
    OK = "ok"                # value extracted with evidence
    NOT_FOUND = "not_found"  # field absent from this source
    UNCERTAIN = "uncertain"  # model not confident → routed to expert review


class Evidence(BaseModel):
    """Quote from the source backing an extracted value — the anti-hallucination contract."""

    source_unit_id: str
    quote: str
    # locator is inherited from the source unit; stored denormalized for quick review


class FieldExtraction(BaseModel):
    """Result of extracting one configured field from one source."""

    source_id: str
    field_key: str  # key in the configured field list (docs/01 §3⑤, deliverable 2)
    status: FieldStatus
    value: Any = None  # str | number | list[...] depending on the field schema
    evidence: list[Evidence] = Field(default_factory=list)
    uncertain_reason: str | None = None
    model: str | None = None  # which LLM produced this
    prompt_version: str | None = None

    @model_validator(mode="after")
    def _ok_requires_evidence(self) -> "FieldExtraction":
        if self.status is FieldStatus.OK and not self.evidence:
            raise ValueError("FieldExtraction with status=ok must carry at least one evidence quote")
        return self
