# EarningsTrace Design Documents

This folder holds engineering design documents for EarningsTrace. We write and
review design before implementation.

## Reading order

| Status | Document | Purpose |
| --- | --- | --- |
| Accepted | [00-pipeline-system-design.md](00-pipeline-system-design.md) | End-to-end pipeline architecture and stage map |
| Draft | [01-ingestion-and-source-adapters.md](01-ingestion-and-source-adapters.md) | SEC and transcript adapters, source registry, compliance |
| Planned | 02-immutable-storage-and-provenance.md | Raw object store, content hashing, run ledger |
| Planned | 03-normalization-and-fiscal-semantics.md | Parsers, XBRL facts, fiscal period resolution |
| Planned | 04-claim-extraction.md | Model port, schemas, evidence spans, confidence |
| Planned | 05-deterministic-verification.md | Fact selection, calculations, tolerances, verdicts |
| Planned | 06-evaluation-and-quality.md | Gold sets, metrics, regression gates |
| Planned | 07-orchestration-and-interfaces.md | CLI first; Dagster later; future APIs and agent tools |
| Planned | 08-research-signals-and-reporting.md | Signals and reports after verification baseline |

## Workflow

1. Review and lock the system design (`00`) — **accepted** (amend as needed).
2. For each component doc in order:
   - Draft the design
   - Approve it
   - Implement that component (tests + vertical-slice path)
   - Then move to the next design doc
3. Convert settled decisions into short ADRs under `docs/architecture/adrs/`
   when a choice becomes durable.
4. Docs `06`–`08` are deferred until the ingest → verify slice needs them.

Current focus: approve and implement `01`, then design `02`.

## Component doc template

Each component design document should include:

1. Problem statement
2. Goals and non-goals
3. Constraints
4. Proposed design
5. Interfaces and contracts
6. Data model
7. Failure handling and idempotency
8. Testing and evaluation strategy
9. Rollout plan
10. Open questions
11. Alternatives considered

## Related product context

- Product source of truth: [`EARNINGSTRACE_STARTER.md`](../../EARNINGSTRACE_STARTER.md)
- Cursor agent rules: [`.cursor/rules/earningstrace-core.mdc`](../../.cursor/rules/earningstrace-core.mdc)
- V1 metric allowlist ADR: [`docs/architecture/adrs/0001-v1-metric-allowlist.md`](../architecture/adrs/0001-v1-metric-allowlist.md)
- V1 metric config: [`config/metrics_v1.yaml`](../../config/metrics_v1.yaml)
- Company facts primer: [`docs/guides/companyfacts-and-dei.md`](../guides/companyfacts-and-dei.md)
