# IndoPsyche Adapt: Project Review & System Architecture

## Executive Summary & PRD Review

**IndoPsyche Adapt** addresses a major gap in digital mental health and computational psychology: **the cross-cultural adaptation and psychometric validation of psychological assessment tools for Indian populations**.

Existing psychological assessment tools (e.g., GAD-7, PHQ-9, BDI) were primarily developed in Western settings. When translated literally into Indian languages, they suffer from **construct drift**, **loss of semantic meaning**, and failure to capture local **idioms of distress** (such as *"ghabrahat"*, *"mann bhari hona"*, or somatic manifestations).

---

### Key Strengths of the Project Idea

1. **High Domain & Methodological Impact**:
   - Moves beyond basic Machine Translation (MT) by combining **Linguistic, Semantic, Conceptual, and Cultural equivalence**.
   - Integrates **Human-in-the-Loop (HITL)** validation to ensure safety, domain expert control, and clinical oversight.
2. **Pragmatic AI/ML Strategy**:
   - Employs a phased approach: Starting with **RAG + Prompt Engineering**, progressing to **LoRA / Supervised Fine-Tuning (SFT)**, then **Direct Preference Optimization (DPO)**, and reserving **PPO** for advanced stages. This minimizes GPU cost and research risk.
3. **Scientifically Grounded Evaluation**:
   - Introduces a **Multi-Dimensional Reward System** ($R_{semantic}, R_{cultural}, R_{psychometric}, R_{linguistic}, P_{risk}$) rather than relying solely on BLEU/ROUGE scores or raw LLM outputs.
4. **End-to-End Workflow Integration**:
   - Covers the complete lifecycle: Document Ingestion → Item Extraction → Cultural RAG → Agentic Candidate Generation → Reward Ranking → Expert Review → Pilot Data Upload → Psychometric Reliability & Validity Analysis (CVI, Alpha, Omega).

---

### Critical Feasibility Challenges & Risk Mitigations

| Challenge | Risk Level | Architectural Mitigation Strategy |
| :--- | :--- | :--- |
| **Indic Multilingual Representation** | High | Use specialized Indic/Multilingual embeddings (e.g., `BGE-M3`, `IndicBERT`, `LaBSE`) alongside fallback cross-encoders for precise semantic equivalence. |
| **Construct Drift** | High | Implement a dedicated **Psychometric Critic Agent** + semantic NLI (Natural Language Inference) models to penalize semantic deviation from the base construct. |
| **Cultural Knowledge Scarcity** | Medium | Build a dynamic, multi-source RAG Knowledge Base indexing published Indian cultural psychiatry literature, ICMR reports, and regional idiom lexicons with metadata filters (language, region, demographic). |
| **Multi-Objective Reward Calibration** | Medium | Normalize reward component outputs to $[0, 1]$ before weighted summation; implement dynamic weight configuration per project. |
| **Data Privacy & Ethics** | High | Enforce strict PII stripping on pilot datasets, project-level RBAC, and client-side pseudonymization prior to statistical execution. |

---

## High-Level System Architecture

The system follows a microservice-ready, layered architecture separating the **Presentation Layer**, **API Orchestration Layer**, **Agentic AI & RAG Pipeline**, **Reward & Evaluation System**, and **Psychometric Engine**.

