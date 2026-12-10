# ADR-005 — UI: FastAPI + utilitarian web frontend with native source viewers

- **Status:** proposed
- **Date:** 2026-12-10

## Context

Users must: search results, open the original page/cell/slide/timestamp behind every result,
compare two sources or revisions side by side, and record review outcomes (approve/correct/
reject + notes). The UI is a major time sink (est. 120 h) and must stay offline and simple
to hand over.

## Decision

- **Backend:** FastAPI (Python, same language as the pipeline, auto-docs for free).
- **Frontend:** lightweight web app (static assets served by FastAPI; minimal JS or htmx-style
  progressive enhancement — no heavy SPA build chain unless a component library clearly pays off).
- **Source viewers (the critical part):**
  - PDF pages: **PDF.js** rendering the original file at the stored page + bbox highlight.
  - Excel: render the sheet grid from openpyxl data, highlight the cell range.
  - PowerPoint: slide image (LibreOffice-rendered) with shape/table highlight overlay.
  - Audio: HTML5 `<audio>` + transcript panel; clicking a transcript segment seeks the player.
- **Review queue:** table view with filters (source type, field, severity, status); outcome
  form writes to `reviews` (feeds the expert-workload metric).
- **Deliberately excluded:** accounts/auth (localhost only), rich text editing of sources,
  custom design system, mobile layout.

## Consequences

- (+) "Open the original" is the UI's core job and PDF.js/canvas viewers cover all four types.
- (+) Review outcomes captured structurally from day one ⇒ evaluation metrics come for free.
- (−) Slide/Excel highlight overlays are fiddly — timeboxed; acceptable v1: jump-to-location
  without pixel-perfect highlight.
- (−) If the team prefers an off-the-shelf path (e.g. Gradio/Streamlit), revisit before R3 —
  but they weaken the deep-linking and review-form requirements, hence the custom-thin choice.
