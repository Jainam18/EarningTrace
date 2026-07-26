from __future__ import annotations

from earningstrace.normalization.models import NormalizedFact
from earningstrace.normalization.select import SelectionError


def ratio(numerator: float, denominator: float) -> float:
    if denominator == 0:
        raise SelectionError("DERIVED_UNDEFINED", "Division by zero in derived metric")
    return numerator / denominator


def yoy_growth(current: float, prior: float) -> float:
    if prior == 0:
        raise SelectionError(
            "DERIVED_UNDEFINED",
            "YoY growth undefined when prior period value is zero",
        )
    # Fail closed on sign-changing bases that make a single growth ratio misleading.
    if prior < 0:
        raise SelectionError(
            "DERIVED_UNDEFINED",
            "YoY growth undefined when prior period value is negative",
        )
    return (current / prior) - 1.0


def require_resolved(fact: NormalizedFact, role: str) -> float:
    if fact.status != "RESOLVED" or fact.value is None:
        raise SelectionError(
            "DERIVED_INPUT_UNRESOLVED",
            f"Derived metric requires resolved input '{role}' ({fact.metric_id}): "
            f"{fact.reason_code or 'UNRESOLVED'}",
        )
    return fact.value
