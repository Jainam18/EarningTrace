# Pipeline System Design Document

| Field | Value |
| --- | --- |
| Status | Accepted (amend as needed) |
| Owner | EarningsTrace engineering |
| Last updated | 2026-07-26 |
| Related | [EARNINGSTRACE_STARTER.md](../../EARNINGSTRACE_STARTER.md), [Design index](README.md) |

## 1. Context and goals

### 1.1 Problem

Self-directed investors can read earnings-call summaries, but those summaries
rarely show whether management’s quantitative statements match filed results,
or where uncertainty and conflicts remain. Manual cross-checking against SEC
filings is slow and error-prone.

### 1.2 Product goal

EarningsTrace converts earnings-call transcripts and SEC filings into
**evidence-backed, reproducible research**. The central principle:

> Do not merely summarize a claim. Trace and test it.

### 1.3 Design goals for this pipeline

1. Preserve exact source evidence and provenance for every claim and verdict.
2. Separate probabilistic extraction (ML/LLM) from deterministic verification
   (typed code).
3. Make every stage idempotent, inspectable, and versioned.
4. Prefer a small, tested vertical slice over broad unfinished platforms.
5. Remain local-first and cloud-ready without premature distributed complexity.

### 1.4 Non-goals (system-wide)

- Personalized portfolio advice or unqualified buy/sell recommendations.
- Autonomous agents whose conclusions cannot be reproduced.
- Starting with crawlers, UI, vector databases, or agent frameworks.
- Copying Kip architecture, schemas, or hardcoded workflows.
- Multi-region / multi-jurisdiction filings in v1.
- Real-time trading signals.

### 1.5 Success criteria for the pipeline

A reproducible local command can process one permitted transcript plus
corresponding SEC facts and emit, for each quantitative claim:

- Exact transcript evidence
- Canonical metric and claim type
- Claimed value, unit, period, and segment
- Selected SEC fact or derived value
- Filing and XBRL provenance
- Calculation trace
- Comparison policy and tolerance
- `SUPPORTED`, `CONTRADICTED`, or `UNVERIFIABLE`
- Structured reason code
- Extraction confidence and verification confidence reported separately

## 2. System context

```mermaid
flowchart LR
    Investor[SelfDirectedInvestor]
    Reviewer[HumanReviewer]
    SecEdgar[SEC_EDGAR]
    TranscriptProvider[PermittedTranscriptSource]
    ModelProvider[HostedModelProvider]
    Pipeline[EarningsTracePipeline]
    Report[EvidenceBackedReport]

    SecEdgar --> Pipeline
    TranscriptProvider --> Pipeline
    ModelProvider --> Pipeline
    Pipeline --> Report
    Report --> Investor
    Pipeline --> Reviewer
    Reviewer --> Pipeline
```

### 2.1 External actors

| Actor | Role | Trust notes |
| --- | --- | --- |
| SEC EDGAR / company facts | Authoritative source for reported US financial results | Primary verification ground truth |
| Transcript provider | Permitted earnings-call text | Must pass source-registry compliance before production use |
| Hosted model provider | Candidate claim extraction / classification | Non-authoritative; outputs are candidates only |
| Human reviewer | Resolves low-confidence / high-impact cases | Overrides must be recorded with rationale |
| Investor user | Consumes evidence-backed reports | Receives research support, not advice |

### 2.2 Trust boundaries

1. **Raw ingress boundary:** only adapters approved in the source registry may
   write into the immutable raw store.
2. **AI boundary:** model outputs never write final verification verdicts.
3. **Deterministic core:** numeric parsing, period resolution, XBRL selection,
   calculations, tolerances, and verdicts are code-owned.
4. **Presentation boundary:** reports explain deterministic results; they do
   not invent missing facts.

## 3. Layer model

EarningsTrace is designed as a **modular monolith**: one deployable codebase
with hard internal boundaries. Layers:

| Layer | Responsibility | First milestone |
| --- | --- | --- |
| Interfaces | CLI (later API / UI) | Local CLI command |
| Orchestration | Stage sequencing, retries, run ledger | In-process stage runner |
| Ingestion | Fetch and persist permitted sources | Fixture + SEC fetch path |
| Storage | Immutable raw objects + canonical records | Local FS + PostgreSQL |
| Normalization | Parse docs, facts, periods, spans | Required |
| Modeling | Structured claim extraction | Provider-neutral port |
| Verification | Deterministic compare + reason codes | Required |
| Research | Signals, narrative tracking, reports | Minimal report only |
| Evaluation | Gold sets, metrics, regression gates | Seed fixtures + tests |
| Control plane | Versions, logs, traces, costs | Run IDs + structured logs |

**Dependency rule:** dependencies point inward toward domain contracts.
Adapters (SEC, transcript APIs, model SDKs, object storage) sit at the edges.

## 4. End-to-end pipeline architecture

```mermaid
flowchart TB
    subgraph control [ControlPlane]
        RunLedger[PipelineRunLedger]
        VersionRegistry[ModelPromptSchemaVersions]
        Observability[LogsMetricsTraces]
    end

    subgraph ingest [Ingestion]
        SourceRegistry[SourceRegistry]
        SecFetch[SecFetch]
        TranscriptFetch[TranscriptFetch]
        RawPersist[ImmutableRawPersist]
    end

    subgraph normalize [Normalization]
        DocParse[DocumentParse]
        FactNormalize[FactNormalize]
        PeriodResolve[FiscalPeriodResolve]
        SpanIndex[DocumentSpanIndex]
    end

    subgraph extract [ClaimExtraction]
        ClaimCandidates[ClaimCandidateExtraction]
        ClaimCanonicalize[ClaimCanonicalization]
        EvidenceAttach[EvidenceSpanAttach]
    end

    subgraph verify [Verification]
        FactSelect[XBRLFactSelection]
        CalcEngine[CalculationEngine]
        ToleranceCheck[TolerancePolicy]
        VerdictEmit[VerdictAndReasonCodes]
    end

    subgraph delivery [ResearchAndDelivery]
        ReportBuild[EvidenceReport]
        ReviewQueue[HumanReviewQueue]
        EvalSuite[EvaluationSuite]
        SignalBuild[ResearchSignals]
    end

    SourceRegistry --> SecFetch
    SourceRegistry --> TranscriptFetch
    SecFetch --> RawPersist
    TranscriptFetch --> RawPersist
    RawPersist --> DocParse
    DocParse --> FactNormalize
    DocParse --> SpanIndex
    FactNormalize --> PeriodResolve
    SpanIndex --> ClaimCandidates
    ClaimCandidates --> ClaimCanonicalize
    ClaimCanonicalize --> EvidenceAttach
    PeriodResolve --> FactSelect
    EvidenceAttach --> FactSelect
    FactSelect --> CalcEngine
    CalcEngine --> ToleranceCheck
    ToleranceCheck --> VerdictEmit
    VerdictEmit --> ReportBuild
    VerdictEmit --> ReviewQueue
    VerdictEmit --> EvalSuite
    VerdictEmit --> SignalBuild

    RunLedger -.-> ingest
    RunLedger -.-> normalize
    RunLedger -.-> extract
    RunLedger -.-> verify
    VersionRegistry -.-> extract
    Observability -.-> RunLedger
```

## 5. Pipeline stage catalog

Each stage owns a clear contract. Schemas are logical here; physical schemas
are finalized in component design docs.

### 5.1 SourceRegistry

| Field | Definition |
| --- | --- |
| Purpose | Catalog permitted sources, licensing terms, rate limits, collection method |
| Inputs | Operator-maintained source definitions |
| Outputs | Approved source descriptors used by fetch adapters |
| Side effects | None on pipeline data; gates which adapters may run |
| Idempotency | N/A (configuration) |
| Failure modes | Unapproved source → hard block |
| First slice | Manual registry entries for SEC + one evaluated transcript path |

### 5.2 SecFetch