```mermaid
flowchart TD
    subgraph ClientLayer ["Client / Presentation Layer (Next.js 14 + Tailwind)"]
        UI_Dash["Research Dashboard"]
        UI_Work["Item Adaptation Workspace"]
        UI_Evid["Evidence & Lexicon Explorer"]
        UI_Psych["Psychometric Analytics UI"]
    end

    subgraph APILayer ["API & Control Layer (FastAPI)"]
        AuthService["Auth & RBAC Service"]
        ProjService["Project & Instrument Manager"]
        TaskQueue["Async Task Queue (Celery + Redis)"]
    end

    subgraph DataLayer ["Data Stores"]
        RelDB[(PostgreSQL\nMetadata & Audit Trail)]
        VectorDB[(Qdrant / ChromaDB\nCultural Vector Store)]
        ObjectStore[(S3 / MinIO\nDocuments & CSV Datasets)]
    end

    subgraph AIOrchestrator ["Agentic AI Orchestrator (LangGraph / Python Engine)"]
        IngestEngine["Multimodal Ingestion & Extractor"]
        
        subgraph Agents ["Multi-Agent Collective"]
            AdaptAgent["Adaptation Generator Agent"]
            CultAgent["Cultural Research Agent"]
            LingAgent["Linguistic Agent (Back-Trans)"]
            PsyCritic["Psychometric Critic Agent"]
            EvidenceAgent["Evidence Grounding Agent"]
        end
    end

    subgraph RewardEngine ["Multi-Dimensional Reward System"]
        R_Sem["Semantic Preservation Score"]
        R_Cult["Cultural Resonance Score"]
        R_Ling["Linguistic Quality Score"]
        R_Psy["Psychometric Suitability"]
        P_Risk["Construct Drift / Risk Penalty"]
        Ranker["Composite Ranker & Scorer"]
    end

    subgraph PsychEngine ["Psychometric Analysis Engine (Python Stats)"]
        Reliability["Reliability (Alpha, Omega)"]
        Validity["Validity (I-CVI, S-CVI)"]
        ItemAnalysis["Item-Total Correlation & Difficulty"]
    end

    ClientLayer <-->|REST / WebSockets| APILayer
    APILayer <--> DataLayer
    APILayer -->|Async Jobs| TaskQueue
    TaskQueue --> AIOrchestrator
    AIOrchestrator <--> VectorDB
    AIOrchestrator --> RewardEngine
    RewardEngine --> APILayer
    APILayer --> PsychEngine
```

---

## Detailed Subsystem Breakdown

### 1. Presentation Layer (Frontend Workspace)
- **Tech Stack**: Next.js 14 (App Router), TypeScript, Tailwind CSS, TanStack Query, Recharts, Lucide Icons.
- **Core Components**:
  - **Item Review Split View**: Side-by-side comparison of original item vs. candidate adaptations, back-translations, and retrieved evidence citations.
  - **Multi-Dimensional Evaluation Radar/Bar Charts**: Visual distribution of semantic, cultural, linguistic, and psychometric scores per candidate.
  - **Audit Trail & Diff Viewer**: Version tree view tracking changes across AI generations and human edits (`Original -> AI Candidate v1 -> Expert Edit -> Approved`).
  - **Psychometric Analytics Module**: Interactive charts displaying Cronbach's $\alpha$, McDonald's $\omega$, Item-Total correlations, and response frequency distributions.

---

### 2. Backend API & Async Worker Layer
- **Tech Stack**: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (AsyncIO), Celery, Redis.
- **Responsibilities**:
  - Exposes RESTful endpoints for projects, instruments, adaptations, reviews, and psychometrics.
  - Manages asynchronous long-running AI pipelines (document parsing, multi-agent generation, reward scoring) without blocking API response loops.
  - Implements Role-Based Access Control (RBAC) separating *Psychometric Researchers*, *Clinical Psychologists*, *Linguists*, and *AI Researchers*.

---

### 3. Multimodal Ingestion Engine
- **Components**: `PyMuPDF` (PDF parsing), `python-docx` (DOCX parsing), `Tesseract OCR` (scanned document OCR), LLM-assisted section parser.
- **Pipeline**:
  1. Extract raw text and table structures from assessment PDFs/documents.
  2. Segment into metadata (scale title, author, target construct, response scale format) and individual assessment items.
  3. Format each item into a canonical `SourceItem` schema stored in PostgreSQL.

---

### 4. Cultural Knowledge Base & Hybrid RAG System
- **Tech Stack**: Qdrant / ChromaDB (Vector Search), BM25 (Sparse Keyword Search), Cross-Encoder Reranker (`ms-marco-MiniLM-L-6-v2` or Indic rerankers), `BGE-M3` or `IndicBERT` embeddings.
- **Knowledge Sources**:
  - Indian psychiatric and psychological literature (PubMed, Europe PMC, bioRxiv/medRxiv).
  - Regional idiom lexicons (e.g., Hindi, Tamil, Telugu expressions of emotion/distress).
  - Cross-cultural validation guidelines (ITC Guidelines for Adapting Tests).
- **Retrieval Flow**:
  1. Extract construct keywords + target population + language from `SourceItem`.
  2. Perform **Hybrid Search** (Dense Vector + BM25 Sparse).
  3. Filter by metadata (`language`, `region`, `population`, `domain`).
  4. Rerank top-k snippets using Cross-Encoder for high context relevance.

---

