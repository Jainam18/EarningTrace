from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from earningstrace.normalization.companyfacts import iter_concept_rows, xbrl_unit_for_metric_unit
from earningstrace.normalization.metrics_config import MetricDef
from earningstrace.normalization.models import FiscalPeriod, PeriodSpec, RawFactHit

ADAPTER_VERSION = "0.1.0"

# Inclusive duration bands for Apple-like 52/53-week calendars.
DURATION_BANDS: dict[str, tuple[int, int]] = {
    "FY": (350, 380),
    "Q1": (85, 100),
    "Q2": (85, 100),
    "Q3": (85, 100),
    "Q4": (85, 100),
}

ANNUAL_FORMS = {"10-K", "10-K/A"}
QUARTERLY_FORMS = {"10-Q", "10-Q/A"}


class SelectionError(Exception):
    def __init__(self, reason_code: str, message: str, candidates_considered: int = 0) -> None:
        super().__init__(message)
        self.reason_code = reason_code
        self.message = message
        self.candidates_considered = candidates_considered


def duration_band(fiscal_period: FiscalPeriod) -> tuple[int, int]:
    return DURATION_BANDS[fiscal_period]


def preferred_forms(fiscal_period: FiscalPeriod) -> set[str]:
    if fiscal_period == "FY":
        return ANNUAL_FORMS
    return QUARTERLY_FORMS


def infer_period_end(
    companyfacts: dict,
    fiscal_year: int,
    fiscal_period: FiscalPeriod,
) -> date:
    """Infer period end from duration facts tagged with the requested FY.

    Note: in companyfacts, `fy` is the filing's fiscal-year focus. A FY2017 10-K
    therefore repeats prior-year annuals with fy=2017. For FY requests we take the
    latest annual period end among those rows (the current year in that filing).
    """
    low, high = duration_band(fiscal_period if fiscal_period == "FY" else "FY")
    probe_concepts = [
        "NetIncomeLoss",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "OperatingIncomeLoss",
    ]
    annual_ends: list[date] = []
    for concept in probe_concepts:
        for hit in iter_concept_rows(companyfacts, concept, concept_rank=0):
            if hit.fy != fiscal_year:
                continue
            if hit.duration_days is None:
                continue
            # Always discover FY end from annual rows first.
            a_low, a_high = duration_band("FY")
            if a_low <= hit.duration_days <= a_high:
                annual_ends.append(hit.end)

    if not annual_ends:
        raise SelectionError(
            "PERIOD_END_UNRESOLVED",
            f"Could not infer fiscal year end for FY{fiscal_year}",
        )

    fy_end = max(annual_ends)

    if fiscal_period == "FY":
        return fy_end

    # Quarters: prefer quarterly-duration rows ending on/before FY end in that year.
    q_low, q_high = duration_band(fiscal_period)
    quarter_ends: list[date] = []
    for concept in probe_concepts:
        for hit in iter_concept_rows(companyfacts, concept, concept_rank=0):
            if hit.fy != fiscal_year:
                continue
            if hit.duration_days is None or not (q_low <= hit.duration_days <= q_high):
                continue
            if hit.end <= fy_end:
                quarter_ends.append(hit.end)

    if not quarter_ends:
        # Q4 for many issuers is embedded in the 10-K and shares the FY end.
        if fiscal_period == "Q4":
            return fy_end
        raise SelectionError(
            "PERIOD_END_UNRESOLVED",
            f"Could not infer period end for FY{fiscal_year} {fiscal_period}",
        )

    # Deterministic: latest quarter end <= FY end. Caller should pass --period-end
    # when multiple quarters exist and ambiguity matters; for Q4 this is FY end.
    if fiscal_period == "Q4":
        return fy_end
    counted = Counter(quarter_ends)
    # Prefer the most common end strictly before fy_end for Q1-Q3 when possible.
    before = [e for e in quarter_ends if e < fy_end]
    if before:
        return Counter(before).most_common(1)[0][0]
    return counted.most_common(1)[0][0]


