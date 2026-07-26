# EarningsTrace Project Starter

This document is the starting context for building **EarningsTrace** as a new,
independent project. It should eventually live at the root of the
`EarningsTrace` repository.

Kip is an earlier proof of concept and may be consulted for domain ideas, but
its architecture, schemas, assumptions, and hardcoded workflows must not be
copied automatically.

## 1. Product vision

**EarningsTrace helps individual investors evaluate whether a company's
performance, valuation, and management narrative justify further investment
consideration—all backed by source evidence.**

The product converts earnings calls and regulatory filings into structured,
traceable research. It should help a user answer:

> Is this company's financial performance and management narrative supported
> by evidence, and what should I investigate before making an investment
> decision?

EarningsTrace is a research and decision-support product. It does not provide
personalized financial advice or issue unqualified buy/sell instructions.

## 2. Core differentiation

Most earnings-call tools summarize what management said. EarningsTrace should
go further:

1. Extract material quantitative and qualitative claims.
2. Link each claim to exact transcript evidence.
3. Resolve the relevant company, metric, fiscal period, segment, and unit.
4. Compare historical quantitative claims with authoritative SEC facts.
5. Track whether guidance and management narratives remain consistent over
   time.
6. Show calculations, uncertainty, conflicts, and source provenance.

The central product principle is:

> Do not merely summarize a claim. Trace and test it.

## 3. Initial target user

The initial user is a self-directed individual investor who performs
fundamental research but does not have institutional data infrastructure.

Their main jobs to be done are:

- Understand an earnings call without reading the entire transcript.
- Separate supported financial statements from selective framing.
- Compare management commentary with filed financial results.
- Identify changes in guidance, risks, and operating narrative.
- Know what requires further investigation before considering an investment.

## 4. Product boundaries

### In scope

- US public companies.
- SEC EDGAR filings and XBRL company facts.
- Earnings-call transcripts acquired from explicitly permitted sources.
- Historical financial claims, growth statements, margins, guidance, and
  management narrative.
- Evidence-backed company research reports.
- Transparent calculations, confidence, and review states.

### Not in the first version

- Personalized portfolio advice.
- Automated trading or brokerage integration.
- Price targets presented as facts.
- Global regulatory filings.
- Social-media sentiment.
- High-frequency or real-time trading signals.
- An autonomous agent whose conclusions cannot be reproduced.

## 5. Trust and safety principles

1. **Evidence first:** Every extracted claim must point to an exact source span.
2. **Authoritative facts:** SEC filings are the primary source for reported US
   financial results.
3. **Deterministic verification:** Code—not an LLM—performs unit normalization,
   fiscal-period calculations, comparisons, and tolerance checks.
4. **Explicit uncertainty:** Missing, ambiguous, non-GAAP, or conflicting data
   must produce a clear unresolved state rather than a guess.
5. **Reproducibility:** Store source versions, filing identifiers, model names,
   prompt versions, calculation traces, and timestamps.
6. **No hidden score:** Every rating or signal must have documented inputs and
   methodology.
7. **Human review:** Low-confidence and high-impact conclusions must be
   reviewable.
8. **Source compliance:** Record source terms, licensing, rate limits, and
   collection method. Public accessibility is not assumed to grant unrestricted
   reuse.

## 6. AI and deterministic system boundary

### Appropriate uses of ML/LLMs

- Identify candidate claims in unstructured transcript text.
- Classify metric, claim type, timeframe, segment, and linguistic qualifiers.
- Detect narrative topics and changes across calls.
- Rank potentially relevant evidence.
- Explain deterministic results in accessible language.
- Route ambiguous cases to specialized tools or human review.

### Responsibilities that remain deterministic

- Numeric parsing and unit conversion.
- Fiscal calendar and period resolution.
- XBRL fact selection.
- YTD-to-quarter and annual-to-quarter derivations.
- Growth, margin, and valuation calculations.
- Tolerance application.
- Final support/contradiction status for quantitative claims.
- Provenance and audit records.

An agent may coordinate these operations, but it must use typed tools and
produce a trace. “Agentic” is not a goal by itself; measurable quality,
reliability, and explainability are the goals.

## 7. Core domain objects

The system should eventually define typed versions of:

- `Company`
- `SourceDocument`
- `DocumentSpan`
- `EarningsEvent`
- `FiscalPeriod`
- `FinancialFact`
- `Claim`
- `GuidanceClaim`
- `NarrativeTheme`
- `VerificationResult`
- `CalculationTrace`
- `ResearchSignal`
- `ReviewDecision`
- `PipelineRun`

Every claim and result should retain enough provenance to reconstruct why the
system reached its conclusion.

## 8. Proposed high-level workflow

