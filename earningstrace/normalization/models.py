from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Literal

FiscalPeriod = Literal["FY", "Q1", "Q2", "Q3", "Q4"]
FactStatus = Literal["RESOLVED", "UNRESOLVED"]
MetricKind = Literal["direct", "derived"]


@dataclass(frozen=True)
class PeriodSpec:
    fiscal_year: int
    fiscal_period: FiscalPeriod
    period_start: date | None = None
    period_end: date | None = None


@dataclass(frozen=True)
class RawFactHit:
    concept: str
    unit: str
    value: float
    start: date | None
    end: date
    fy: int | None
    fp: str | None
    form: str | None
    filed: date | None
    accession: str | None
    frame: str | None
    concept_rank: int
    duration_days: int | None


@dataclass
class NormalizedFact:
    metric_id: str
    label: str
    kind: MetricKind
    status: FactStatus
    value: float | None
    unit: str | None
    fiscal_year: int
    fiscal_period: FiscalPeriod
    period_start: str | None
    period_end: str | None
    xbrl_concept: str | None = None
    form: str | None = None
    filed: str | None = None
    accession: str | None = None
    frame: str | None = None
    selection_rule: str | None = None
    formula: str | None = None
    inputs: list[str] = field(default_factory=list)
    reason_code: str | None = None
    reason_message: str | None = None
    candidates_considered: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizationResult:
    company_cik: str | None
    entity_name: str | None
    fiscal_year: int
    fiscal_period: FiscalPeriod
    period_start: str | None
    period_end: str | None
    metrics_config_version: int
    adapter_version: str
    facts: list[NormalizedFact]

    def to_dict(self) -> dict[str, Any]:
        return {
            "company_cik": self.company_cik,
            "entity_name": self.entity_name,
            "fiscal_year": self.fiscal_year,
            "fiscal_period": self.fiscal_period,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "metrics_config_version": self.metrics_config_version,
            "adapter_version": self.adapter_version,
            "facts": [f.to_dict() for f in self.facts],
        }
