from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from earningstrace.normalization.models import RawFactHit


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


def load_companyfacts(path: Path | str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def iter_concept_rows(
    companyfacts: dict[str, Any],
    concept: str,
    *,
    concept_rank: int,
    wanted_unit: str | None = None,
) -> list[RawFactHit]:
    facts = companyfacts.get("facts") or {}
    us_gaap = facts.get("us-gaap") or {}
    node = us_gaap.get(concept)
    if not node:
        return []

    hits: list[RawFactHit] = []
    for unit, rows in (node.get("units") or {}).items():
        if wanted_unit and unit != wanted_unit and not _unit_compatible(wanted_unit, unit):
            continue
        for row in rows:
            end = _parse_date(row.get("end"))
            if end is None:
                continue
            start = _parse_date(row.get("start"))
            duration = (end - start).days if start else None
            filed = _parse_date(row.get("filed"))
            hits.append(
                RawFactHit(
                    concept=concept,
                    unit=unit,
                    value=float(row["val"]),
                    start=start,
                    end=end,
                    fy=int(row["fy"]) if row.get("fy") is not None else None,
                    fp=row.get("fp"),
                    form=row.get("form"),
                    filed=filed,
                    accession=row.get("accn"),
                    frame=row.get("frame"),
                    concept_rank=concept_rank,
                    duration_days=duration,
                )
            )
    return hits


def _unit_compatible(wanted: str, actual: str) -> bool:
    mapping = {
        "USD": {"USD"},
        "USD_per_share": {"USD/shares"},
        "pure_ratio": set(),
    }
    return actual in mapping.get(wanted, {wanted})


def xbrl_unit_for_metric_unit(metric_unit: str) -> str | None:
    return {
        "USD": "USD",
        "USD_per_share": "USD/shares",
        "pure_ratio": None,
    }.get(metric_unit, metric_unit)