| Field | Definition |
| --- | --- |
| Purpose | Retrieve SEC filings / company facts for a company and period window |
| Inputs | Company identity (CIK/ticker mapping), filing types, date or fiscal window |
| Outputs | Raw HTTP/API payloads + fetch metadata |
| Side effects | Writes immutable raw objects |
| Idempotency | Content hash of response body + source URI + retrieved-at policy |
| Failure modes | Rate limit, missing filing, identity ambiguity → failed/unresolved run step |
| First slice | Company facts (and/or filing) for one company-period fixture |

### 5.3 TranscriptFetch

| Field | Definition |
| --- | --- |
| Purpose | Retrieve earnings-call transcript from a permitted adapter |
| Inputs | Company, event date / fiscal period, source adapter id |
| Outputs | Raw transcript payload + licensing/provenance metadata |
| Side effects | Writes immutable raw objects |
| Idempotency | Source document id + content hash |
| Failure modes | License deny, missing event, provider error |
| First slice | Adapter interface + fixture or approved low-cost public provider after evaluation |

### 5.4 ImmutableRawPersist

| Field | Definition |
| --- | --- |
| Purpose | Store raw bytes immutably with content addressing and provenance |
| Inputs | Bytes, media type, source descriptor, fetch metadata |
| Outputs | `RawDocumentRef` (content hash, URI, metadata record) |
| Side effects | Object store write; metadata row in canonical DB |
| Idempotency | Same content hash → no duplicate blob; metadata upsert by hash |
| Failure modes | Storage write failure; hash mismatch on re-read |
| First slice | Local content-addressed filesystem |

### 5.5 DocumentParse

| Field | Definition |
| --- | --- |
| Purpose | Convert raw documents into structured text / structured filing representations |
| Inputs | `RawDocumentRef` |
| Outputs | Parsed document model (sections, speakers, tables as available) |
| Side effects | Persist normalized document version |
| Idempotency | `(raw_hash, parser_version)` |
| Failure modes | Unsupported format → parse failure with reason code |
| First slice | Transcript text parse + SEC facts JSON normalize |

### 5.6 FactNormalize

| Field | Definition |
| --- | --- |
| Purpose | Map SEC/XBRL facts into canonical `FinancialFact` records |
| Inputs | Parsed SEC facts |
| Outputs | Canonical facts with units, scales, concept ids, contexts |
| Side effects | Persist facts keyed by company/period/concept/context |
| Idempotency | Stable fact identity from filing + concept + context + unit |
| Failure modes | Ambiguous concept/context → leave unresolved; never invent |
| First slice | Revenue, net income, diluted EPS, operating/gross margin inputs, CapEx |

### 5.7 FiscalPeriodResolve

| Field | Definition |
| --- | --- |
| Purpose | Resolve fiscal year/quarter calendars and period labels to canonical periods |
| Inputs | Company fiscal profile, claim period language, fact contexts |
| Outputs | `FiscalPeriod` entities and claim→period bindings |
| Side effects | Persist period definitions and bindings |
| Idempotency | `(company_id, period_key)` |
| Failure modes | Ambiguous “this quarter” without event anchor → `UNVERIFIABLE` |
| First slice | Calendar and one non-calendar example in fixtures if available |

### 5.8 DocumentSpanIndex

| Field | Definition |
| --- | --- |
| Purpose | Index exact character/token spans for evidence linking |
| Inputs | Parsed transcript |
| Outputs | Addressable `DocumentSpan` records |
| Side effects | Persist span index for document version |
| Idempotency | `(document_version, start_offset, end_offset)` |
| Failure modes | Offset drift after re-parse → version mismatch, reindex required |
| First slice | Character offsets into normalized transcript text |

### 5.9 ClaimCandidateExtraction

| Field | Definition |
| --- | --- |
| Purpose | Use ML/LLM to propose quantitative (and later qualitative) claims |
| Inputs | Transcript spans/sections, extraction schema, model/prompt versions |
| Outputs | Candidate claims with extraction confidence |
| Side effects | Persist candidates + raw model response per retention policy |
| Idempotency | `(document_version, model_id, prompt_version, schema_version)` |
| Failure modes | Schema validation failure, provider outage → stage retry/fail |
| First slice | Limited quantitative metrics listed in starter milestone |

