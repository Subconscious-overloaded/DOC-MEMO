"""Pipeline: ingest → parse → store → (later) extract → index → compare.

Batch-first (ADR-001): a worker pulls jobs from the SQLite job table and runs them.
This module wires parsers, store and extractor together; the CLI drives it.
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from .config import AppConfig, FieldSpec
from .extraction import Extractor
from .models import SourceType
from .parsers import get_parser
from .store import Store

console = Console()

EXT_TO_TYPE = {
    ".pdf": SourceType.PDF,
    ".xlsx": SourceType.EXCEL,
    ".xlsm": SourceType.EXCEL,
    ".pptx": SourceType.POWERPOINT,
    ".wav": SourceType.AUDIO,
    ".mp3": SourceType.AUDIO,
    ".m4a": SourceType.AUDIO,
    ".flac": SourceType.AUDIO,
    ".ogg": SourceType.AUDIO,
}


def load_field_specs(cfg: AppConfig) -> list[FieldSpec]:
    import yaml

    path = cfg.fields_file
    if not path.exists():
        example = cfg.paths.config_dir / "fields.example.yaml"
        if example.exists():
            console.print(
                f"[yellow]No {path}; using example fields. Copy config/fields.example.yaml "
                "to config/fields.yaml and edit for R1.[/yellow]"
            )
            path = example
        else:
            return []
    raw = yaml.safe_load(path.read_text()) or {}
    return [FieldSpec.model_validate(f) for f in raw.get("fields", [])]


def ingest_file(cfg: AppConfig, store: Store, path: Path) -> str:
    """Register a file and parse it into SourceUnits. Returns the file id."""
    ext = path.suffix.lower()
    if ext not in EXT_TO_TYPE:
        raise ValueError(f"Unsupported file type: {ext}")
    source_type = EXT_TO_TYPE[ext]

    file_id = store.register_file(path, source_type, title=path.stem)
    existing = store.units_for(file_id)
    if existing:
        console.print(f"[dim]already ingested: {file_id} ({len(existing)} units)[/dim]")
        return file_id

    parser = get_parser(ext)
    units = parser(path, file_id)
    store.add_units(units)
    console.print(f"[green]ingested[/green] {file_id} ← {path.name} ({len(units)} units)")
    return file_id


def run_ingest_batch(cfg: AppConfig, store: Store, directory: Path | None = None) -> int:
    directory = directory or cfg.paths.ingest_dir
    count = 0
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() in EXT_TO_TYPE:
            try:
                ingest_file(cfg, store, path)
                count += 1
            except Exception as exc:  # keep the batch going; job table records failures
                console.print(f"[red]failed[/red] {path.name}: {exc}")
    return count


def run_extract(cfg: AppConfig, store: Store, source_id: str | None = None) -> int:
    """Extract configured fields from stored SourceUnits via the local LLM."""
    specs = load_field_specs(cfg)
    if not specs:
        console.print("[red]No field specs configured — nothing to extract.[/red]")
        return 0
    extractor = Extractor(cfg.llm)

    files = store.list_files()
    total = 0
    for frow in files:
        if source_id and frow["id"] != source_id:
            continue
        units = store.units_for(frow["id"])
        if not units:
            continue
        source_type = SourceType(frow["source_type"])
        # v0.1: one unit per LLM call. TODO(phase 2): group nearby units / chunk long docs.
        for u in units:
            results = extractor.extract(
                source_id=frow["id"],
                chunks=[(str(u.id), u.text)],
                field_specs=specs,
                source_type=source_type,
            )
            for r in results:
                if r.status.value != "not_found":  # don't persist noise; not_found is default
                    store.add_extraction(r)
                    total += 1
    console.print(f"[green]extraction done[/green]: {total} non-empty results")
    return total