```mermaid
flowchart LR
    Scheduler[IngestionScheduler] --> Sources[PermittedSources]
    Sources --> RawStore[ImmutableRawDocuments]
    RawStore --> Parsers[DocumentParsers]
    Parsers --> NormalizedStore[NormalizedDocumentsAndFacts]
    NormalizedStore --> ClaimExtractor[HybridClaimExtractor]
    ClaimExtractor --> ClaimStore[CanonicalClaims]
    ClaimStore --> VerificationEngine[DeterministicVerificationEngine]
    NormalizedStore --> VerificationEngine
    VerificationEngine --> ResearchEngine[ResearchAndRiskEngine]
    ResearchEngine --> Report[EvidenceBackedCompanyReport]
    Report --> ReviewQueue[HumanReviewQueue]
```

## 9. Phased development strategy

### Phase 0: Product and data specification

- Finalize the problem statement, user, product boundaries, and terminology.
- Select permitted transcript and financial-data sources.
- Define source provenance and compliance requirements.
- Design a representative evaluation set before choosing models.
- Write architecture decision records for major design choices.

**Exit condition:** A precise product requirements document, source registry,
domain glossary, initial evaluation plan, and one-company vertical-slice
specification exist.

### Phase 1: Trustworthy vertical slice

Build one complete path for a small set of companies and earnings periods:

1. Ingest an SEC filing and one corresponding transcript.
2. Preserve immutable raw source documents and metadata.
3. Normalize SEC facts and fiscal periods.
4. Extract a limited set of quantitative claims.
5. Verify those claims deterministically.
6. Return evidence, source facts, calculations, status, and reason codes.

Start with revenue, net income, diluted EPS, operating margin, gross margin,
capital expenditure, and year-over-year growth.

**Exit condition:** A reproducible command can process a fixture end to end, and
automated tests validate every result.

### Phase 2: Evaluation and reliability

- Create a manually labeled gold dataset.
- Measure claim extraction precision, recall, and F1.
- Measure evidence-span accuracy, normalization accuracy, and verification
  accuracy.
- Add retries, idempotency, caching, structured logs, and failure states.
- Add multi-company and non-calendar fiscal-year coverage.

**Exit condition:** Quality, cost, latency, and failure rates are reported from
a repeatable evaluation suite.

### Phase 3: Data platform

- Add scheduled ingestion.
- Introduce a durable relational database and object storage.
- Track document, model, prompt, schema, and pipeline versions.
- Support incremental updates and reprocessing.
- Add pipeline observability and data-quality checks.

**Exit condition:** The system can maintain a growing, queryable history without
manual file management.

### Phase 4: Research intelligence

- Track guidance versus subsequent actual results.
- Detect narrative and risk-factor changes over time.
- Add financial-health, valuation, and management-credibility components.
- Generate transparent research signals from documented features.
- Backtest whether historical signals correlate with defined future outcomes.

**Exit condition:** Every research signal is reproducible, evidence-backed, and
evaluated against historical baselines.

### Phase 5: User product

- Expose stable application APIs.
- Build company, earnings-event, claim, and evidence views.
- Add watchlists, comparisons, review workflows, and alerts.
- Deploy the application with authentication, monitoring, and usage controls.

**Exit condition:** A user can research a company from source document to final
report and inspect every supporting calculation.

## 10. Success metrics

The project must report measured values rather than vague claims.

### Data quality

- Source ingestion success rate
- Duplicate-document rate
- Fact normalization accuracy
- Fiscal-period resolution accuracy
- Provenance completeness

### AI quality

- Claim extraction precision, recall, and F1
- Evidence exact-match and overlap scores
- Claim-type and metric-classification accuracy
- Confidence calibration
- Cost and latency per document

### Verification quality

- Verification accuracy by claim type
- False-supported and false-contradicted rates
- Unverifiable rate and reason distribution
- Calculation reproducibility rate

### Product quality

- Time saved per earnings event
- Evidence views opened per report
- User corrections and review agreement
- Report completion and return usage

## 11. First implementation milestone

Do not begin with a crawler, UI, vector database, multi-agent framework, or
large schema.

The first milestone is:

> Given one permitted earnings-call transcript and its corresponding SEC facts,
> extract supported quantitative claims and produce fully traceable verification
> results through a reproducible local command.

Required outputs for each claim:

- Exact transcript evidence
- Canonical metric and claim type
- Claimed value, unit, period, and segment
- Selected SEC fact or derived value
- Filing and XBRL provenance
- Calculation trace
- Comparison policy and tolerance
- `SUPPORTED`, `CONTRADICTED`, or `UNVERIFIABLE`
- Structured reason code
- Extraction and verification confidence reported separately

## 12. Instructions for the coding agent

Before implementation:

1. Read this document completely.
2. Inspect Kip only to understand prior domain experiments.
3. Do not copy Kip's architecture or hardcoded AAPL/FY2017 behavior.
4. Propose a concise Phase 0 plan before selecting technologies.
5. Identify assumptions that affect source legality, correctness, or evaluation.
6. Prefer the smallest end-to-end vertical slice over broad scaffolding.
7. Add fixtures and tests alongside each domain rule.
8. Do not introduce an agent framework until typed deterministic tools and
   evaluation baselines exist.

The project is successful when its conclusions are inspectable and measurable,
not when it uses the largest number of technologies.
