from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from earningstrace.normalization.companyfacts import load_companyfacts
from earningstrace.normalization.derive import ratio, require_resolved, yoy_growth
from earningstrace.normalization.metrics_config import MetricsConfig, MetricDef, load_metrics_config
from earningstrace.normalization.models import (
    FiscalPeriod,
    NormalizationResult,
    NormalizedFact,
    PeriodSpec,
)
from earningstrace.normalization.select import (
    ADAPTER_VERSION,
    SelectionError,
    infer_period_end,
    prior_period_from_selected,
    select_direct_fact,
)


def _unresolved(
    metric: MetricDef,
    period: PeriodSpec,
    *,
    reason_code: str,
    reason_message: str,
    candidates_considered: int = 0,
    formula: str | None = None,
    inputs: list[str] | None = None,
) -> NormalizedFact:
    return NormalizedFact(
        metric_id=metric.id,
        label=metric.label,
        kind=metric.kind,  # type: ignore[arg-type]
        status="UNRESOLVED",
        value=None,
        unit=metric.unit,
        fiscal_year=period.fiscal_year,
        fiscal_period=period.fiscal_period,
        period_start=period.period_start.isoformat() if period.period_start else None,
        period_end=period.period_end.isoformat() if period.period_end else None,
        formula=formula or metric.formula,
        inputs=inputs or [],
        reason_code=reason_code,
        reason_message=reason_message,
        candidates_considered=candidates_considered,
    )


def _from_hit(
    metric: MetricDef,
    period: PeriodSpec,
    hit,
    *,
    selection_rule: str,
    candidates_considered: int,
) -> NormalizedFact:
    return NormalizedFact(
        metric_id=metric.id,
        label=metric.label,
        kind="direct",
        status="RESOLVED",
        value=hit.value,
        unit=metric.unit,
        fiscal_year=period.fiscal_year,
        fiscal_period=period.fiscal_period,
        period_start=hit.start.isoformat() if hit.start else None,
        period_end=hit.end.isoformat(),
        xbrl_concept=hit.concept,
        form=hit.form,
        filed=hit.filed.isoformat() if hit.filed else None,
        accession=hit.accession,
        frame=hit.frame,
        selection_rule=selection_rule,
        candidates_considered=candidates_considered,
    )


def normalize_companyfacts(
    companyfacts: dict[str, Any] | str | Path,
    *,
    fiscal_year: int,
    fiscal_period: FiscalPeriod = "FY",
    period_end: date | str | None = None,
    metrics_config: MetricsConfig | str | Path | None = None,
) -> NormalizationResult:
    if isinstance(companyfacts, (str, Path)):
        companyfacts = load_companyfacts(companyfacts)
    if metrics_config is None:
        metrics_config = Path(__file__).resolve().parents[2] / "config" / "metrics_v1.yaml"
    if isinstance(metrics_config, (str, Path)):
        metrics_config = load_metrics_config(metrics_config)

    if isinstance(period_end, str):
        period_end = date.fromisoformat(period_end)

    if period_end is None:
        period_end = infer_period_end(companyfacts, fiscal_year, fiscal_period)

    period = PeriodSpec(
        fiscal_year=fiscal_year,
        fiscal_period=fiscal_period,
        period_end=period_end,
    )

    resolved: dict[str, NormalizedFact] = {}
    selected_hits: dict[str, Any] = {}

    # Direct metrics first.
    for metric in metrics_config.direct_metrics():
        try:
            hit, rule, considered = select_direct_fact(companyfacts, metric, period)
            fact = _from_hit(
                metric,
                PeriodSpec(
                    fiscal_year=fiscal_year,
                    fiscal_period=fiscal_period,
                    period_start=hit.start,
                    period_end=hit.end,
                ),
                hit,
                selection_rule=rule,
                candidates_considered=considered,
            )
            resolved[metric.id] = fact
            selected_hits[metric.id] = hit
        except SelectionError as exc:
            resolved[metric.id] = _unresolved(
                metric,
                period,
                reason_code=exc.reason_code,
                reason_message=exc.message,
                candidates_considered=exc.candidates_considered,
            )

    # Derived metrics.
    for metric in metrics_config.derived_metrics():
        resolved[metric.id] = _derive_metric(
            metric,
            period,
            resolved,
            selected_hits,
            companyfacts,
            metrics_config,
        )

    cik = companyfacts.get("cik")
    cik_s = str(cik).zfill(10) if cik is not None else None
    # Align period bounds in result header from revenue/net_income if available.
    header_start = period.period_start
    header_end = period.period_end
    for key in ("revenue", "net_income", "gross_profit"):
        f = resolved.get(key)
        if f and f.status == "RESOLVED":
            header_start = date.fromisoformat(f.period_start) if f.period_start else header_start
            header_end = date.fromisoformat(f.period_end) if f.period_end else header_end
            break

    # Preserve config order.
    ordered = [resolved[m.id] for m in metrics_config.metrics if m.id in resolved]

    return NormalizationResult(
        company_cik=cik_s,
        entity_name=companyfacts.get("entityName"),
        fiscal_year=fiscal_year,
        fiscal_period=fiscal_period,
        period_start=header_start.isoformat() if header_start else None,
        period_end=header_end.isoformat() if header_end else None,
        metrics_config_version=metrics_config.version,
        adapter_version=ADAPTER_VERSION,
        facts=ordered,
    )


