"""High-level procurement decision service and MCP tool schema export."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

import numpy as np
import pandas as pd

from .cost_engine import RULE_VERSION
from .data_loader import load_data
from .distribution_model import RISK_LAMBDA, causal_signal, evaluate_distribution
from .schemas import ForecastSignal, ProcurementRequest, ProcurementResponse


def _label_for_ratio(ratio: float) -> str:
    if abs(ratio - 1.0) < 1e-6:
        return "S0_All_DA (100%)"
    if abs(ratio - 0.8) < 1e-6:
        return "Plan A (80% DA)"
    if abs(ratio - 0.5) < 1e-6:
        return "Plan B (50% DA)"
    return f"Fixed ({ratio:.0%} DA)"


def evaluate_procurement(
    request: Union[ProcurementRequest, Dict[str, Any]],
    df: Optional[pd.DataFrame] = None,
) -> ProcurementResponse:
    """Evaluate procurement plans and recommend a risk-aware DA purchase ratio.

    Works standalone (internal causal baseline) or with an external Longhua
    ForecastSignal plugged in via `request.forecast_signal`.
    """
    req = ProcurementRequest.from_dict(request) if isinstance(request, dict) else request
    data = df if df is not None else load_data(export_csv=False)
    valid_da = data.dropna(subset=["avg_dayahead_price"])

    if req.forecast_signal is not None:
        target = req.forecast_signal.target_date or req.target_date or str(
            valid_da["market_date"].max().date()
        )
    else:
        target = req.target_date or str(valid_da["market_date"].max().date())

    hist_stats = causal_signal(data, target)
    warnings: List[str] = []

    if req.forecast_signal is None:
        fs = ForecastSignal(
            target_date=target,
            cutoff_time=hist_stats["cutoff_time"],
            pred_da_price=hist_stats["pred_da_price"],
            pred_spread=float(np.mean(hist_stats["spread_samples"])),
            model_version="internal-rolling-v1",
            signal_source="internal_causal_baseline",
            quality_status=hist_stats["quality_status"],
        )
    else:
        fs = ForecastSignal.from_dict(req.forecast_signal.to_dict())
        fs.target_date = target
        if not fs.cutoff_time:
            fs.cutoff_time = hist_stats["cutoff_time"]

    if fs.quality_status != "ok":
        warnings.append(f"forecast_signal_quality:{fs.quality_status}")
    if hist_stats["history_count"] < 30:
        warnings.append("limited_causal_history_window")

    target_row = data[data["market_date"] == pd.Timestamp(target)]
    if len(target_row) == 0:
        warnings.append("target_date_not_in_historical_dataset")
    else:
        if target_row["realtime_avg"].isna().any():
            warnings.append("realtime_avg_missing_on_target_date")
        if target_row["avg_dayahead_price"].isna().any():
            warnings.append("avg_dayahead_price_missing_on_target_date")

    lam = (
        float(req.risk_aversion_lambda)
        if req.risk_aversion_lambda is not None
        else RISK_LAMBDA[req.risk_preference]
    )

    best, fixed_plans = evaluate_distribution(
        demand=req.demand_mwh,
        pred_da_price=fs.pred_da_price,
        spread_samples=hist_stats["spread_samples"],
        vol=req.demand_volatility_pct,
        tol=req.tolerance_band_pct,
        pen=req.penalty_rate_cny_per_mwh,
        n=req.n_simulations,
        stress=req.stress_rt_price,
        seed=req.seed,
        ratios=req.compare_ratios,
        lam=lam,
        signal=fs,
        da_delta_samples=hist_stats["da_delta_samples"],
    )

    comparison: List[Dict[str, Any]] = []
    rec_dict = best.to_dict()
    rec_dict["strategy"] = f"Recommended ({best.da_ratio:.0%} DA)"
    comparison.append(rec_dict)

    for ratio, plan in zip(req.compare_ratios, fixed_plans):
        row = plan.to_dict()
        row["strategy"] = _label_for_ratio(ratio)
        comparison.append(row)

    plan_b_ref = next((p for p in fixed_plans if abs(p.da_ratio - 0.5) < 1e-6), None)
    if plan_b_ref is not None:
        cvar_saving = plan_b_ref.cvar_95 - best.cvar_95
        rationale = (
            f"Recommended {best.da_ratio:.0%} day-ahead procurement under '{req.risk_preference}' "
            f"risk preference (alpha={lam:.2f}); expected cost {best.expected_total_cost:,.1f} CNY, "
            f"CVaR-95 {best.cvar_95:,.1f} CNY (reduces CVaR-95 by {cvar_saving:,.1f} CNY vs 50% Plan B)."
        )
    else:
        rationale = (
            f"Recommended {best.da_ratio:.0%} day-ahead procurement under '{req.risk_preference}' "
            f"risk preference (alpha={lam:.2f}); expected cost {best.expected_total_cost:,.1f} CNY, "
            f"CVaR-95 {best.cvar_95:,.1f} CNY."
        )

    quality_status = "degraded" if warnings else "ok"
    meta = {
        "target_date": target,
        "cutoff_time": fs.cutoff_time,
        "signal_source": fs.signal_source,
        "model_version": fs.model_version,
        "rule_version": RULE_VERSION,
        "is_simulated": True,
        "disclaimer": "Simulated result based on Guangdong daily public prices and rule_v0 assumptions, not measured settlement savings.",
        "data_quality_warnings": warnings,
        "causal_history_days": hist_stats["history_count"],
    }

    return ProcurementResponse(
        target_date=target,
        forecast_signal=fs.to_dict(),
        recommended_da_ratio=best.da_ratio,
        recommended_plan=best.to_dict(),
        plan_comparison=comparison,
        rationale=rationale,
        quality_status=quality_status,
        data_quality_warnings=warnings,
        meta=meta,
    )


def export_mcp_tool_schema() -> Dict[str, Any]:
    """Return MCP-compatible JSON Schema for Hanwen Sun's UI & MCP interface."""
    return {
        "name": "evaluate_procurement",
        "description": (
            "Evaluate Guangdong electricity day-ahead vs real-time procurement plans, "
            "returning 3-part cost decomposition, P50/P90/P95/CVaR-95 downside metrics, "
            "stress-test impact, and a risk-aware recommended day-ahead ratio."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "target_date": {
                    "type": "string",
                    "description": "Target delivery date (YYYY-MM-DD). Defaults to latest available date.",
                },
                "demand_mwh": {
                    "type": "number",
                    "minimum": 0.1,
                    "default": 100.0,
                    "description": "Forecasted electricity demand in MWh.",
                },
                "demand_volatility_pct": {
                    "type": "number",
                    "minimum": 0.0,
                    "default": 0.05,
                    "description": "Relative std dev of load forecast error (0.05 = +/-5%).",
                },
                "risk_preference": {
                    "type": "string",
                    "enum": ["conservative", "balanced", "aggressive"],
                    "default": "balanced",
                    "description": "Maps to CVaR-95 weight alpha (0.75 / 0.50 / 0.20).",
                },
                "risk_aversion_lambda": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "description": "Optional explicit CVaR-95 weight overriding risk_preference.",
                },
                "compare_ratios": {
                    "type": "array",
                    "items": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                    "default": [1.0, 0.8, 0.5],
                    "description": "Fixed day-ahead ratios to benchmark alongside the recommended plan.",
                },
                "tolerance_band_pct": {
                    "type": "number",
                    "minimum": 0.0,
                    "default": 0.03,
                    "description": "Deviation penalty tolerance band (rule_v0 assumption).",
                },
                "penalty_rate_cny_per_mwh": {
                    "type": "number",
                    "minimum": 0.0,
                    "default": 50.0,
                    "description": "Penalty rate in CNY/MWh beyond tolerance band (rule_v0 assumption).",
                },
                "stress_rt_price": {
                    "type": "number",
                    "minimum": 0.0,
                    "description": "Optional deterministic stress real-time price (CNY/MWh), e.g., 600.",
                },
                "forecast_signal": {
                    "type": "object",
                    "description": "Optional upstream ForecastSignal from Longhua Zou's price model.",
                    "properties": {
                        "target_date": {"type": "string"},
                        "cutoff_time": {"type": "string"},
                        "pred_da_price": {"type": "number"},
                        "pred_rt_price": {"type": "number"},
                        "pred_spread": {"type": "number"},
                        "pred_da_quantiles": {"type": "object"},
                        "pred_rt_quantiles": {"type": "object"},
                        "model_version": {"type": "string"},
                        "signal_source": {"type": "string"},
                        "quality_status": {"type": "string"},
                    },
                },
                "n_simulations": {"type": "integer", "minimum": 50, "default": 2000},
                "seed": {"type": "integer", "default": 42},
            },
            "additionalProperties": False,
        },
    }
