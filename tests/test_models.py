"""Tests for the core models — the traceability contract must hold without heavy deps."""

import pytest
from pydantic import ValidationError

from doc_memo.models import (
    AudioLocator,
    CellLocator,
    Evidence,
    ExtractionMethod,
    FieldExtraction,
    FieldStatus,
    Locator,
    PdfLocator,
    SlideLocator,
    SourceType,
    SourceUnit,
)


class TestLocator:
    def test_exactly_one_variant(self):
        Locator(pdf=PdfLocator(page=1))
        with pytest.raises(ValidationError):
            Locator()  # none
        with pytest.raises(ValidationError):
            Locator(pdf=PdfLocator(page=1), slide=SlideLocator(slide=2))  # two

    def test_human_labels(self):
        assert Locator(pdf=PdfLocator(page=7)).human() == "p.7"
        assert (
            Locator(cell=CellLocator(sheet="Budget", first_cell="B2", last_cell="F14")).human()
            == "Budget!B2:F14"
        )
        assert Locator(slide=SlideLocator(slide=12)).human() == "slide 12"
        assert Locator(audio=AudioLocator(start_s=600.0, end_s=621.5)).human() == "10:00–10:21"


class TestSourceUnit:
    def test_roundtrip(self):
        u = SourceUnit(
            source_id="src_abc",
            type=SourceType.PDF,
            locator=Locator(pdf=PdfLocator(page=3, bbox=(0, 0, 10, 10))),
            text="Pression nominale : 16 bar",
            lang="fr",
            extraction=ExtractionMethod.OCR,
        )
        u2 = SourceUnit.model_validate_json(u.model_dump_json())
        assert u2 == u


class TestFieldExtraction:
    def test_ok_requires_evidence(self):
        """Anti-hallucination contract: an 'ok' value without evidence must not exist."""
        with pytest.raises(ValidationError):
            FieldExtraction(
                source_id="src_abc",
                field_key="pressure_rating",
                status=FieldStatus.OK,
                value=16,
                evidence=[],
            )

    def test_not_found_needs_no_evidence(self):
        e = FieldExtraction(
            source_id="src_abc", field_key="pressure_rating", status=FieldStatus.NOT_FOUND
        )
        assert e.value is None

    def test_uncertain_allowed_without_evidence(self):
        e = FieldExtraction(
            source_id="src_abc",
            field_key="pressure_rating",
            status=FieldStatus.UNCERTAIN,
            value=16,
            uncertain_reason="ambiguous unit",
        )
        assert e.status is FieldStatus.UNCERTAIN

    def test_evidence_model(self):
        ev = Evidence(source_unit_id="42", quote="16 bar")
        assert ev.quote == "16 bar"
