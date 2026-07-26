# 01 — Ingestion and Source Adapters

| Field | Value |
| --- | --- |
| Status | Draft |
| Owner | EarningsTrace engineering |
| Last updated | 2026-07-26 |
| Parent | [00-pipeline-system-design.md](00-pipeline-system-design.md) |
| Next | [02-immutable-storage-and-provenance.md](02-immutable-storage-and-provenance.md) (planned) |

## 1. Problem statement

EarningsTrace must bring two kinds of external documents into the system before
any claim can be traced or verified:

1. **Authoritative financial facts** from SEC EDGAR / company facts APIs.
2. **Earnings-call transcripts** from explicitly permitted sources.

Ingress is not “download some files.” It is the trust boundary where licensing,
identity, rate limits, provenance, and immutability are established. If this
layer is wrong, every downstream verification result is compromised.

## 2. Goals and non-goals

### Goals

1. Allow only **source-registry-approved** adapters to fetch data.
2. Persist every successful fetch as an **immutable raw artifact** with full
   provenance metadata.
3. Make fetches **idempotent** and safe to retry.
4. Support a **fixture path** for deterministic local development and tests.
5. Keep adapter implementations swappable behind stable ports.
6. Record compliance attributes (license, attribution, retention, rate limits)
   for every source used in a run.

### Non-goals

- Building a general-purpose web crawler.
- Scraping sites without documented permission.
- Resolving all corporate-action / ticker history edge cases in v1.
- Scheduling / backfills (orchestration doc; Dagster later).
- Parsing, normalization, or claim extraction (docs 03–05).
- Choosing a final commercial transcript vendor in this doc alone — this doc
  defines the evaluation gate and adapter shape; selection is an explicit
  decision after checklist evidence.

## 3. Constraints

| Constraint | Implication |
| --- | --- |
| SEC is authoritative for reported US results | SEC adapter is required for the vertical slice |
| Public accessibility ≠ reuse rights | Transcript adapters need documented terms before production use |
| Local-first / cloud-ready | HTTP clients and storage ports must not assume cloud-only infra |
| Reproducibility | Every fetch must record URI, headers/policy version, retrieved-at, content hash |
| Fair access | Respect SEC fair-access headers and provider rate limits |
| Vertical slice first | Prefer fixture + one live SEC path over many half-built providers |

## 4. Proposed design

### 4.1 High-level flow

```mermaid
flowchart LR
    Request[IngestRequest] --> Registry[SourceRegistry]
    Registry -->|approved| Router[AdapterRouter]
    Router --> SecAdapter[SecCompanyFactsAdapter]
    Router --> TranscriptAdapter[TranscriptAdapter]
    Router --> FixtureAdapter[FixtureAdapter]
    SecAdapter --> FetchResult[FetchResult]
    TranscriptAdapter --> FetchResult
    FixtureAdapter --> FetchResult
    FetchResult --> RawPersist[ImmutableRawPersistPort]
    RawPersist --> RawRef[RawDocumentRef]
```

### 4.2 Components

#### SourceRegistry

Operator-maintained catalog of allowed sources. A fetch is rejected if the
requested `source_id` is missing, disabled, or missing required compliance
fields.

Minimum fields per registry entry:

- `source_id` (stable string)
- `source_type`: `sec_edgar` | `transcript_provider` | `fixture`
- `display_name`
- `base_url` / endpoint template (if applicable)
- `license_summary`
- `attribution_requirements`
- `retention_policy`
- `rate_limit_policy`
- `collection_method`: `official_api` | `licensed_api` | `operator_supplied_fixture`
- `robots_or_tos_notes`
- `status`: `approved` | `candidate` | `disabled`
- `adapter_key` (maps to concrete adapter implementation)
- `reviewed_at`, `reviewed_by`

#### AdapterRouter

Resolves `(source_id, document_kind)` → adapter implementation. Does not fetch
itself.

#### Source adapters

Each adapter implements the same port and returns bytes + structured fetch
metadata. Adapters never write business canonical tables directly; they return
a `FetchResult` that the ingestion application service persists through the raw
store port.

Planned adapters for the vertical slice:

| Adapter | Role |
| --- | --- |
| `SecCompanyFactsAdapter` | Fetch SEC company facts JSON for a CIK |
| `SecSubmissionMetadataAdapter` (optional early) | Resolve recent filings / accession metadata if needed for provenance |
| `FixtureAdapter` | Load operator-supplied transcript/facts fixtures with declared license notes |
| `TranscriptHttpAdapter` | Generic HTTP/API adapter bound only to **approved** registry entries |

#### Ingestion application service

Orchestrates:

