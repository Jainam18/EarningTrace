#!/usr/bin/env python3
"""Fetch SEC financial facts and filing documents for a company and year.

Uses official SEC EDGAR / data.sec.gov APIs (no scraping). Requires a
descriptive User-Agent with contact email per SEC fair-access policy.

Examples:
  export SEC_USER_AGENT="EarningsTrace your.email@example.com"
  python scripts/fetch_sec_documents.py --company AAPL --year 2024
  python scripts/fetch_sec_documents.py --cik 320193 --year 2024 --forms 10-K,10-Q
  python scripts/fetch_sec_documents.py --company MSFT --year 2023 --skip-documents
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
SEC_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"

DEFAULT_FORMS = ("10-K", "10-Q", "10-K/A", "10-Q/A")
DEFAULT_MIN_INTERVAL_SECONDS = 0.12  # stay under ~10 req/s
ADAPTER_VERSION = "0.1.0"


class FetchError(Exception):
    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code
        self.message = message


@dataclass(frozen=True)
class CompanyIdentity:
    cik: str  # zero-padded 10 digits
    ticker: str | None
    name: str | None


@dataclass
class FetchMeta:
    source_id: str
    document_kind: str
    request_url: str
    retrieved_at: str
    http_status: int
    media_type: str
    content_sha256: str
    byte_size: int
    adapter_version: str
    company_cik: str
    provider_document_id: str | None = None
    local_path: str | None = None


class SecClient:
    def __init__(self, user_agent: str, min_interval_seconds: float) -> None:
        self.user_agent = user_agent
        self.min_interval_seconds = min_interval_seconds
        self._last_request_at = 0.0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        wait = self.min_interval_seconds - elapsed
        if wait > 0:
            time.sleep(wait)

    def get_bytes(self, url: str) -> tuple[bytes, int, str]:
        self._throttle()
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "application/json, text/html, */*",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read()
                # urllib may already decompress gzip; keep content as returned
                status = getattr(response, "status", 200)
                media_type = response.headers.get_content_type() or "application/octet-stream"
                self._last_request_at = time.monotonic()
                return raw, status, media_type
        except urllib.error.HTTPError as exc:
            self._last_request_at = time.monotonic()
            body = exc.read().decode("utf-8", errors="replace")[:300]
            if exc.code == 429:
                raise FetchError("RATE_LIMITED", f"SEC rate limited {url}: {body}") from exc
            if exc.code == 404:
                raise FetchError("PROVIDER_ERROR", f"Not found: {url}") from exc
            if exc.code == 403:
                raise FetchError(
                    "PROVIDER_ERROR",
                    f"Forbidden (403) for {url}. Check SEC_USER_AGENT includes "
                    f"app name and contact email. Body: {body}",
                ) from exc
            raise FetchError("PROVIDER_ERROR", f"HTTP {exc.code} for {url}: {body}") from exc
        except urllib.error.URLError as exc:
            self._last_request_at = time.monotonic()
            raise FetchError("PROVIDER_ERROR", f"Network error for {url}: {exc}") from exc

    def get_json(self, url: str) -> tuple[Any, int]:
        raw, status, _ = self.get_bytes(url)
        if not raw:
            raise FetchError("EMPTY_PAYLOAD", f"Empty response from {url}")
        try:
            return json.loads(raw.decode("utf-8")), status
        except json.JSONDecodeError as exc:
            raise FetchError("PROVIDER_ERROR", f"Invalid JSON from {url}: {exc}") from exc


def pad_cik(cik: str | int) -> str:
    digits = "".join(ch for ch in str(cik) if ch.isdigit())
    if not digits:
        raise FetchError("IDENTITY_NOT_FOUND", f"Invalid CIK: {cik!r}")
    return digits.zfill(10)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_hex(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def resolve_company(
    client: SecClient,
    *,
    ticker: str | None,
    cik: str | None,
) -> CompanyIdentity:
    if cik:
        padded = pad_cik(cik)
        # Enrich name/ticker from tickers map when possible
        tickers, _ = client.get_json(SEC_TICKERS_URL)
        matches = [
            row
            for row in tickers.values()
            if pad_cik(row.get("cik_str", "")) == padded
        ]
        if not matches:
            return CompanyIdentity(cik=padded, ticker=None, name=None)
        if ticker:
            ticker_u = ticker.upper()
            narrowed = [m for m in matches if str(m.get("ticker", "")).upper() == ticker_u]
            if len(narrowed) == 1:
                m = narrowed[0]
                return CompanyIdentity(
                    cik=padded,
                    ticker=str(m.get("ticker")),
                    name=str(m.get("title")) if m.get("title") else None,
                )
            if len(narrowed) > 1:
                raise FetchError(
                    "IDENTITY_AMBIGUOUS",
                    f"Multiple ticker matches for CIK {padded} and ticker {ticker_u}",
                )
        # Prefer first exact CIK hit; SEC map may list multiple share classes
        if len(matches) > 1 and not ticker:
            # Still unique CIK identity; pick first for display only
            pass
        m = matches[0]
        return CompanyIdentity(
            cik=padded,
            ticker=str(m.get("ticker")) if m.get("ticker") else None,
            name=str(m.get("title")) if m.get("title") else None,
        )

    assert ticker is not None
    ticker_u = ticker.upper()
    tickers, _ = client.get_json(SEC_TICKERS_URL)
    matches = [
        row
        for row in tickers.values()
        if str(row.get("ticker", "")).upper() == ticker_u
    ]
    if not matches:
        raise FetchError("IDENTITY_NOT_FOUND", f"Ticker not found in SEC map: {ticker_u}")
    if len(matches) > 1:
        # Same ticker string should be unique in SEC map; fail closed if not
        ciks = {pad_cik(m["cik_str"]) for m in matches}
        if len(ciks) > 1:
            raise FetchError(
                "IDENTITY_AMBIGUOUS",
                f"Ticker {ticker_u} maps to multiple CIKs: {sorted(ciks)}",
            )
    m = matches[0]
    return CompanyIdentity(
        cik=pad_cik(m["cik_str"]),
        ticker=str(m.get("ticker")),
        name=str(m.get("title")) if m.get("title") else None,
    )


def iter_recent_filings(submissions: dict[str, Any]) -> list[dict[str, str]]:
    """Flatten recent + filed prior-period submission rows into filing dicts."""
    recent = submissions.get("filings", {}).get("recent", {})
    keys = [
        "accessionNumber",
        "filingDate",
        "reportDate",
        "form",
        "primaryDocument",
        "primaryDocDescription",
    ]
    if not recent or "accessionNumber" not in recent:
        return []

    count = len(recent["accessionNumber"])
    filings: list[dict[str, str]] = []
    for i in range(count):
        row = {k: str(recent.get(k, [""] * count)[i] or "") for k in keys}
        filings.append(row)

    # Older filings may live in separate files referenced by filings.files
    return filings


def filing_in_year(filing: dict[str, str], year: int) -> bool:
    year_s = str(year)
    filing_date = filing.get("filingDate", "")
    report_date = filing.get("reportDate", "")
    return filing_date.startswith(year_s) or report_date.startswith(year_s)


def filing_document_url(cik: str, accession: str, primary_document: str) -> str:
    cik_int = str(int(cik))  # archives path drops leading zeros
    accession_nodash = accession.replace("-", "")
    return f"{SEC_ARCHIVES_BASE}/{cik_int}/{accession_nodash}/{primary_document}"


def persist_fetch(
    out_dir: Path,
    *,
    filename: str,
    content: bytes,
    meta: FetchMeta,
) -> FetchMeta:
    path = out_dir / filename
    write_bytes(path, content)
    meta.local_path = str(path)
    write_json(path.with_suffix(path.suffix + ".meta.json"), asdict(meta))
    return meta


def fetch_company_facts(
    client: SecClient,
    identity: CompanyIdentity,
    out_dir: Path,
) -> FetchMeta:
    url = SEC_COMPANY_FACTS_URL.format(cik=identity.cik)
    raw, status, media_type = client.get_bytes(url)
    if not raw:
        raise FetchError("EMPTY_PAYLOAD", f"Empty company facts for CIK {identity.cik}")
    meta = FetchMeta(
        source_id="sec_edgar",
        document_kind="sec_company_facts",
        request_url=url,
        retrieved_at=utc_now_iso(),
        http_status=status,
        media_type=media_type or "application/json",
        content_sha256=sha256_hex(raw),
        byte_size=len(raw),
        adapter_version=ADAPTER_VERSION,
        company_cik=identity.cik,
        provider_document_id=f"companyfacts/CIK{identity.cik}",
    )
    return persist_fetch(out_dir, filename="companyfacts.json", content=raw, meta=meta)


def fetch_submissions(
    client: SecClient,
    identity: CompanyIdentity,
    out_dir: Path,
) -> tuple[dict[str, Any], FetchMeta]:
    url = SEC_SUBMISSIONS_URL.format(cik=identity.cik)
    raw, status, media_type = client.get_bytes(url)
    if not raw:
        raise FetchError("EMPTY_PAYLOAD", f"Empty submissions for CIK {identity.cik}")
    payload = json.loads(raw.decode("utf-8"))
    meta = FetchMeta(
        source_id="sec_edgar",
        document_kind="sec_submissions",
        request_url=url,
        retrieved_at=utc_now_iso(),
        http_status=status,
        media_type=media_type or "application/json",
        content_sha256=sha256_hex(raw),
        byte_size=len(raw),
        adapter_version=ADAPTER_VERSION,
        company_cik=identity.cik,
        provider_document_id=f"submissions/CIK{identity.cik}",
    )
    persist_fetch(out_dir, filename="submissions.json", content=raw, meta=meta)
    return payload, meta


def fetch_year_documents(
    client: SecClient,
    identity: CompanyIdentity,
    submissions: dict[str, Any],
    *,
    year: int,
    forms: set[str],
    out_dir: Path,
) -> list[FetchMeta]:
    docs_dir = out_dir / "filings"
    selected = [
        f
        for f in iter_recent_filings(submissions)
        if f.get("form") in forms and filing_in_year(f, year)
    ]
    if not selected:
        raise FetchError(
            "SELECTOR_UNRESOLVED",
            f"No filings found for year={year} forms={sorted(forms)} "
            f"(only recent submissions index was searched)",
        )

    index_rows: list[dict[str, Any]] = []
    metas: list[FetchMeta] = []
    for filing in selected:
        accession = filing["accessionNumber"]
        primary = filing["primaryDocument"]
        if not accession or not primary:
            continue
        url = filing_document_url(identity.cik, accession, primary)
        raw, status, media_type = client.get_bytes(url)
        if not raw:
            raise FetchError("EMPTY_PAYLOAD", f"Empty filing document: {url}")

        safe_accession = accession.replace("/", "_")
        filename = f"{safe_accession}__{primary}"
        meta = FetchMeta(
            source_id="sec_edgar",
            document_kind="sec_filing_primary_document",
            request_url=url,
            retrieved_at=utc_now_iso(),
            http_status=status,
            media_type=media_type,
            content_sha256=sha256_hex(raw),
            byte_size=len(raw),
            adapter_version=ADAPTER_VERSION,
            company_cik=identity.cik,
            provider_document_id=accession,
        )
        persist_fetch(docs_dir, filename=filename, content=raw, meta=meta)
        metas.append(meta)
        index_rows.append(
            {
                "accession_number": accession,
                "form": filing.get("form"),
                "filing_date": filing.get("filingDate"),
                "report_date": filing.get("reportDate"),
                "primary_document": primary,
                "description": filing.get("primaryDocDescription"),
                "url": url,
                "local_path": meta.local_path,
                "content_sha256": meta.content_sha256,
            }
        )

    write_json(
        docs_dir / "index.json",
        {
            "company_cik": identity.cik,
            "year": year,
            "forms": sorted(forms),
            "count": len(index_rows),
            "filings": index_rows,
        },
    )
    return metas


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download SEC company facts and filing documents for a company/year.",
    )
    parser.add_argument("--company", help="Ticker symbol (e.g. AAPL)")
    parser.add_argument("--cik", help="SEC CIK (with or without leading zeros)")
    parser.add_argument("--year", type=int, required=True, help="Calendar year filter (e.g. 2024)")
    parser.add_argument(
        "--forms",
        default=",".join(DEFAULT_FORMS),
        help=f"Comma-separated forms (default: {','.join(DEFAULT_FORMS)})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data/raw/sec"),
        help="Output root directory (default: data/raw/sec)",
    )
    parser.add_argument(
        "--skip-documents",
        action="store_true",
        help="Only fetch companyfacts + submissions metadata (no primary docs)",
    )
    parser.add_argument(
        "--skip-company-facts",
        action="store_true",
        help="Skip XBRL companyfacts download",
    )
    parser.add_argument(
        "--user-agent",
        default=os.environ.get("SEC_USER_AGENT", ""),
        help="SEC User-Agent, or set SEC_USER_AGENT env var",
    )
    parser.add_argument(
        "--min-interval",
        type=float,
        default=DEFAULT_MIN_INTERVAL_SECONDS,
        help="Minimum seconds between HTTP requests (default: 0.12)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.company and not args.cik:
        parser.error("Provide --company and/or --cik")
    if not args.user_agent or "@" not in args.user_agent:
        parser.error(
            "SEC requires an identifying User-Agent with contact email. "
            "Set SEC_USER_AGENT or pass --user-agent 'AppName you@example.com'"
        )
    if args.year < 1993 or args.year > datetime.now(timezone.utc).year + 1:
        parser.error(f"Suspicious year: {args.year}")

    forms = {f.strip() for f in args.forms.split(",") if f.strip()}
    client = SecClient(args.user_agent, args.min_interval)

    try:
        identity = resolve_company(client, ticker=args.company, cik=args.cik)
        label = identity.ticker or identity.cik
        run_dir = args.out_dir / label / str(args.year)
        run_dir.mkdir(parents=True, exist_ok=True)

        manifest: dict[str, Any] = {
            "adapter_version": ADAPTER_VERSION,
            "retrieved_at": utc_now_iso(),
            "company": asdict(identity),
            "year": args.year,
            "forms": sorted(forms),
            "user_agent_policy": "SEC_USER_AGENT required; value not stored",
            "artifacts": [],
            "reason_codes": [],
        }

        print(f"Resolved {label} -> CIK {identity.cik} ({identity.name or 'name unknown'})")

        if not args.skip_company_facts:
            facts_meta = fetch_company_facts(client, identity, run_dir)
            manifest["artifacts"].append(asdict(facts_meta))
            print(f"Saved company facts -> {facts_meta.local_path}")

        submissions, submissions_meta = fetch_submissions(client, identity, run_dir)
        manifest["artifacts"].append(asdict(submissions_meta))
        print(f"Saved submissions    -> {submissions_meta.local_path}")

        if not args.skip_documents:
            try:
                doc_metas = fetch_year_documents(
                    client,
                    identity,
                    submissions,
                    year=args.year,
                    forms=forms,
                    out_dir=run_dir,
                )
                for meta in doc_metas:
                    manifest["artifacts"].append(asdict(meta))
                print(f"Saved {len(doc_metas)} filing document(s) under {run_dir / 'filings'}")
            except FetchError as exc:
                if exc.reason_code == "SELECTOR_UNRESOLVED":
                    manifest["reason_codes"].append(
                        {"code": exc.reason_code, "message": exc.message}
                    )
                    print(f"WARNING: {exc.message}", file=sys.stderr)
                else:
                    raise

        write_json(run_dir / "manifest.json", manifest)
        print(f"Wrote manifest       -> {run_dir / 'manifest.json'}")
        return 0

    except FetchError as exc:
        print(f"ERROR [{exc.reason_code}]: {exc.message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