### 5. Multi-Agent AI Orchestration Engine
- **Framework**: LangGraph / Custom Async Orchestrator.
- **Agent Roles**:
  - **Adaptation Agent**: Takes source item + retrieved cultural evidence + population constraints -> generates 3-5 candidate localized adaptations with back-translations.
  - **Cultural Research Agent**: Queries RAG store and synthesizes cultural rationales explaining why specific words or idioms were selected.
  - **Linguistic Agent**: Performs grammar verification, naturalness check, and back-translation fidelity comparison.
  - **Psychometric Critic Agent**: Inspects candidates for construct drift, double-barreled phrasing, leading language, or altered response options.
  - **Evidence Grounding Agent**: Verifies that generated cultural claims are supported by retrieved sources, calculating hallucination metrics.

```mermaid
sequenceDiagram
    participant API as FastAPI / Celery
    participant Orchestrator as LangGraph Engine
    participant RAG as Hybrid Vector RAG
    participant GenAgent as Adaptation Generator
    participant Critic as Psychometric & Evidence Critic
    participant Reward as Multi-Dimensional Reward Engine
    participant DB as PostgreSQL

    API->>Orchestrator: Trigger Adaptation(Item_ID, Target_Lang, Population)
    Orchestrator->>RAG: Retrieve Evidence(Construct, Language, Population)
    RAG-->>Orchestrator: Return Top-K Evidence Snippets & Lexicon Terms
    Orchestrator->>GenAgent: Prompt(Item Text, Construct, Evidence)
    GenAgent-->>Orchestrator: Yield Candidate Adaptations (A, B, C) + Back-Translations
    Orchestrator->>Critic: Evaluate Candidates for Construct Drift & Grounding
    Critic-->>Orchestrator: Return Critic Reports & Risk Factors
    Orchestrator->>Reward: Calculate Scores(Candidates, Evidence, Critic Reports)
    Reward-->>Orchestrator: Return Ranked Candidates with Breakdown Scores
    Orchestrator->>DB: Save Candidates, Scores & Audit Log
    Orchestrator-->>API: Adaptation Job Complete
```

---

### 6. Multi-Dimensional Reward Engine

The overall reward function evaluates candidate quality across multiple criteria:

$$R_{\text{total}} = w_s R_{\text{semantic}} + w_c R_{\text{cultural}} + w_p R_{\text{psychometric}} + w_l R_{\text{linguistic}} - w_r P_{\text{risk}}$$

#### Component Metric Formulations

1. **Semantic Preservation Score ($R_{\text{semantic}}$)**:
   $$\text{CosSim}(\text{Embed}(\text{SourceText}), \text{Embed}(\text{BackTranslation})) \times \text{NLI\_Entailment}(\text{SourceText}, \text{BackTranslation})$$
2. **Cultural Resonance Score ($R_{\text{cultural}}$)**:
   Weighted density of validated regional distress idioms matched against the Cultural Lexicon DB + RAG evidence overlap.
3. **Linguistic Quality Score ($R_{\text{linguistic}}$)**:
   Target language perplexity score (via Indic language model) + grammatical correctness heuristic.
4. **Psychometric Integrity Score ($R_{\text{psychometric}}$)**:
   LLM-critic heuristic penalizing double-barreled questions, leading phrasing, or altered Likert scale semantics.
5. **Risk & Construct Drift Penalty ($P_{\text{risk}}$)**:
   Binary/scalar penalty triggered when candidate drifts into unvalidated domains (e.g., confusing anxiety with financial stress or social conformity) or introduces stereotypes.

---

### 7. Human-in-the-Loop & Preference Learning (DPO/LoRA Pipeline)

1. **Human Feedback Collection**:
   - Domain experts (Clinical Psychologists, Linguists) review candidate items in the Item Workspace.
   - Experts assign 1-5 ratings for Semantic, Cultural, Linguistic, and Psychometric dimensions, and select/edit the winning candidate.
2. **Preference Dataset Generation**:
   - System formats feedback into preference tuples: $(x, y_{\text{selected}}, y_{\text{rejected}})$ where $x$ is the prompt + context, $y_{\text{selected}}$ is the expert-approved/edited text, and $y_{\text{rejected}}$ is lower-rated candidates.
3. **Model Fine-Tuning Loop**:
   - Stage 1: Supervised Fine-Tuning (SFT) using LoRA on high-quality expert adaptations.
   - Stage 2: Direct Preference Optimization (DPO) using `trl` and Hugging Face Transformers to align the generator model with human expert preferences.

