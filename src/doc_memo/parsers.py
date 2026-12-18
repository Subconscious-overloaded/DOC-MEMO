"""Parsers: file → SourceUnit stream with exact locators.

Each parser is a function `parse(path, source_id) -> list[SourceUnit]`. They sit behind a
registry so parsers can be swapped without touching the pipeline (ADR-003).

Heavy deps (docling, python-pptx) are imported lazily so the package works (and tests run)
without them installed.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .models import (
    AudioLocator,
    CellLocator,
    ExtractionMethod,
    Locator,
    PdfLocator,
    SlideLocator,
    SourceType,
    SourceUnit,
)

Parser = Callable[[Path, str], list[SourceUnit]]

_REGISTRY: dict[str, Parser] = {}


def register(ext: str):
    def deco(fn: Parser) -> Parser:
        _REGISTRY[ext.lower()] = fn
        return fn
    return deco


def get_parser(ext: str) -> Parser:
    try:
        return _REGISTRY[ext.lower()]
    except KeyError:
        raise ValueError(f"No parser registered for extension '{ext}'") from None


def supported_extensions() -> list[str]:
    return sorted(_REGISTRY)


# ── PDF (Docling) ────────────────────────────────────────────────────────


@register(".pdf")
def parse_pdf(path: Path, source_id: str) -> list[SourceUnit]:
    """Parse a PDF with Docling: text pages + tables, each with page number and bbox.

    Scanned PDFs go through Docling's OCR backend (marked extraction=ocr). Which scans are
    in scope is agreed at R1 (client risk mitigation: 'limit scanned PDFs to agreed samples').
    """
    from docling.document_converter import DocumentConverter  # lazy: heavy dep

    converter = DocumentConverter()
    result = converter.convert(str(path))
    doc = result.document

    units: list[SourceUnit] = []
    for item, _level in doc.iterate_items():
        prov = getattr(item, "prov", None)
        if not prov:
            continue
        p = prov[0]
        page = getattr(p, "page", None)
        if page is None:
            continue
        text = getattr(item, "text", None)
        if not text or not text.strip():
            continue
        bbox = None
        if hasattr(p, "bbox") and p.bbox is not None:
            try:
                bbox = tuple(float(v) for v in p.bbox.as_tuple())  # type: ignore[union-attr]
            except Exception:
                bbox = None
        # Docling marks OCR'd content via ocr_confidence on the item's provenance
        ocr_conf = getattr(p, "ocr_confidence", None)
        units.append(
            SourceUnit(
                source_id=source_id,
                type=SourceType.PDF,
                locator=Locator(pdf=PdfLocator(page=int(page), bbox=bbox)),
                text=text.strip(),
                lang="unknown",  # language ID is a pipeline step (see pipeline.py)
                extraction=(
                    ExtractionMethod.OCR if ocr_conf is not None else ExtractionMethod.NATIVE
                ),
                meta={"item_type": type(item).__name__},
            )
        )
    return units


# ── Excel (openpyxl) ─────────────────────────────────────────────────────


@register(".xlsx")
@register(".xlsm")
def parse_excel(path: Path, source_id: str) -> list[SourceUnit]:
    """Parse an Excel workbook cell-by-cell. One unit per non-empty cell (or merged range).

    Cell-level granularity gives exact 'sheet!B2' locators — the traceability contract for
    spreadsheets. Formulas are not evaluated (openpyxl reads cached values only).
    """
    from openpyxl import load_workbook  # lazy

    wb = load_workbook(path, data_only=True, read_only=True)
    units: list[SourceUnit] = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                text = str(cell.value).strip()
                if not text:
                    continue
                units.append(
                    SourceUnit(
                        source_id=source_id,
                        type=SourceType.EXCEL,
                        locator=Locator(cell=CellLocator(sheet=ws.title, first_cell=cell.coordinate)),
                        text=text,
                        lang="unknown",
                        extraction=ExtractionMethod.NATIVE,
                        meta={"data_type": cell.data_type},
                    )
                )
    wb.close()
    return units


# ── PowerPoint (python-pptx) ─────────────────────────────────────────────


@register(".pptx")
def parse_pptx(path: Path, source_id: str) -> list[SourceUnit]:
    """Parse a PPTX: one unit per text-bearing shape (plus speaker notes per slide)."""
    from pptx import Presentation  # lazy

    prs = Presentation(str(path))
    units: list[SourceUnit] = []
    for slide_num, slide in enumerate(prs.slides, start=1):
        for shape_idx, shape in enumerate(slide.shapes):
            if shape.has_text_frame:
                text = shape.text_frame.text.strip()
                if text:
                    units.append(
                        SourceUnit(
                            source_id=source_id,
                            type=SourceType.POWERPOINT,
                            locator=Locator(
                                slide=SlideLocator(slide=slide_num, shape_index=shape_idx)
                            ),
                            text=text,
                            lang="unknown",
                            extraction=ExtractionMethod.NATIVE,
                            meta={"shape_type": str(shape.shape_type)},
                        )
                    )
            if getattr(shape, "has_table", False) and shape.has_table:
                for r, row in enumerate(shape.table.rows):
                    for c, cell in enumerate(row.cells):
                        text = cell.text.strip()
                        if text:
                            units.append(
                                SourceUnit(
                                    source_id=source_id,
                                    type=SourceType.POWERPOINT,
                                    locator=Locator(
                                        slide=SlideLocator(slide=slide_num, shape_index=shape_idx)
                                    ),
                                    text=text,
                                    lang="unknown",
                                    extraction=ExtractionMethod.NATIVE,
                                    meta={"table_cell": [r, c]},
                                )
                            )
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                units.append(
                    SourceUnit(
                        source_id=source_id,
                        type=SourceType.POWERPOINT,
                        locator=Locator(slide=SlideLocator(slide=slide_num)),
                        text=notes,
                        lang="unknown",
                        extraction=ExtractionMethod.NATIVE,
                        meta={"notes": True},
                    )
                )
    return units


# ── Audio (whisper.cpp) ──────────────────────────────────────────────────


@register(".wav")
@register(".mp3")
@register(".m4a")
@register(".flac")
@register(".ogg")
def parse_audio(path: Path, source_id: str) -> list[SourceUnit]:
    """Transcribe meeting audio with whisper.cpp (subprocess, JSON output).

    Produces one SourceUnit per transcript segment with start/end timestamps — the
    'open the moment in the recording' locator. whisper.cpp must be built on the target
    machine (see docs/05-install.md); the binary path and model come from config/env
    (DOC_MEMO_WHISPER_BIN, DOC_MEMO_WHISPER_MODEL).
    """
    import json
    import os
    import shutil
    import subprocess
    import tempfile

    binary = os.environ.get("DOC_MEMO_WHISPER_BIN") or shutil.which("whisper-cli") or shutil.which("main")
    if not binary:
        raise RuntimeError(
            "whisper.cpp binary not found. Set DOC_MEMO_WHISPER_BIN or install whisper.cpp "
            "(docs/05-install.md §Audio)."
        )
    model = os.environ.get("DOC_MEMO_WHISPER_MODEL", "models/ggml-large-v3-turbo.bin")

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        out_json = tmp.name
    try:
        # -ml 1: language auto-detect (FR/EN mixed meetings); -oj: JSON output with offsets
        cmd = [binary, "-m", model, "-f", str(path), "-oj", "-of", out_json.replace(".json", ""),
               "-ml", "1", "-tp", "0.0", "-nt"]
        subprocess.run(cmd, check=True, capture_output=True, timeout=3600)
        data = json.loads(Path(out_json).read_text())
    finally:
        Path(out_json).unlink(missing_ok=True)

    units: list[SourceUnit] = []
    for seg in data.get("transcription", []):
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        start = seg.get("offsets", {}).get("from", 0) / 1000.0
        end = seg.get("offsets", {}).get("to", 0) / 1000.0
        units.append(
            SourceUnit(
                source_id=source_id,
                type=SourceType.AUDIO,
                locator=Locator(audio=AudioLocator(start_s=float(start), end_s=float(end))),
                text=text,
                lang="unknown",  # whisper.cpp can report per-language; refine in pipeline
                extraction=ExtractionMethod.ASR,
                meta={"segment_id": seg.get("segment_id")},
            )
        )
    return units
