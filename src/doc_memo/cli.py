"""doc-memo CLI — the operator's entry point.

Examples:
    doc-memo init                     # create data dirs + default config
    doc-memo ingest data/ingest       # parse every supported file in the folder
    doc-memo ingest one.pdf           # parse a single file
    doc-memo extract --source src_…   # run LLM extraction on stored units
    doc-memo status                   # show files, units, extractions, jobs
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from .config import AppConfig
from .pipeline import ingest_file, load_field_specs, run_extract, run_ingest_batch
from .store import Store

app = typer.Typer(help="DOC-MEMO — offline multimodal assistant for engineering knowledge.")


def _cfg(config: Path | None) -> AppConfig:
    cfg = AppConfig.load(config)
    cfg.llm.validate_offline()  # ADR-001: refuse non-local endpoints at startup
    return cfg


def _store(cfg: AppConfig) -> Store:
    return Store(cfg.paths.db_path)


@app.command()
def init(config: Path = typer.Option(None, help="YAML config file.")) -> None:
    """Create data directories and print next steps."""
    cfg = _cfg(config)
    cfg.paths.ensure()
    fields = cfg.paths.config_dir / "fields.yaml"
    if not fields.exists():
        example = cfg.paths.config_dir / "fields.example.yaml"
        if example.exists():
            fields.write_text(example.read_text())
            typer.echo(f"Created {fields} — edit the field list (deliverable 2).")
    typer.echo("\nNext steps:")
    typer.echo(f"  1. Drop files into {cfg.paths.ingest_dir}/")
    typer.echo("  2. Start your local LLM (Ollama or vLLM — see docs/05-install.md)")
    typer.echo("  3. doc-memo ingest")
    typer.echo("  4. doc-memo extract")


@app.command()
def ingest(
    target: Path = typer.Argument(None, help="File or directory (default: data/ingest)."),
    config: Path = typer.Option(None),
) -> None:
    """Parse files into traceable SourceUnits."""
    cfg = _cfg(config)
    cfg.paths.ensure()
    store = _store(cfg)
    if target is None or target.is_dir():
        directory = target or cfg.paths.ingest_dir
        n = run_ingest_batch(cfg, store, directory)
        typer.echo(f"Ingested {n} file(s).")
    else:
        ingest_file(cfg, store, target)


@app.command()
def extract(
    source: str = typer.Option(None, help="Only this file id (src_…)."),
    config: Path = typer.Option(None),
) -> None:
    """Run LLM extraction over stored SourceUnits (requires a running local endpoint)."""
    cfg = _cfg(config)
    store = _store(cfg)
    run_extract(cfg, store, source_id=source)


@app.command()
def fields(config: Path = typer.Option(None)) -> None:
    """Show the configured extraction field list."""
    cfg = _cfg(config)
    specs = load_field_specs(cfg)
    table = Table(title="Extraction fields")
    table.add_column("key")
    table.add_column("label")
    table.add_column("type")
    table.add_column("applies_to")
    for s in specs:
        table.add_row(s.key, s.label, s.type, ",".join(s.applies_to))
    print(table)


@app.command()
def status(config: Path = typer.Option(None)) -> None:
    """Show store contents: files, source units, extractions, pending jobs."""
    cfg = _cfg(config)
    if not cfg.paths.db_path.exists():
        typer.echo("Nothing ingested yet — run `doc-memo init` then `doc-memo ingest`.")
        return
    store = _store(cfg)
    files = store.list_files()
    typer.echo(f"Files: {len(files)}")
    for f in files:
        units = store.units_for(f["id"])
        typer.echo(f"  {f['id']}  {f['source_type']:<12} {len(units):>5} units  {f['title']}")
    exts = store.extractions_for()
    typer.echo(f"Extractions: {len(exts)}")
    jobs = store.conn.execute(
        "SELECT status, COUNT(*) n FROM jobs GROUP BY status"
    ).fetchall()
    if jobs:
        typer.echo("Jobs: " + ", ".join(f"{j['status']}={j['n']}" for j in jobs))


if __name__ == "__main__":
    app()
