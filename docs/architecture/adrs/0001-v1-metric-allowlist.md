# ADR 0001 — V1 Metric Allowlist for Normalization and Verification

| Field | Value |
| --- | --- |
| Status | Accepted |
| Date | 2026-07-26 |
| Decides | Which metrics are in scope for the first vertical slice |

## Context

EarningsTrace verifies quantitative earnings-call claims against SEC company
facts. Company facts contain hundreds of XBRL concepts. The first slice must
normalize only metrics that are:

1. Frequently discussed on earnings calls
2. Material to investor decision-making
3. Deterministically mappable to SEC GAAP facts (or an explicit formula)

## Decision

Adopt the **v1 metric allowlist** in [`config/metrics_v1.yaml`](../../../config/metrics_v1.yaml).

Canonical metrics:

| Canonical metric | Kind | Notes |
| --- | --- | --- |
| `revenue` | direct | Net sales / revenue |
| `gross_profit` | direct | |
| `gross_margin` | derived | `gross_profit / revenue` |
| `operating_income` | direct | |
| `operating_margin` | derived | `operating_income / revenue` |
| `net_income` | direct | Profit or loss; negative means loss |
| `diluted_eps` | direct | |
| `capex` | direct | Cash capex concept; confirm per issuer |
| `revenue_yoy_growth` | derived | Period-over-period revenue |
| `net_income_yoy_growth` | derived | Period-over-period net income |
| `diluted_eps_yoy_growth` | derived | Period-over-period diluted EPS |

## Consequences

- Normalization and claim extraction for the vertical slice may only emit these
  canonical metrics (plus explicit unresolved/out-of-allowlist reason codes).
- “Net loss” is not a separate metric; it is `net_income` with a negative value.
- “Net revenue” maps to `revenue`.
- Segment revenue, guidance, non-GAAP/adjusted metrics, units, and market share
  are **out of v1**.
- Expanding the allowlist requires a new ADR or a version bump of
  `metrics_v1.yaml` → `metrics_v2.yaml`.

## Out of scope for v1

- Product/segment/geography revenue
- Guidance ranges and beats/misses tracking
- Non-GAAP / adjusted earnings
- Free cash flow (candidate for v1.5; needs explicit formula)
- Operating cash flow (candidate for v1.5)
- Qualitative MD&A claims
