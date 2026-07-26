# Understanding `companyfacts.json` and DEI

Beginner-friendly guide to the SEC company facts file used by EarningsTrace.
No prior finance background required.

Related code: [`scripts/fetch_sec_documents.py`](../../scripts/fetch_sec_documents.py)

---

## 1. What is `companyfacts.json`?

It is a **machine-readable dump of a company’s tagged financial numbers** that
the SEC extracts from XBRL filings (10-K, 10-Q, and similar).

Plain analogy:

> Imagine every important number Apple reports is written on a sticky note with
> a standard label (“Net Income”, “Assets”, …). `companyfacts.json` is the box
> containing all those sticky notes over many years.

It is **not**:

- a human-readable annual report
- a finished income-statement table
- limited to the year folder you saved it under

### Why the file can include dates through 2025 even in an `AAPL/2017/` folder

The SEC company-facts API returns the **full available history** for the
company. Our download script’s `--year` argument mainly:

1. chooses the output folder name, and
2. filters downloaded HTML filings (10-K / 10-Q)

It does **not** ask SEC for “2017-only facts.”  
For verification, code must **select** the correct period rows from the full
file.

---

## 2. Top-level shape

```text
companyfacts.json
├── cik            # SEC company ID (Apple = 320193)
├── entityName     # "Apple Inc."
└── facts
    ├── dei        # Document & Entity Information (cover-page identity)
    └── us-gaap    # US accounting metrics (performance / financial position)
```

Example from Apple:

| Field | Example value |
| --- | --- |
| `cik` | `320193` |
| `entityName` | `Apple Inc.` |
| `facts.dei` | 2 concepts in the current Apple dump |
| `facts.us-gaap` | ~500 concepts |

Some companies may also include other taxonomies (for example IFRS). US large
cap filings are usually dominated by `us-gaap`.

---

## 3. Nested structure under each concept

```text
facts
└── us-gaap (or dei)
    └── ConceptName
        ├── label
        ├── description
        └── units
            └── USD | shares | USD/shares | ...
                └── [ { one reported value }, { another }, ... ]
```

Each item in the list is **one reported fact**, typically with fields like:

| Field | Meaning in plain English |
| --- | --- |
| `val` | The number itself |
| `start` | Period start date (for duration metrics like revenue) |
| `end` | Period end date, or “as-of” date for point-in-time metrics |
| `fy` | Fiscal year label used in that filing |
| `fp` | Period focus: `FY`, `Q1`, `Q2`, `Q3` |
| `form` | Filing type: `10-K`, `10-Q`, amendments, etc. |
| `filed` | Date the filing was submitted to the SEC |
| `accn` | Accession number (unique filing ID) |
| `frame` | SEC period frame label when present (e.g. `CY2017`) |

### Concrete Apple example

Annual net income for the year ending 2017-09-30:

```json
{
  "start": "2016-09-25",
  "end": "2017-09-30",
  "val": 48351000000,
  "fy": 2017,
  "fp": "FY",
  "form": "10-K",
  "filed": "2017-11-03",
  "accn": "0000320193-17-000070"
}
```

Plain English: Apple’s full-year profit for that period was **$48.351 billion**,
reported in the FY2017 10-K.

---

## 4. `dei` vs `us-gaap`

| Taxonomy | Stands for | What it answers | EarningsTrace priority |
| --- | --- | --- | --- |
| `dei` | Document and Entity Information | Who is this company / cover-page identity | Low for first verification slice |
| `us-gaap` | US Generally Accepted Accounting Principles | Revenue, profit, assets, EPS, etc. | **High** — primary verification ground truth |

Rule of thumb:

- **DEI** = form header / identity fields  
- **US-GAAP** = the financial statement numbers used to check earnings-call claims

---

## 5. What is DEI?

DEI is a **shared SEC vocabulary** for document and entity cover information.

- The **names are shared** across companies (same labels).
- The **values are company-specific**.
- A given company’s `companyfacts.json` may include only a **subset** of DEI
  names (often the numeric ones that form a time series).

In the current Apple company-facts file used in this repo, only these two DEI
concepts appear:

1. `EntityCommonStockSharesOutstanding`
2. `EntityPublicFloat`

That does **not** mean DEI only has two fields total. It means only those two
are present in this company-facts dump.

---

## 6. DEI names explained

### Present in Apple `companyfacts.json`

#### `EntityCommonStockSharesOutstanding`

- **Label:** Entity Common Stock, Shares Outstanding
- **Plain meaning:** How many common shares exist / are outstanding, as stated
  on the report cover.
- **Unit:** `shares`
- **Analogy:** If the company is a pizza, this is how many slices exist.
- **Not:** stock price, your personal holdings, or profit.
- **Apple example (approx.):** about 5.25B shares as of 2017-01-20.