def collect_candidates(
    companyfacts: dict,
    metric: MetricDef,
    period: PeriodSpec,
) -> list[RawFactHit]:
    if period.period_end is None:
        raise SelectionError("PERIOD_END_UNRESOLVED", "period_end is required for selection")

    low, high = duration_band(period.fiscal_period)
    wanted_unit = xbrl_unit_for_metric_unit(metric.unit)
    ranked_concepts = list(metric.preferred_concepts) + list(metric.fallback_concepts)
    if not ranked_concepts:
        raise SelectionError("CONCEPT_NOT_CONFIGURED", f"No XBRL concepts for {metric.id}")

    hits: list[RawFactHit] = []
    for rank, concept in enumerate(ranked_concepts):
        for hit in iter_concept_rows(
            companyfacts,
            concept,
            concept_rank=rank,
            wanted_unit=wanted_unit,
        ):
            if hit.end != period.period_end:
                continue
            if hit.duration_days is None or not (low <= hit.duration_days <= high):
                continue
            hits.append(hit)
    return hits


def select_direct_fact(
    companyfacts: dict,
    metric: MetricDef,
    period: PeriodSpec,
) -> tuple[RawFactHit, str, int]:
    """Return (hit, selection_rule, candidates_considered) or raise SelectionError."""
    candidates = collect_candidates(companyfacts, metric, period)
    considered = len(candidates)
    if not candidates:
        raise SelectionError(
            "FACT_NOT_FOUND",
            f"No duration-compatible facts for {metric.id} "
            f"FY{period.fiscal_year} {period.fiscal_period} end={period.period_end}",
            candidates_considered=considered,
        )

    # Prefer facts reported under the requested fiscal year label (original filing window).
    tier = [c for c in candidates if c.fy == period.fiscal_year]
    rule = "fy_match"
    if not tier:
        tier = list(candidates)
        rule = "fy_any"

    # Prefer configured concept order (preferred before fallback).
    best_rank = min(c.concept_rank for c in tier)
    tier = [c for c in tier if c.concept_rank == best_rank]
    rule += f"+concept_rank_{best_rank}"

    # Prefer canonical form family for the period.
    forms = preferred_forms(period.fiscal_period)
    form_tier = [c for c in tier if c.form in forms]
    if form_tier:
        tier = form_tier
        rule += "+preferred_form"
    else:
        # Annual facts are often only on 10-K even when asking Q4 from 10-K embed.
        annual_tier = [c for c in tier if c.form in ANNUAL_FORMS]
        if annual_tier and period.fiscal_period != "FY":
            tier = annual_tier
            rule += "+annual_embed"

    # Prefer earliest filed among remaining (original over later repeats).
    dated = [c for c in tier if c.filed is not None]
    if dated:
        earliest = min(c.filed for c in dated if c.filed is not None)
        tier = [c for c in dated if c.filed == earliest]
        rule += "+earliest_filed"

    values = {c.value for c in tier}
    if len(values) > 1:
        raise SelectionError(
            "FACT_AMBIGUOUS",
            f"Conflicting values for {metric.id}: {sorted(values)}",
            candidates_considered=considered,
        )

    # Stable tie-break.
    tier = sorted(
        tier,
        key=lambda c: (
            c.concept_rank,
            c.filed or date.max,
            c.accession or "",
            c.concept,
        ),
    )
    return tier[0], rule, considered


def prior_period_from_selected(current: RawFactHit, fiscal_period: FiscalPeriod) -> PeriodSpec:
    """Derive prior comparable period using current start-1 day as prior end."""
    if current.start is None:
        raise SelectionError(
            "PRIOR_PERIOD_UNRESOLVED",
            "Selected fact lacks start date; cannot derive prior period",
        )
    prior_end = current.start - timedelta(days=1)
    prior_fy = (current.fy - 1) if current.fy is not None else None
    if prior_fy is None:
        raise SelectionError("PRIOR_PERIOD_UNRESOLVED", "Selected fact lacks fy for prior period")
    return PeriodSpec(
        fiscal_year=prior_fy,
        fiscal_period=fiscal_period,
        period_end=prior_end,
    )
