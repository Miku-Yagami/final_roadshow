"""Guangdong Electricity Procurement Cost & Downside Risk Engine (Jiaang Du)."""

from .backtest import run_backtest
from .cost_engine import RULE_VERSION, cost_components, poster_02b_verification, verify_poster_case_02b
from .data_loader import load_data
from .distribution_model import (
    RISK_LAMBDA,
    calibration_metrics,
    causal_signal,
    evaluate_distribution,
    evaluate_gaussian_baseline,
    pinball_loss,
)
from .longhua_adapter import (
    evaluate_weekly_procurement,
    load_longhua_backtest_signals,
    load_longhua_market_data,
    load_longhua_week_signals,
    run_longhua_integration_backtest,
)
from .schemas import ForecastSignal, PlanResult, ProcurementRequest, ProcurementResponse
from .service import evaluate_procurement, export_mcp_tool_schema

__all__ = [
    "RULE_VERSION",
    "RISK_LAMBDA",
    "ForecastSignal",
    "PlanResult",
    "ProcurementRequest",
    "ProcurementResponse",
    "calibration_metrics",
    "causal_signal",
    "cost_components",
    "evaluate_distribution",
    "evaluate_gaussian_baseline",
    "evaluate_procurement",
    "evaluate_weekly_procurement",
    "export_mcp_tool_schema",
    "load_data",
    "load_longhua_backtest_signals",
    "load_longhua_market_data",
    "load_longhua_week_signals",
    "pinball_loss",
    "poster_02b_verification",
    "run_backtest",
    "run_longhua_integration_backtest",
    "verify_poster_case_02b",
]
