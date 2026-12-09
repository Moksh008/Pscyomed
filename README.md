# IndoPsyche Adapt

**An evidence-grounded, human-validated agentic AI platform that helps researchers culturally adapt and empirically validate psychological assessment instruments for diverse Indian populations.**

**100% free to run and deploy:** open-weight models run locally (Ollama / Hugging Face), with no paid APIs and no billing.

> ⚠️ AI-generated adaptations are **research candidates, not clinically validated instruments**. Expert review and empirical psychometric validation in the target population are mandatory. AI scores are evaluation signals, not clinical truth. The platform does not diagnose anyone.

See `prd.txt` for the full requirements and `Architecture.md` for design rationale.

---

## The free AI stack

| Role | Model (all free / open) | Runs on |
|---|---|---|
| **Adaptation agent + critic agent** | Any Ollama model. Default `gemma3:4b`; `qwen3:8b` is also good. Or your own LoRA fine-tune via `transformers` | GPU (≥ 6 GB) or CPU |
| **Machine translation**: literal baseline + *independent* back-translation | **IndicTrans2** (AI4Bharat, MIT, 22 Indian languages) → fallback **Opus-MT** (Helsinki-NLP, Apache-2.0) | CPU |
| **Semantic similarity + hybrid retrieval** | `paraphrase-multilingual-MiniLM-L12-v2` | CPU |
| **Fallback** when no LLM is running | Reviewed Hindi templates for GAD-7 / PHQ-9 | anywhere |

With `INDOPSYCHE_LLM_PROVIDER=auto` (the default), the app uses Ollama when it is reachable and otherwise falls back to offline templates plus machine translation. Every item still gets a candidate: unknown items get an MT draft clearly flagged *"expert adaptation required"*.

**Why the MT layer matters scientifically:** the reward engine never trusts the generator's own back-translation. Every candidate is back-translated by an independent MT model, and semantic equivalence is also measured by cross-lingual embedding similarity. When the generator's back-translation looks much better than the independent one, the candidate is flagged. This mitigates reward hacking (PRD §49, Risk 4). Each run also includes a **literal-MT baseline candidate** (PRD §26, Baseline A), so every item has a built-in comparison.

Measured on this project's dev laptop (RTX 3060 6 GB, `gemma3:4b`, all 15 GAD-7/PHQ-9 items):

- **0 failures** and **27.5 s per item** on average (36 s per item in the Docker stack), covering 3 candidates, critic, MT baseline and independent back-translations.
- The literal MT baseline ranked last in 14 of 15 items.
- 8 of 50 MT back-translations were automatically rejected as hallucinations instead of distorting scores.
- Local models still make real mistakes. For example, a softened self-harm item scored lowest and was flagged as safety-critical, which is why expert review is mandatory.

## What the platform does

| Stage | Implementation |
|---|---|
| **Ingestion** | PDF, DOCX, TXT, CSV, JSON. Detects numbered items, wrapped lines, response scales, construct, and statement-set instruments such as the BDI. |
| **Cultural RAG** | Hybrid BM25 + dense cross-lingual retrieval over curated real literature (Nichter 1981, Kohrt 2014, Weaver 2017, Beaton 2000, ITC 2017, …) and seed idiom lexicons. Researchers can contribute documents. |
| **Agents** | Research → Adaptation (N candidates) → MT baseline → independent back-translation → Critic (LLM judge) → evaluators → ranker. |
| **Reward engine** | `R = (w_s·Sem + w_c·Cult + w_l·Ling + w_p·Psy)/Σw − w_r·Risk`, with explainable flags (construct drift, double-barreled wording, absolutes, polarity, ungrounded idioms, script and length issues). |
| **Background jobs** | "Adapt all items" runs a whole instrument in the background, with progress, cancellation and crash recovery. DB-backed; no Redis needed. |
| **Human-in-the-loop** | Five 1–5 ratings, Accept/Revise/Reject, concern flags, edits. **Edits create new versions; nothing is overwritten.** Regeneration feeds expert comments back to the agents. Full audit trail. |
| **Psychometrics** | PII columns stripped on upload. Cronbach's α (Feldt CI), McDonald's ω, item analysis, **EFA** (KMO, Bartlett, parallel analysis, PAF with promax/varimax), I-CVI/S-CVI, Cohen's/Fleiss' κ. |
| **Exports** | Report (JSON/CSV/Markdown), **SFT and DPO training data** (JSONL in the exact inference chat format). |
| **Training (RL stages 1–3)** | `training/`: LoRA SFT → DPO → reward model with free TRL/PEFT. The trained adapter plugs back in through `INDOPSYCHE_LLM_PROVIDER=transformers`. |
| **Experiments** | Per-model comparison, MT-baseline vs AI, reward calibration against expert ratings (Spearman ρ). |
| **Security** | JWT, bcrypt, roles (ADMIN, RESEARCHER, CLINICIAN, LINGUIST, AI_RESEARCHER), project membership, admin user management, data deletion, upload limits. |

---

## Run locally

```bash
# 1. LLM (free): install Ollama from https://ollama.com, then
ollama pull gemma3:4b
ollama serve                       # often already running as a background service

# 2. API
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-ml.txt
python scripts/download_models.py  # one-time: translation + embedding models (~1 GB)
python -m uvicorn apps.api.main:app --port 8000

# 3. UI
cd apps/web && npm install && npm run dev      # http://localhost:3000
```

The first account you register becomes **ADMIN**. For a demo project:
`python -m apps.api.seed --email you@example.org --with-pilot`