### 5.10 ClaimCanonicalization

| Field | Definition |
| --- | --- |
| Purpose | Map candidates into typed `Claim` objects (metric, unit, period, segment) |
| Inputs | Candidate claims |
| Outputs | Canonical claims; reject/mark unresolved when mapping is ambiguous |
| Side effects | Persist canonical claims |
| Idempotency | Stable claim hash from evidence + normalized fields |
| Failure modes | Unknown metric, non-GAAP without mapping → unresolved claim state |
| First slice | Deterministic normalizers for units and metric vocabulary |

### 5.11 EvidenceSpanAttach

| Field | Definition |
| --- | --- |
| Purpose | Bind each claim to exact transcript evidence spans |
| Inputs | Canonical claim + span index |
| Outputs | Claim with required evidence references |
| Side effects | Persist claim↔span links |
| Idempotency | `(claim_id, span_id)` |
| Failure modes | Missing or weak evidence → claim not eligible for support verdict |
| First slice | Exact span required; no evidence → not verifiable as supported |

### 5.12 XBRLFactSelection

| Field | Definition |
| --- | --- |
| Purpose | Select the authoritative fact(s) for a claim’s metric/period/segment |
| Inputs | Canonical claim + normalized facts + period bindings |
| Outputs | Selected fact set or explicit selection failure reason |
| Side effects | Persist selection trace |
| Idempotency | `(claim_id, fact_selection_policy_version)` |
| Failure modes | Multiple candidates, missing fact, segment mismatch → `UNVERIFIABLE` |
| First slice | Deterministic selection policy with reason codes |

### 5.13 CalculationEngine

| Field | Definition |
| --- | --- |
| Purpose | Derive values when needed (YoY growth, margins, YTD→quarter, etc.) |
| Inputs | Selected facts, claim type, calculation policy version |
| Outputs | Derived value + `CalculationTrace` |
| Side effects | Persist calculation traces |
| Idempotency | `(inputs_hash, calc_policy_version)` |
| Failure modes | Insufficient inputs → unverifiable derivation |
| First slice | YoY growth and margin calculations used by milestone metrics |

### 5.14 TolerancePolicy

| Field | Definition |
| --- | --- |
| Purpose | Apply explicit numeric tolerance and comparison rules |
| Inputs | Claimed value vs selected/derived value, unit-aligned |
| Outputs | Comparison result with policy citation |
| Side effects | Persist comparison details |
| Idempotency | `(claim_id, tolerance_policy_version)` |
| Failure modes | Unit mismatch, scale ambiguity → do not compare; unverifiable |
| First slice | Documented absolute/relative tolerances per metric class |

### 5.15 VerdictAndReasonCodes

| Field | Definition |
| --- | --- |
| Purpose | Emit final verification outcome |
| Inputs | Comparison result, selection/calc status, claim eligibility |
| Outputs | `VerificationResult`: `SUPPORTED` \| `CONTRADICTED` \| `UNVERIFIABLE` + reason code + verification confidence |
| Side effects | Persist verification results |
| Idempotency | `(claim_id, verification_policy_version)` |
| Failure modes | Internal invariant breach → failed stage (not a silent guess) |
| First slice | Full reason-code enum for milestone paths |

### 5.16 EvidenceReport / ReviewQueue / EvaluationSuite / ResearchSignals

| Stage | First slice scope |
| --- | --- |
| EvidenceReport | CLI/JSON report for processed claims with full traces |
| HumanReviewQueue | Record reviewable flags; full queue UX later |
| EvaluationSuite | Fixture assertions + seed gold labels |
| ResearchSignals | Out of first slice beyond optional stub |

## 6. Core domain objects (logical)

These are the system’s long-lived concepts. Exact fields land in component docs
and typed code.

