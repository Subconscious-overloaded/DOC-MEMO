# ADR-003 — Document parsing: Docling + openpyxl + python-pptx

- **Status:** proposed (pending R1 target-machine trial)
- **Date:** 2026-12-10

## Context

We must extract text, tables and layout structure from PDFs (incl. a limited set of scanned
PDFs), cell-level data from Excel, and slide-level data from PowerPoint — all offline, all
with locators precise enough for "open the original page/cell/slide".

## Decision

- **PDF:** **Docling** — produces structured document items with page numbers and bounding
  boxes, handles tables and reading order, MIT-licensed, actively maintained (client's own
  bibliography ref [5]). OCR via Docling's backend (RapidOCR or Tesseract); scanned-PDF scope
  limited to the samples agreed at R1, per the client's risk mitigation.
- **Excel:** **openpyxl** — direct cell addressing (sheet + cell range) = exact locators;
  no LLM needed for structure, only for field extraction over cell content.
- **PowerPoint:** **python-pptx** — slide numbers, shape/text-frame and table-cell access,
  speaker notes. Slide thumbnails for the UI via LibreOffice headless conversion.
- **Alternatives kept on the shelf:** MinerU2.5 / GLM-OCR if Docling's OCR underperforms on
  the agreed scanned samples (decide with evidence at R1/R2, not speculation).

## Consequences

- (+) One well-maintained PDF stack instead of hand-rolling layout parsing.
- (+) All three parsers emit the same `SourceUnit` shape ⇒ downstream code is uniform.
- (−) Docling output must be adapted to our locator schema (small mapping layer).
- (−) LibreOffice dependency for slide rendering — bundle it offline (heavier install bundle).
