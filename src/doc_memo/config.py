"""Configuration: paths, LLM endpoint, field list.

Everything is config-driven so no model name, path or endpoint is hardcoded in the
pipeline (ADR-002). Offline rule (ADR-001): the LLM endpoint must be localhost.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class LLMConfig(BaseModel):
    """OpenAI-compatible local endpoint (Ollama or vLLM). Never a cloud URL."""

    base_url: str = "http://127.0.0.1:11434/v1"  # Ollama default; vLLM: http://127.0.0.1:8000/v1
    model: str = "qwen3:32b"
    api_key: str = "not-needed"  # local endpoints don't need one; kept for API compatibility
    temperature: float = 0.0
    max_tokens: int = 4096
    timeout_s: float = 300.0

    def validate_offline(self) -> None:
        host = self.base_url.split("//")[-1].split("/")[0].split(":")[0]
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError(
                f"ADR-001 violation: LLM endpoint {self.base_url} is not localhost. "
                "The pilot must run offline."
            )


class Paths(BaseModel):
    data_dir: Path = Path("data")
    ingest_dir: Path = Path("data/ingest")
    db_path: Path = Path("data/doc-memo.sqlite3")
    vector_dir: Path = Path("data/lancedb")
    config_dir: Path = Path("config")

    def ensure(self) -> None:
        for p in (self.data_dir, self.ingest_dir, self.config_dir):
            p.mkdir(parents=True, exist_ok=True)


class AppConfig(BaseModel):
    paths: Paths = Field(default_factory=Paths)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    # extraction field list — the R1-agreed configuration (deliverable 2). Loaded from
    # config/fields.yaml; see config/fields.example.yaml for the format.
    fields_file: Path = Path("config/fields.yaml")

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        """Load config from YAML if present, else defaults (env vars override LLM settings)."""
        cfg = cls()
        if path and path.exists():
            raw = yaml.safe_load(path.read_text()) or {}
            cfg = cls.model_validate({**raw, **cfg.model_dump()})  # defaults win on unknown keys
        # env overrides (useful for experiments without editing files)
        if os.environ.get("DOC_MEMO_LLM_BASE_URL"):
            cfg.llm.base_url = os.environ["DOC_MEMO_LLM_BASE_URL"]
        if os.environ.get("DOC_MEMO_LLM_MODEL"):
            cfg.llm.model = os.environ["DOC_MEMO_LLM_MODEL"]
        return cfg


class FieldSpec(BaseModel):
    """One configurable extraction field (deliverable 2: 'a configurable list of fields')."""

    key: str                      # machine key, e.g. "pressure_rating"
    label: str                    # human label, e.g. "Pression nominale"
    description: str              # shown to the LLM in the prompt
    type: Literal["string", "number", "date", "enum", "boolean"] = "string"
    unit: str | None = None       # e.g. "bar", "°C" — for deterministic comparison
    enum_values: list[str] | None = None
    applies_to: list[str] = Field(
        default_factory=lambda: ["pdf", "excel", "powerpoint", "audio"]
    )  # which source types this field is extracted from