---

### 8. Psychometric Validation Analytics Engine
- **Tech Stack**: Python (`pingouin`, `scipy.stats`, `statsmodels`, `pandas`, `numpy`).
- **Analyses Supported**:
  - **Internal Consistency Reliability**:
    $$\alpha = \frac{K}{K-1} \left( 1 - \frac{\sum \sigma_{y_i}^2}{\sigma_X^2} \right)$$
    McDonald's $\omega$ calculation via factor analysis decomposition.
  - **Content Validity Index (CVI)**:
    $$\text{I-CVI} = \frac{n_{\text{experts rating 3 or 4}}}{N_{\text{total experts}}}$$
    $$\text{S-CVI/Ave} = \text{Mean of all I-CVIs across items}$$
  - **Item Discrimination & Difficulty**: Item-total point-biserial correlation and item variance.

---

## Complete Database Schema (Entity-Relationship)

```mermaid
erDiagram
    USERS ||--o{ PROJECTS : creates
    PROJECTS ||--o{ INSTRUMENTS : contains
    INSTRUMENTS ||--o{ ITEMS : has
    ITEMS ||--o{ ADAPTATION_CANDIDATES : generates
    ADAPTATION_CANDIDATES ||--o{ EXPERT_REVIEWS : receives
    ADAPTATION_CANDIDATES ||--o{ EVIDENCE_CITATIONS : links
    PROJECTS ||--o{ PSYCHOMETRIC_DATASETS : collects
    PSYCHOMETRIC_DATASETS ||--o{ PSYCHOMETRIC_REPORTS : generates

    USERS {
        uuid id PK
        string email
        string full_name
        string role "ADMIN | RESEARCHER | CLINICIAN | LINGUIST | AI_RESEARCHER"
        timestamp created_at
    }

    PROJECTS {
        uuid id PK
        string title
        string description
        string source_language
        string target_language
        string target_population
        string status "DRAFT | ADAPTING | REVIEWING | PILOT_TESTING | COMPLETED"
        uuid created_by FK
        timestamp created_at
    }

    INSTRUMENTS {
        uuid id PK
        uuid project_id FK
        string title
        string version
        string target_construct
        string license_info
        timestamp uploaded_at
    }

    ITEMS {
        uuid id PK
        uuid instrument_id FK
        int item_number
        text source_text
        string construct
        string response_type "LIKERT | BINARY | MULTIPLE_CHOICE"
        json response_options
    }

    ADAPTATION_CANDIDATES {
        uuid id PK
        uuid item_id FK
        int candidate_version
        text adapted_text
        text back_translation
        text cultural_rationale
        float score_semantic
        float score_cultural
        float score_linguistic
        float score_psychometric
        float score_total_reward
        string status "GENERATED | REVISED | APPROVED | REJECTED"
        timestamp created_at
    }

    EXPERT_REVIEWS {
        uuid id PK
        uuid candidate_id FK
        uuid reviewer_id FK
        int rating_semantic "1-5"
        int rating_cultural "1-5"
        int rating_linguistic "1-5"
        int rating_psychometric "1-5"
        string decision "ACCEPT | REVISE | REJECT"
        text qualitative_feedback
        timestamp reviewed_at
    }

    EVIDENCE_CITATIONS {
        uuid id PK
        uuid candidate_id FK
        string source_title
        string source_url_or_doi
        text excerpt
        float relevance_score
    }

    PSYCHOMETRIC_DATASETS {
        uuid id PK
        uuid project_id FK
        int sample_size
        string file_path
        timestamp uploaded_at
    }

    PSYCHOMETRIC_REPORTS {
        uuid id PK
        uuid dataset_id FK
        float cronbach_alpha
        float mcdonald_omega
        float s_cvi_ave
        json item_correlations
        json summary_metrics
        timestamp generated_at
    }
```

---

## Recommended Repository & Directory Structure