**Optional, better translation:** IndicTrans2 is free but gated. Accept the terms on the two model pages linked in `.env.example`, create a free read token at https://huggingface.co/settings/tokens, and run `hf auth login` (or set `HF_TOKEN`). Without it the app uses Opus-MT.

## Deploy for free

### Option A: your own machine or any free VM (recommended; includes the LLM)

```bash
cp .env.example .env               # set POSTGRES_PASSWORD and INDOPSYCHE_SECRET_KEY
docker compose up -d --build       # Postgres + API + UI + Ollama (pulls gemma3:4b once)
# NVIDIA GPU:  docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```

GPU notes:
- Ollama's Linux container needs **NVIDIA driver ≥ 550**. Older drivers make it fall back to CPU, which still works but takes minutes per item.
- On Windows you can instead keep using the native Ollama app, which runs on the GPU with older drivers. Set `INDOPSYCHE_OLLAMA_URL=http://host.docker.internal:11434` in `.env` and stop the `ollama` service.
- 6 GB GPUs: keep `INDOPSYCHE_OLLAMA_NUM_CTX=4096` (the default) to leave VRAM headroom.

The app is served at `http://localhost:8080`. For a **free public HTTPS URL** (no account, no card), add a Cloudflare quick tunnel:

```bash
docker compose --profile tunnel up -d
docker compose logs tunnel | grep trycloudflare.com
```

Set `PUBLIC_URL` in `.env` to that URL and restart `api`. For a permanent hostname, use a free Cloudflare account with a named tunnel. Free always-on VMs (e.g. Oracle Cloud Always Free, 4 ARM cores / 24 GB RAM) can run the whole stack on CPU; expect a few minutes per item without a GPU.

### Option B: single container on a free CPU host (e.g. Hugging Face Spaces)

The root `Dockerfile` builds one image: API, UI, and the MT and embedding models.

1. Create a Space → *Docker* → blank, then push this repository to it (the Space builds the root `Dockerfile` and serves port 7860).
2. In the Space settings, add secrets `INDOPSYCHE_SECRET_KEY` and `INDOPSYCHE_CORS_ORIGINS=https://<your-space>.hf.space`.
3. Free Spaces have no persistent disk. Use a free Postgres (e.g. Neon or Supabase free tier, no card required) via `INDOPSYCHE_DATABASE_URL=postgresql+psycopg://...`. Otherwise the SQLite database resets on restart.
4. A free Space has no GPU. Without `INDOPSYCHE_OLLAMA_URL` it runs in offline + MT mode: template adaptations for GAD-7/PHQ-9, MT drafts for other items, and all review, psychometrics and export features. Point `INDOPSYCHE_OLLAMA_URL` at an Ollama server (e.g. Option A exposed through a tunnel) for full AI adaptation.

Production notes: Alembic migrations run on start. The API refuses to start in production with a default secret or wildcard CORS. Set `INDOPSYCHE_ALLOW_REGISTRATION=false` after creating the admin. Interactive docs are disabled in production.

## Fine-tuning (free; PRD §19, stages 1–3)

```bash
pip install -r requirements-train.txt          # GPU or free Google Colab T4
# export data from the project page (or GET /api/projects/{id}/training-data?kind=sft|dpo)
python -m training.sft_lora      --data sft.jsonl --output adapters/sft-v1
python -m training.dpo           --data dpo.jsonl --output adapters/dpo-v1 --init-adapter adapters/sft-v1
python -m training.reward_model  --data dpo.jsonl --output adapters/rm-v1
python -m training.reward_model  --score adapters/rm-v1 --data dpo.jsonl   # pairwise accuracy
# use the adapter in the app:
INDOPSYCHE_LLM_PROVIDER=transformers INDOPSYCHE_HF_MODEL=Qwen/Qwen2.5-1.5B-Instruct \
INDOPSYCHE_HF_ADAPTER_PATH=adapters/dpo-v1 python -m uvicorn apps.api.main:app
```

Meaningful improvement needs a few hundred expert-reviewed items. With a handful, the scripts run but the model will not get better. Compare the fine-tuned model against the base model in the Experiments dashboard before adopting it. PPO (stage 4) is intentionally not included (PRD §19: only if DPO proves insufficient).

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests -q                                   # fast, offline (fakes for models)
INDOPSYCHE_INTEGRATION=1 python -m pytest tests/test_models_integration.py -s   # real models + Ollama
cd apps/web && npm run build
```

Statistics are validated against references: Fleiss (1971) κ, scikit-learn Cohen's κ, the closed-form α, ω ≈ α for tau-equivalent items, and `factor_analyzer` KMO, Bartlett and loadings.

## Project structure

```text
apps/api/                 FastAPI app (routers/, jobs.py worker, models, migrations via alembic)
apps/web/                 React + TypeScript + Vite UI
packages/llm/             offline templates, Ollama + transformers providers, translator, prompts, JSON schemas
packages/agents/          orchestrator (research → generate → MT baseline → back-translate → critique → score)
packages/rewards/         multi-dimensional reward engine
packages/rag/             hybrid knowledge base + corpus.json
packages/embeddings.py    multilingual sentence embeddings
packages/psychometrics/   reliability, validity, item analysis, agreement, EFA
training/                 LoRA SFT, DPO, reward-model scripts
deploy/, Dockerfile, docker-compose*.yml   free deployment
```

## Known limitations

- Local LLM quality varies by model and language. Validate on your target language with experts before relying on the AI rankings. The seed idiom lexicon needs verification by bilingual clinicians.
- CFA, measurement invariance, DIF and IRT are future work (PRD v4). EFA is included.
- On CPU-only hosts, each item takes minutes with an LLM. Use background jobs, or a GPU machine plus a tunnel.