| Object | Meaning |
| --- | --- |
| `Company` | Issuer identity and fiscal profile |
| `SourceDocument` | Provenanced source artifact (filing, transcript, etc.) |
| `DocumentSpan` | Exact evidence address inside a document version |
| `EarningsEvent` | Call/event linking company, time, and documents |
| `FiscalPeriod` | Canonical FY/FQ (or custom) period |
| `FinancialFact` | Normalized SEC/XBRL fact |
| `Claim` | Extracted, typed assertion with evidence |
| `GuidanceClaim` | Forward-looking claim subtype |
| `NarrativeTheme` | Qualitative topic tracking (later) |
| `VerificationResult` | Verdict + reason codes + confidences |
| `CalculationTrace` | Reproducible derivation steps |
| `ResearchSignal` | Documented, inspectable research feature (later) |
| `ReviewDecision` | Human override / confirmation record |
| `PipelineRun` | Execution envelope for stage runs and versions |

### 6.1 Cross-cutting contract rules

1. **Immutability:** raw documents are never mutated; reprocessing creates new
   derived versions.
2. **Provenance:** every derived object references inputs, policy/model versions,
   and timestamps.
3. **Explicit uncertainty:** missing/ambiguous/conflicting/non-GAAP data yields
   unresolved states, never invented values.
4. **Split confidence:** extraction confidence ≠ verification confidence.
5. **No hidden scores:** any future rating/signal must expose inputs and method.
6. **Typed reason codes:** machine-readable, testable, stable enums.

## 7. Data and storage topology

```mermaid
flowchart LR
    Adapters[SourceAdapters] --> RawStore[ImmutableObjectStore]
    RawStore --> MetaDB[CanonicalPostgreSQL]
    RawStore --> Stages[PipelineStages]
    Stages --> MetaDB
    MetaDB --> Reports[ReportsAndExports]
    MetaDB --> Eval[EvaluationDatasets]
```

| Store | Holds | Characteristics |
| --- | --- | --- |
| Immutable object store | Raw bytes (filings, transcripts, model raw responses if retained) | Content-addressed; local FS first; S3-compatible later |
| Canonical PostgreSQL | Companies, docs metadata, facts, claims, verdicts, runs, versions | Source of truth for queryable state |
| Local artifacts / exports | CLI JSON reports, eval outputs | Disposable or versioned exports, not canonical |

**Rule:** analytics engines (Polars/DuckDB) may read snapshots for evaluation;
they are not systems of record.

## 8. Failure, retry, and idempotency model

1. Every stage run is recorded in `PipelineRun` / stage-attempt records.
2. Stage outputs are keyed by explicit idempotency keys (see stage catalog).
3. Retries must be safe: re-running a successful stage with the same key does
   not duplicate business entities.
4. Partial failures stop downstream dependents; completed upstream artifacts remain reusable.
5. Provider/transient errors are retryable; semantic ambiguity is not retryable
   and becomes `UNVERIFIABLE` or stage-level unresolved.
6. Poison inputs (unsupported docs, schema-invalid model output after retries)
   fail closed with reason codes.

## 9. AI vs deterministic boundary

### LLM/ML may

- Propose candidate claims from transcript text
- Classify metric, claim type, timeframe, segment, qualifiers
- Rank relevant evidence spans
- Explain deterministic results in accessible language
- Route ambiguous cases toward review

### Code must

- Parse and convert numbers/units
- Resolve fiscal periods
- Select XBRL facts
- Perform growth/margin/period derivations
- Apply tolerances
- Emit final `SUPPORTED` / `CONTRADICTED` / `UNVERIFIABLE`
- Persist provenance and calculation traces

**Agentic orchestration** is deferred until typed tools and evaluation baselines
exist. Future agents may call the same stage operations; they must not bypass
deterministic verification.

## 10. Cross-cutting concerns

### 10.1 Observability

- Structured JSON logs with `run_id`, `stage`, `company_id`, `document_hash`
- Stage latency, success/failure, retry counts
- Model cost and token usage per extraction run
- OpenTelemetry-compatible tracing as the system grows

### 10.2 Evaluation