```text
indopsyche-adapt/
├── apps/
│   ├── web/                        # Next.js 14 Frontend Application
│   │   ├── src/
│   │   │   ├── app/                # App Router Pages (dashboard, project, workspace, psychometrics)
│   │   │   ├── components/         # UI Components (DiffViewer, ScoreRadar, EvidenceDrawer, ReviewForm)
│   │   │   ├── hooks/              # TanStack Query & React Hooks
│   │   │   └── lib/                # API Client & Utility Functions
│   │   ├── public/
│   │   └── package.json
│   │
│   └── api/                        # FastAPI Backend Application
│       ├── app/
│       │   ├── api/v1/             # REST Endpoints (auth, projects, items, adaptations, reviews)
│       │   ├── core/               # Config, Security, DB Connections
│       │   ├── models/             # SQLAlchemy Models
│       │   ├── schemas/            # Pydantic Request/Response Schemas
│       │   └── services/           # Business Logic Services
│       └── main.py
│
├── packages/
│   ├── agents/                     # Multi-Agent Framework
│   │   ├── generator.py            # Adaptation Candidate Generator
│   │   ├── cultural_researcher.py  # Cultural Context & RAG Summarizer
│   │   ├── linguistic.py           # Naturalness & Back-Translation Agent
│   │   ├── psychometric_critic.py  # Construct Drift & Item Bias Critic
│   │   └── orchestrator.py         # LangGraph Workflow Manager
│   │
│   ├── rag/                        # RAG Pipeline & Vector DB Drivers
│   │   ├── ingestion.py            # Knowledge Base Document Chunking & Indexing
│   │   ├── hybrid_retriever.py     # Dense + BM25 Hybrid Retriever
│   │   └── reranker.py             # Cross-Encoder Reranking
│   │
│   ├── rewards/                    # Multi-Dimensional Reward Engine
│   │   ├── semantic.py             # Embedding Similarity & NLI Entailment
│   │   ├── cultural.py             # Idiom Density & RAG Grounding Evaluator
│   │   ├── linguistic.py           # Language Perplexity & Naturalness Evaluator
│   │   ├── psychometric.py         # Item Suitability & Construct Drift Evaluator
│   │   └── composite_scorer.py     # Total Reward Aggregator
│   │
│   ├── psychometrics/              # Statistical Validation Library
│   │   ├── reliability.py          # Cronbach's Alpha, McDonald's Omega
│   │   ├── validity.py             # Content Validity Index (I-CVI, S-CVI)
│   │   └── item_analysis.py        # Item-Total Correlations & Distributions
│   │
│   └── ml_pipeline/                # Preference Learning & Fine-Tuning
│       ├── preference_dataset.py   # HITL Preference Collector
│       ├── lora_sft.py             # LoRA Supervised Fine-Tuning Script
│       └── dpo_trainer.py          # Direct Preference Optimization Script
│
├── docker-compose.yml
└── README.md
```

---

## Phased Implementation Roadmap

```mermaid
gantt
    title IndoPsyche Adapt Engineering Roadmap
    dateFormat  YYYY-MM-DD
    section Phase 1: Foundation & RAG
    Corpus Indexing & Vector DB Setup   :p1_1, 2026-09-01, 20d
    Multimodal Ingestion Pipeline       :p1_2, 2026-09-15, 20d
    Baseline RAG & Retrieval API        :p1_3, 2026-09-25, 15d

    section Phase 2: Agentic Engine & Rewards
    Multi-Agent Generator & Critics     :p2_1, 2026-10-10, 25d
    Multi-Dimensional Reward System     :p2_2, 2026-10-25, 20d
    Candidate Scorer & Ranker Engine    :p2_3, 2026-11-05, 15d

    section Phase 3: HITL Platform
    Next.js Review & Diff Workspace     :p3_1, 2026-11-15, 25d
    Version Audit Trail & DB Engine     :p3_2, 2026-12-01, 20d
    Psychometric Upload & Stats Module  :p3_3, 2026-12-15, 20d

    section Phase 4: Preference Learning
    HITL Preference Dataset Generator   :p4_1, 2027-01-05, 20d
    LoRA SFT & DPO Training Pipeline    :p4_2, 2027-01-20, 25d
    Benchmarking vs MT Baselines        :p4_3, 2027-02-10, 20d
```

---

## Summary & Key Takeaway

The **IndoPsyche Adapt** PRD lays out a highly innovative, scientific, and realistic framework for solving psychological tool adaptation in multilingual India.

By pairing **evidence-grounded multi-agent RAG** and a **multi-dimensional reward system** with a dedicated **Human-in-the-Loop research workspace**, the platform bridges the gap between modern AI generation and rigorous psychometric validation.