def _derive_metric(
    metric: MetricDef,
    period: PeriodSpec,
    resolved: dict[str, NormalizedFact],
    selected_hits: dict[str, Any],
    companyfacts: dict[str, Any],
    metrics_config: MetricsConfig,
) -> NormalizedFact:
    try:
        if metric.id == "gross_margin":
            value = ratio(
                require_resolved(resolved["gross_profit"], "gross_profit"),
                require_resolved(resolved["revenue"], "revenue"),
            )
            return NormalizedFact(
                metric_id=metric.id,
                label=metric.label,
                kind="derived",
                status="RESOLVED",
                value=value,
                unit=metric.unit,
                fiscal_year=period.fiscal_year,
                fiscal_period=period.fiscal_period,
                period_start=resolved["revenue"].period_start,
                period_end=resolved["revenue"].period_end,
                formula=metric.formula,
                inputs=["gross_profit", "revenue"],
                selection_rule="derived_ratio",
            )

        if metric.id == "operating_margin":
            value = ratio(
                require_resolved(resolved["operating_income"], "operating_income"),
                require_resolved(resolved["revenue"], "revenue"),
            )
            return NormalizedFact(
                metric_id=metric.id,
                label=metric.label,
                kind="derived",
                status="RESOLVED",
                value=value,
                unit=metric.unit,
                fiscal_year=period.fiscal_year,
                fiscal_period=period.fiscal_period,
                period_start=resolved["revenue"].period_start,
                period_end=resolved["revenue"].period_end,
                formula=metric.formula,
                inputs=["operating_income", "revenue"],
                selection_rule="derived_ratio",
            )

        yoy_map = {
            "revenue_yoy_growth": "revenue",
            "net_income_yoy_growth": "net_income",
            "diluted_eps_yoy_growth": "diluted_eps",
        }
        if metric.id in yoy_map:
            base_id = yoy_map[metric.id]
            current = require_resolved(resolved[base_id], base_id)
            if base_id not in selected_hits:
                raise SelectionError(
                    "DERIVED_INPUT_UNRESOLVED",
                    f"Missing selected hit for {base_id}",
                )
            prior_period = prior_period_from_selected(
                selected_hits[base_id],
                period.fiscal_period,
            )
            base_metric = metrics_config.get(base_id)
            prior_hit, prior_rule, considered = select_direct_fact(
                companyfacts,
                base_metric,
                prior_period,
            )
            growth = yoy_growth(current, prior_hit.value)
            return NormalizedFact(
                metric_id=metric.id,
                label=metric.label,
                kind="derived",
                status="RESOLVED",
                value=growth,
                unit=metric.unit,
                fiscal_year=period.fiscal_year,
                fiscal_period=period.fiscal_period,
                period_start=resolved[base_id].period_start,
                period_end=resolved[base_id].period_end,
                formula=metric.formula,
                inputs=[base_id, f"{base_id}_prior"],
                selection_rule=f"yoy_via_{prior_rule}",
                xbrl_concept=prior_hit.concept,
                form=prior_hit.form,
                filed=prior_hit.filed.isoformat() if prior_hit.filed else None,
                accession=prior_hit.accession,
                candidates_considered=considered,
                reason_message=(
                    f"prior={prior_hit.value} end={prior_hit.end.isoformat()} "
                    f"concept={prior_hit.concept}"
                ),
            )

        raise SelectionError(
            "DERIVED_FORMULA_UNSUPPORTED",
            f"No deterministic handler for derived metric {metric.id}",
        )
    except SelectionError as exc:
        return _unresolved(
            metric,
            period,
            reason_code=exc.reason_code,
            reason_message=exc.message,
            candidates_considered=getattr(exc, "candidates_considered", 0),
            formula=metric.formula,
        )
    except KeyError as exc:
        return _unresolved(
            metric,
            period,
            reason_code="DERIVED_INPUT_MISSING",
            reason_message=f"Missing input metric: {exc}",
            formula=metric.formula,
        )