- Seed fixtures for one-company vertical slice
- Gold labels for claim spans, normalization, and verification
- Track precision/recall/F1, evidence overlap, verification accuracy,
  false-supported / false-contradicted rates, unverifiable reason distribution

### 10.3 Source compliance

- Public accessibility ≠ redistribution rights
- Source registry records terms, attribution, retention, rate limits
- Transcript provider selection requires documented evaluation before integration

### 10.4 Reproducibility

Record for each result:

- Source document hashes and identifiers
- Filing / XBRL identifiers
- Model name and prompt/schema versions
- Parser, selection, calculation, and tolerance policy versions
- Pipeline and code versions
- Timestamps

## 11. Phased rollout mapped to pipeline maturity

| Phase | Pipeline focus | Exit condition |
| --- | --- | --- |
| 0 | Specs, source registry, eval plan, ADRs | System + component designs approved for slice |
| 1 | Ingest → normalize → extract → verify → report for few companies | Reproducible CLI + automated tests |
| 2 | Evaluation suite, reliability, broader fiscal coverage | Measured quality/cost/latency/failures |
| 3 | Scheduled ingestion, durable multi-company platform | Queryable history without manual file ops |
| 4 | Guidance tracking, narrative change, research signals | Inspectable signals with historical baselines |
| 5 | Product APIs and user surfaces | User can inspect source → claim → calculation → verdict |

### First vertical slice (Phase 1 scope lock)

In scope:

- One permitted transcript + corresponding SEC facts
- Metrics: revenue, net income, diluted EPS, operating margin, gross margin,
  CapEx, YoY growth where applicable
- Full verification artifacts listed in §1.5

Out of scope for the slice:

- Scheduler / Dagster
- Multi-agent framework
- UI
- Vector DB
- Broad research-signal productization

## 12. Provisional technology defaults

These are working defaults pending ADRs after this design is reviewed:

| Concern | Default | Timing |
| --- | --- | --- |
| Language | Python 3.13 + `uv` | Phase 1 |
| Architecture | Modular monolith (`src/` layout) | Phase 1 |
| Boundary schemas | Pydantic v2 | Phase 1 |
| Domain math | `Decimal` + explicit units | Phase 1 |
| CLI | Typer | Phase 1 |
| Canonical DB | PostgreSQL + SQLAlchemy 2 + Alembic | Phase 1 |
| Raw store | Local content-addressed FS → S3-compatible | Phase 1 → 3 |
| Orchestration | In-process stages → Dagster | Phase 1 → 3 |
| Models | Provider-neutral hosted extractor port | Phase 1 |
| Quality | pytest, Hypothesis, Ruff, Pyright | Phase 1 |
| API/UI | FastAPI / web UI | Phase 5 (earlier only if needed) |

## 13. Open questions

These block or shape component design docs:

1. Which transcript provider passes compliance evaluation for the first
   non-fixture path?
2. Exact CIK/ticker identity strategy and corporate action handling scope for v1?
3. Tolerance policy defaults per metric class (absolute vs relative)?
4. Retention policy for raw model responses (full, redacted, or metadata-only)?
5. When to introduce Dagster vs remaining on CLI/in-process runner?
6. Minimum gold-set size and companies for Phase 2 gate?

## 14. Next documents

After this system design is reviewed and stage boundaries are locked:

1. `01-ingestion-and-source-adapters.md`
2. `02-immutable-storage-and-provenance.md`
3. `03-normalization-and-fiscal-semantics.md`
4. `04-claim-extraction.md`
5. `05-deterministic-verification.md`

Implementation scaffolding starts only after docs `01`–`05` cover the vertical
slice path and open questions affecting correctness/compliance are resolved or
explicitly deferred with mitigations.

## 15. Review checklist

- [ ] Stage list is complete for the vertical slice
- [ ] AI/deterministic boundary is accepted
- [ ] Storage topology is accepted
- [ ] Idempotency and failure model are accepted
- [ ] First-slice in/out scope is accepted
- [ ] Open questions owners/dates assigned
- [ ] Ready to write component doc `01`