1. Validate request
2. Check registry approval
3. Call adapter
4. Compute content hash
5. Persist raw blob + metadata via storage port
6. Emit `RawDocumentRef` and stage result for the run ledger

### 4.3 Identity inputs

For v1, ingestion accepts:

- `ticker` **or** `cik` (CIK preferred when known)
- Optional `company_name` for logging only (not identity authority)
- `fiscal_period` or `event_date` hint for transcript selection
- `document_kinds`: e.g. `sec_company_facts`, `earnings_transcript`

**Ticker → CIK resolution** uses an explicit, versioned mapping source (SEC
company tickers JSON or equivalent). Ambiguous mappings fail closed with reason
code `IDENTITY_AMBIGUOUS` rather than guessing.

### 4.4 Transcript source strategy

1. **Always supported:** `FixtureAdapter` for local/dev/eval.
2. **Candidate live sources:** evaluated with the checklist in §8 before
   `status=approved`.
3. **No scraping adapter** in v1 codebase paths used by default CLI.

This keeps the vertical slice unblocked while preventing accidental noncompliant
collection.

## 5. Interfaces and contracts

### 5.1 Ports (logical)

```text
SourceAdapter.fetch(request: FetchRequest) -> FetchResult

RawStore.put_if_absent(bytes, metadata) -> RawDocumentRef

SourceRegistry.get(source_id) -> SourceDescriptor | None
SourceRegistry.require_approved(source_id) -> SourceDescriptor  # raises if not approved
```

### 5.2 FetchRequest

Logical fields:

- `run_id`
- `source_id`
- `company_ref` (`cik` and/or `ticker`)
- `document_kind`
- `selector` (provider-specific: fiscal period, event date, accession, fixture path)
- `client_metadata` (user-agent policy version, request id)

### 5.3 FetchResult

Logical fields:

- `source_id`
- `document_kind`
- `retrieved_at`
- `request_url` (or fixture path)
- `http_status` (if HTTP)
- `response_headers_subset` (safe subset only)
- `media_type`
- `content_bytes`
- `content_sha256`
- `provider_document_id` (if any)
- `license_snapshot` (copy of registry compliance fields at fetch time)
- `adapter_version`
- `raw_fetch_trace_id`

### 5.4 IngestCommand (CLI / application entry)

Example shape for the first milestone:

```text
ingest-documents \
  --company AAPL \
  --cik 0000320193 \
  --source-sec sec_company_facts \
  --source-transcript fixture:apple_fy2024_q1 \
  --run-id <uuid>
```

Live transcript source flags are enabled only when registry status is
`approved`.

### 5.5 Reason codes (ingestion)

| Code | Meaning |
| --- | --- |
| `SOURCE_NOT_REGISTERED` | Unknown source_id |
| `SOURCE_NOT_APPROVED` | Candidate/disabled source blocked |
| `IDENTITY_AMBIGUOUS` | Ticker/CIK mapping not unique |
| `IDENTITY_NOT_FOUND` | Company identity not found |
| `RATE_LIMITED` | Provider throttled request |
| `PROVIDER_ERROR` | Non-success provider response |
| `EMPTY_PAYLOAD` | Successful transport but empty body |
| `HASH_MISMATCH` | Re-read verification failed |
| `FIXTURE_MISSING` | Fixture path/id not found |
| `SELECTOR_UNRESOLVED` | Could not resolve event/filing selector |

## 6. Data model (ingestion-facing)

Ingestion owns creation of raw ingress records. Canonical relational shapes are
finalized in doc 02; required fields here:

### RawDocument metadata

- `raw_document_id`
- `content_sha256`
- `object_uri`
- `byte_size`
- `media_type`
- `source_id`
- `document_kind`
- `company_cik` (nullable until resolved)
- `provider_document_id`
- `request_url_or_path`
- `retrieved_at`
- `license_snapshot_json`
- `adapter_key`
- `adapter_version`
- `run_id` (first-seen run; later runs may reference same hash)

### SourceRegistryEntry

As listed in §4.2; stored as versioned config (YAML/JSON in repo for v1 is
acceptable; DB-backed later).

### FetchAttempt (run ledger side)

- `attempt_id`, `run_id`, `source_id`, `started_at`, `ended_at`
- `status`: `succeeded` | `failed` | `skipped`
- `reason_code` (nullable)
- `raw_document_id` (nullable)
- `http_status` (nullable)

## 7. Failure handling and idempotency

### Idempotency key

For HTTP/API fetches:

```text
idempotency_key = sha256(source_id + document_kind + canonical_selector + content_sha256)
```

Practical persistence rule:

- Blob store key = `content_sha256` (content-addressed).
- If blob exists, do not rewrite bytes.
- Metadata upsert may refresh last-seen run linkage without mutating prior
  provenance rows (append-only fetch attempts).

For fixtures:

```text
idempotency_key = sha256(source_id + fixture_id + content_sha256)
```

### Retry policy

| Failure | Retry? | Notes |
| --- | --- | --- |
| `RATE_LIMITED` | Yes, bounded exponential backoff | Honor `Retry-After` when present |
| Transient `PROVIDER_ERROR` (5xx/timeout) | Yes, bounded | |
| `SOURCE_NOT_APPROVED` | No | |
| `IDENTITY_*` | No | Fix inputs/mapping |
| `SELECTOR_UNRESOLVED` | No | |
| `EMPTY_PAYLOAD` | No (or single confirmation retry) | Prefer fail closed |

Failed attempts are recorded; successful prior raw docs remain reusable.

## 8. Source compliance checklist

A transcript (or any non-SEC) source may move from `candidate` → `approved`
only when all items are documented:

1. **Rights:** What reuse/storage/derivation rights are granted?
2. **Attribution:** Required notices, if any.
3. **Retention:** How long may raw text be stored? Redistribution limits?
4. **Access method:** Official API, licensed feed, or operator-supplied only?
5. **Rate limits / ToS:** Documented and implementable in adapter.
6. **Coverage:** Companies/periods sufficient for eval set?
7. **Stability:** Document IDs and payload schema stability.
8. **Cost:** Fit for local-first development and early product.
9. **Exit plan:** Can fixtures + alternate adapter replace the provider?

SEC EDGAR access must still record:

- User-Agent policy compliance
- Fair access / rate-limit behavior
- Endpoint versions used (e.g. company facts API)

Checklist outcomes live in `docs/source-registry.md` (to be created alongside
implementation of registry config).

## 9. Testing and evaluation strategy

### Unit tests

- Registry approval gating
- Adapter request URL construction / fixture path resolution
- Hash computation stability
- Reason-code mapping for common HTTP failures
- Ticker/CIK ambiguity cases

### Integration tests

- Live SEC company-facts fetch for a known CIK (network-marked, optional in CI)
- Fixture transcript + facts ingest produces stable `content_sha256`
- Re-running ingest does not duplicate blobs

### Compliance tests

- Attempting a `candidate` source in default CLI fails with `SOURCE_NOT_APPROVED`
- Fetch metadata includes license snapshot

### Fixtures for vertical slice

Provide at least one pack:

- `company` identity file (ticker, CIK)
- `sec_company_facts` raw JSON fixture (and/or recorded live snapshot)
- `earnings_transcript` text/JSON fixture with declared source notes

## 10. Rollout plan

### Phase A — Design lock (this doc)

- Accept adapter ports, registry fields, reason codes, fixture strategy.

### Phase B — Vertical slice implementation

1. Registry config + approval gate
2. Fixture adapter
3. SEC company facts adapter
4. Ingestion service writing through raw store port
5. CLI `ingest-documents` (or equivalent stage entry)

### Phase C — Live transcript adapter

- Complete checklist for one provider
- Implement `TranscriptHttpAdapter` binding
- Add eval coverage for provider schema drift

### Phase D — Platformization

- Scheduled ingest (orchestration doc)
- Broader filing types beyond company facts as needed by verification

## 11. Open questions

1. Exact SEC endpoints required beyond company facts for first verification
   metrics (company facts alone may suffice for many GAAP concepts).
2. First transcript provider candidate list to evaluate (names + license URLs).
3. Whether v1 registry lives as versioned YAML in-repo or DB table from day one.
4. User-Agent / contact identity string for SEC fair access.
5. How strictly we pin and snapshot live SEC payloads into fixtures for CI
   hermeticity.

## 12. Alternatives considered

| Alternative | Why not (for now) |
| --- | --- |
| Scrape IR pages / random transcript sites | Compliance and brittleness risk |
| Build provider-specific scrapers before registry | Encourages unapproved collection |
| Message-queue ingestion from day one | Unnecessary for single-command slice |
| Only live network fetches in tests | Non-hermetic CI; harder reproducibility |
| Skip fixtures and wait for vendor contract | Blocks deterministic vertical slice |

## 13. Review checklist

- [ ] Registry approval gate accepted
- [ ] Adapter port / FetchResult shape accepted
- [ ] Fixture-first transcript strategy accepted
- [ ] SEC company-facts adapter in first-slice scope accepted
- [ ] Reason codes accepted
- [ ] Compliance checklist accepted
- [ ] Ready to write doc `02` (storage/provenance) and/or implement Phase B after `02`
