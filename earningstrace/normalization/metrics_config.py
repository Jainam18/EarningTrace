from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class MetricDef:
    id: str
    label: str
    kind: str
    unit: str
    call_aliases: tuple[str, ...]
    preferred_concepts: tuple[str, ...]
    fallback_concepts: tuple[str, ...]
    formula: str | None
    notes: tuple[str, ...]


@dataclass(frozen=True)
class MetricsConfig:
    version: int
    metrics: tuple[MetricDef, ...]

    def direct_metrics(self) -> tuple[MetricDef, ...]:
        return tuple(m for m in self.metrics if m.kind == "direct")

    def derived_metrics(self) -> tuple[MetricDef, ...]:
        return tuple(m for m in self.metrics if m.kind == "derived")

    def get(self, metric_id: str) -> MetricDef:
        for m in self.metrics:
            if m.id == metric_id:
                return m
        raise KeyError(metric_id)


def load_metrics_config(path: Path | str) -> MetricsConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    metrics: list[MetricDef] = []
    for item in raw.get("metrics", []):
        concepts = item.get("xbrl_concepts") or {}
        metrics.append(
            MetricDef(
                id=item["id"],
                label=item["label"],
                kind=item["kind"],
                unit=item["unit"],
                call_aliases=tuple(item.get("call_aliases") or []),
                preferred_concepts=tuple(concepts.get("preferred") or []),
                fallback_concepts=tuple(concepts.get("fallback") or []),
                formula=item.get("formula"),
                notes=tuple(item.get("notes") or []),
            )
        )
    return MetricsConfig(version=int(raw["version"]), metrics=tuple(metrics))