#### `EntityPublicFloat`

- **Label:** Entity Public Float
- **Plain meaning:** Approximate market value of shares held by the public
  (non-affiliates), usually measured for the 10-K cover as of the end of the
  second fiscal quarter.
- **Unit:** `USD`
- **Analogy:** Dollar value of slices owned by normal public investors.
- **Used for:** SEC filer-size / reporting-category rules more than performance
  analysis.
- **Apple example:** about $747.5B as of 2017-03-31.

### Common DEI names in the broader SEC vocabulary

These often appear on filing covers / XBRL instances. Many are text or
one-off fields and may **not** appear in `companyfacts.json`.

| DEI name | Plain meaning |
| --- | --- |
| `EntityRegistrantName` | Legal company name |
| `EntityCentralIndexKey` | CIK number |
| `TradingSymbol` | Stock ticker (e.g. AAPL) |
| `EntityCommonStockSharesOutstanding` | Number of shares outstanding |
| `EntityPublicFloat` | Public float in dollars |
| `DocumentType` | Filing type (`10-K`, `10-Q`, …) |
| `DocumentPeriodEndDate` | Period end date for the document |
| `DocumentFiscalYearFocus` | Fiscal year the document focuses on |
| `DocumentFiscalPeriodFocus` | `FY` / `Q1` / `Q2` / `Q3` |
| `CurrentFiscalYearEndDate` | Month/day the fiscal year ends |
| `EntityFilerCategory` | SEC filer size category |
| `AmendmentFlag` | Whether the filing is an amendment |
| `EntityCurrentReportingStatus` | Current reporting status flag |
| `EntityVoluntaryFilers` | Whether the filer is voluntary |
| `EntityWellKnownSeasonedIssuer` | WKSI status |

The full DEI taxonomy can include additional tags over time. Treat this table as
the practical starter set, not an exhaustive legal taxonomy dump.

---

## 7. Important US-GAAP concepts (for verification)

These are the kinds of metrics EarningsTrace cares about first:

| Concept name | Plain meaning |
| --- | --- |
| `RevenueFromContractWithCustomerExcludingAssessedTax` | Modern revenue tag (money from customers) |
| `SalesRevenueNet` | Older / deprecated revenue tag (still present historically) |
| `GrossProfit` | Revenue minus cost of products/services sold |
| `OperatingIncomeLoss` | Profit from core operations |
| `NetIncomeLoss` | Bottom-line profit/loss |
| `EarningsPerShareDiluted` | Profit per diluted share |
| `Assets` | What the company owns/controls at a point in time |

### Gotcha: same idea, multiple tags

Apple FY2017 revenue (~$229.234B) can appear under both:

- `SalesRevenueNet` (older tag)
- `RevenueFromContractWithCustomerExcludingAssessedTax` (newer tag)

Verification code must choose concepts with explicit rules — never guess.

### Gotcha: same number repeated in later filings

FY2017 net income can appear in:

- the original FY2017 10-K, and
- later 10-Ks as a comparison year

Same `val`, different `fy` / `filed` / `accn`. Selection must use period bounds
(`start` / `end`) and filing provenance carefully.

### Gotcha: full year vs quarter can share an `end` date

For the same `end` (e.g. `2017-09-30`):

- a row with `start` about one year earlier ≈ full year
- a row with `start` about one quarter earlier ≈ one quarter

Always inspect `start` and `end` together.

---

## 8. How EarningsTrace should use this file

### Primary use

Use `us-gaap` facts as authoritative ground truth when checking quantitative
earnings-call claims:

- claimed value / unit / period from transcript evidence
- selected SEC fact from company facts
- deterministic comparison → `SUPPORTED` | `CONTRADICTED` | `UNVERIFIABLE`

### Secondary use

Use `dei` only when identity / shares / float context is needed. It is usually
**not** central to the first verification milestone.

### Keep raw immutable

Store the full downloaded `companyfacts.json` as raw evidence. If you need a
year-filtered view, create a **derived** file later; do not pretend the raw SEC
payload was year-scoped.

---

## 9. Quick mental model

1. `companyfacts.json` = all tagged sticky notes for one company.  
2. `dei` = who/what cover-page identity.  
3. `us-gaap` = financial numbers used for verification.  
4. Folder year ≠ file contents year range.  
5. Selecting the right row is a deterministic engineering problem.

---

## 10. Related project docs

- Product source of truth: [`EARNINGSTRACE_STARTER.md`](../../EARNINGSTRACE_STARTER.md)
- Pipeline design: [`docs/design/00-pipeline-system-design.md`](../design/00-pipeline-system-design.md)
- Ingestion design: [`docs/design/01-ingestion-and-source-adapters.md`](../design/01-ingestion-and-source-adapters.md)
