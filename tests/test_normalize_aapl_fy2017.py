from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from earningstrace.normalization.normalize import normalize_companyfacts

COMPANYFACTS = ROOT / "data/raw/sec/AAPL/2017/companyfacts.json"
METRICS = ROOT / "config/metrics_v1.yaml"


def _by_id(result):
    return {f.metric_id: f for f in result.facts}


def test_aapl_fy2017_core_metrics_resolve():
    assert COMPANYFACTS.exists(), "AAPL companyfacts fixture missing; fetch it first"
    result = normalize_companyfacts(
        COMPANYFACTS,
        fiscal_year=2017,
        fiscal_period="FY",
        metrics_config=METRICS,
    )
    facts = _by_id(result)

    assert result.entity_name == "Apple Inc."
    assert result.period_end == "2017-09-30"
    assert result.period_start == "2016-09-25"

    assert facts["revenue"].status == "RESOLVED"
    assert facts["revenue"].value == 229_234_000_000
    assert facts["revenue"].xbrl_concept == "SalesRevenueNet"

    assert facts["gross_profit"].value == 88_186_000_000
    assert facts["operating_income"].value == 61_344_000_000
    assert facts["net_income"].value == 48_351_000_000
    assert facts["diluted_eps"].value == 9.21
    assert facts["capex"].value == 12_451_000_000

    assert facts["gross_margin"].status == "RESOLVED"
    assert abs(facts["gross_margin"].value - (88_186_000_000 / 229_234_000_000)) < 1e-12

    assert facts["operating_margin"].status == "RESOLVED"
    assert abs(facts["operating_margin"].value - (61_344_000_000 / 229_234_000_000)) < 1e-12

    assert facts["revenue_yoy_growth"].status == "RESOLVED"
    expected_yoy = (229_234_000_000 / 215_639_000_000) - 1
    assert abs(facts["revenue_yoy_growth"].value - expected_yoy) < 1e-12

    assert facts["net_income_yoy_growth"].status == "RESOLVED"
    assert abs(facts["net_income_yoy_growth"].value - ((48_351_000_000 / 45_687_000_000) - 1)) < 1e-12

    assert facts["diluted_eps_yoy_growth"].status == "RESOLVED"
    assert abs(facts["diluted_eps_yoy_growth"].value - ((9.21 / 8.31) - 1)) < 1e-12

    for fact in result.facts:
        assert fact.status == "RESOLVED", f"{fact.metric_id}: {fact.reason_code} {fact.reason_message}"


def test_aapl_q4_2017_quarter_metrics():
    result = normalize_companyfacts(
        COMPANYFACTS,
        fiscal_year=2017,
        fiscal_period="Q4",
        period_end="2017-09-30",
        metrics_config=METRICS,
    )
    facts = _by_id(result)
    assert facts["revenue"].status == "RESOLVED"
    assert facts["revenue"].value == 52_579_000_000
    assert facts["net_income"].value == 10_714_000_000
    assert facts["diluted_eps"].value == 2.07


def test_result_is_json_serializable():
    result = normalize_companyfacts(
        COMPANYFACTS,
        fiscal_year=2017,
        fiscal_period="FY",
        metrics_config=METRICS,
    )
    payload = result.to_dict()
    json.dumps(payload)
