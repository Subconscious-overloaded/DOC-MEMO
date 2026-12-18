# 05 — Install guide (from zero)

How to go from a bare machine to a running DOC-MEMO pipeline. Written for the **target
machine** (offline Linux, ≤96 GB VRAM) but every step works on a dev box / WSL2 too.

> **Two serving options.** §3A (Ollama) is the fastest path to a working demo — start there.
> §3B (vLLM) is for higher batch throughput on the target machine. The pipeline talks to
> either through the same OpenAI-compatible API; switch by changing one config line.

---

## 0. Prerequisites

| Item | Requirement |
|---|---|
| OS | Linux (Ubuntu 22.04/24.04 recommended) or WSL2 with GPU passthrough |
| GPU | NVIDIA, driver ≥ 550, CUDA 12.x. Pilot budget: ≤ 96 GB VRAM total |
| Python | 3.11+ (`python3 --version`) |
| Disk | ~60 GB free for models + envs (pilot corpus ≪ 8 TB) |
| Network | Only for the *initial* setup. Everything after §6 runs air-gapped |

Check your GPU:

```bash
nvidia-smi   # should list the GPU(s) and driver/CUDA version
```

## 1. Python environment

Recommended: [uv](https://docs.astral.sh/uv/) (fast, lockfiles). Or plain venv — both work.

```bash
# --- option A: uv ---
curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.12
uv venv .venv --python 3.12
source .venv/bin/activate

# --- option B: plain venv ---
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
```

Install the project (editable, with dev tools):

```bash
pip install -e ".[dev]"
# or: uv pip install -e ".[dev]"
```

Verify:

```bash
doc-memo --help
pytest -q          # core tests must pass (no GPU needed)
```

## 2. Configuration

```bash
cp config/fields.example.yaml config/fields.yaml   # then edit the field list (R1 deliverable 2)
cp .env.example .env                                # optional: endpoint/model overrides
```

Key settings (see `src/doc_memo/config.py`):

| Setting | Default | Meaning |
|---|---|---|
| `llm.base_url` | `http://127.0.0.1:11434/v1` | Ollama; vLLM uses `http://127.0.0.1:8000/v1` |
| `llm.model` | `qwen3:32b` | must match what you pulled in §3 |
| `DOC_MEMO_WHISPER_BIN` | — | path to the whisper.cpp binary (§4) |
| `DOC_MEMO_WHISPER_MODEL` | `models/ggml-large-v3-turbo.bin` | ASR weights path (§4) |

The CLI **refuses non-localhost LLM endpoints** at startup (ADR-001 offline rule).

## 3A. Serving the LLM — Ollama (recommended start)

```bash
# install (official script; works offline afterwards)
curl -fsSL https://ollama.com/install.sh | sh

# pull the model (≈ 20 GB download; do this on a connected machine for the target)
ollama pull qwen3:32b          # primary candidate (ADR-002)
# lighter/faster alternative:
ollama pull qwen3:30b-a3b

# run as a service (systemd) or manually:
ollama serve                    # listens on 127.0.0.1:11434

# sanity check — grammar-constrained JSON must come back valid:
curl -s http://127.0.0.1:11434/api/chat -d '{
  "model": "qwen3:32b",
  "format": {
    "type": "object",
    "properties": {"pressure": {"type": "number"}, "unit": {"type": "string"}},
    "required": ["pressure", "unit"]
  },
  "messages": [{"role": "user", "content": "Extrait: Pression nominale : 16 bar"}],
  "stream": false
}'
```

Point the app at it (default already matches):

```bash
export DOC_MEMO_LLM_BASE_URL=http://127.0.0.1:11434/v1
export DOC_MEMO_LLM_MODEL=qwen3:32b
```

## 3B. Serving the LLM — vLLM (throughput option)

vLLM gives better batch throughput (useful when extracting over the whole corpus) and
supports `guided_json` / `response_format` json_schema. Install **in the project venv**
(heavy: PyTorch + CUDA wheels, ~10 GB):

```bash
source .venv/bin/activate
pip install "vllm>=0.6.3"        # or: uv pip install vllm

# launch the OpenAI-compatible server (Qwen3 32B FP8/AWQ fits ~40 GB VRAM):
vllm serve Qwen/Qwen3-32B-Instruct \
  --host 127.0.0.1 --port 8000 \
  --max-model-len 32768 \
  --gpu-memory-utilization 0.85

# two-model option on a 96 GB box (second shell):
vllm serve Qwen/Qwen3-30B-A3B-Instruct --port 8001 --max-model-len 32768
```

Then:

```bash
export DOC_MEMO_LLM_BASE_URL=http://127.0.0.1:8000/v1
export DOC_MEMO_LLM_MODEL=Qwen/Qwen3-32B-Instruct
```

Notes:
- Weights download from Hugging Face on first `vllm serve`. For the offline target machine,
  pre-download to a local directory and serve with `--download-dir` + `HF_HUB_OFFLINE=1`,
  or copy `~/.cache/huggingface` over (see §6).
- Pin the exact vLLM version in the offline bundle (`pip freeze > requirements.lock`).
- If the target GPU is different from dev, re-check `--gpu-memory-utilization` and
  `--max-model-len` there (R1 trial).

## 4. Audio — whisper.cpp + model

```bash
# build whisper.cpp (once; CPU+CUDA)
sudo apt install -y build-essential cmake
git clone https://github.com/ggml-org/whisper.cpp
cd whisper.cpp
cmake -B build -DGGML_CUDA=ON          # drop -DGGML_CUDA=ON for CPU-only
cmake --build build --config Release -j

# download the model (≈ 1.6 GB for turbo; do this connected, copy later)
bash ./models/download-ggml-model.sh large-v3-turbo
# → models/ggml-large-v3-turbo.bin

# test on a sample recording:
./build/bin/whisper-cli -m models/ggml-large-v3-turbo.bin -f sample.wav -oj -ml 1

# tell the app where things are:
export DOC_MEMO_WHISPER_BIN=$PWD/build/bin/whisper-cli
export DOC_MEMO_WHISPER_MODEL=$PWD/models/ggml-large-v3-turbo.bin
```

(Diarization via pyannote is **optional** for the pilot — decide at R1. If adopted, download
the community-1 weights while connected and check the access conditions/license.)

## 5. First run

```bash
doc-memo init                  # creates data/ + config/fields.yaml
# drop a PDF / XLSX / PPTX / WAV into data/ingest/
doc-memo ingest                # parse → SourceUnits in SQLite
doc-memo status                # see files & unit counts
doc-memo extract               # LLM extraction (needs §3 server running)
doc-memo status                # see extracted fields
```

## 6. Making it offline (target machine)

The isolation test (deliverable 4) requires **zero outbound requests**. Prepare everything
connected, then transfer:

1. **Python env**: `pip download -e ".[dev]" -d wheels/` → on target:
   `pip install --no-index --find-links wheels/ -e .`
2. **LLM weights**: copy the Ollama blob store (`~/.ollama/models`) or the HF cache
   (`~/.cache/huggingface`) to the target; set `HF_HUB_OFFLINE=1` for vLLM.
3. **whisper.cpp**: copy the built binary + `models/ggml-*.bin`.
4. **Frontend assets** (phase 3): bundle into the repo/static dir.
5. On the target, run with the network disconnected (or firewall-blocked) and verify:
   ```bash
   # no connection attempts should appear; capture evidence for the handover guide
   sudo tcpdump -i any -nn 'port 80 or port 443' &   # expect: silence
   doc-memo ingest && doc-memo extract
   ```
6. Record every step in the **setup & handover guide** (follows the ANSSI RAG
   recommendations: least privilege, no telemetry, documented data flows).

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| `ADR-001 violation: LLM endpoint ... not localhost` | You set a remote `base_url` — the pilot forbids it by design |
| Ollama: `cuda out of memory` | Lower `OLLAMA_GPU_OVERHEAD`, use the 30B-A3B model, or reduce other GPU tenants |
| vLLM won't start on target | Check driver ≥ 550 / CUDA 12.x; re-tune `--max-model-len` |
| `whisper.cpp binary not found` | Set `DOC_MEMO_WHISPER_BIN` (§4) |
| Extraction returns all `uncertain` | Usual cause: evidence-quote mismatch. Check the prompt version and that source text isn't truncated |
| Scanned PDF yields nothing | OCR scope is R1-limited; check Docling OCR backend is enabled |
