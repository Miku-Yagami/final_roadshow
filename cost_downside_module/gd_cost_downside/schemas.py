"""Typed JSON contracts for upstream forecasts and downstream UI/MCP integration."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


VALID_RISK_PREFERENCES = {"conservative", "balanced", "aggressive"}


@dataclass
class ForecastSignal:
    """Upstream price forecast contract (e.g., plug-in point for Longhua Zou)."""

    target_date: str
    cutoff_time: Optional[str] = None
    pred_da_price: float = 0.0
    pred_rt_price: Optional[float] = None
    pred_spread: Optional[float] = None
    pred_da_quantiles: Optional[Dict[str, float]] = None
    pred_rt_quantiles: Optional[Dict[str, float]] = None
    model_version: str = "baseline-v0"
    signal_source: str = "internal_causal_baseline"
    quality_status: str = "ok"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ForecastSignal":
        valid = {k: data[k] for k in cls.__dataclass_fields__ if k in data}
        return cls(**valid)


@dataclass
class ProcurementRequest:
    """Enterprise-configurable procurement request from Hanwen's UI / MCP."""

    target_date: Optional[str] = None
    demand_mwh: float = 100.0
    demand_volatility_pct: float = 0.05
    risk_preference: str = "balanced"
    compare_ratios: List[float] = field(default_factory=lambda: [1.0, 0.8, 0.5])
    tolerance_band_pct: float = 0.03
    penalty_rate_cny_per_mwh: float = 50.0
    stress_rt_price: Optional[float] = None
    forecast_signal: Optional[ForecastSignal] = None
    n_simulations: int = 2000
    seed: int = 42
    risk_aversion_lambda: Optional[float] = None

    def __post_init__(self) -> None:
        if self.demand_mwh <= 0:
            raise ValueError("demand_mwh must be strictly positive")
        if self.demand_volatility_pct < 0:
            raise ValueError("demand_volatility_pct must be non-negative")
        if self.risk_preference not in VALID_RISK_PREFERENCES:
            raise ValueError(
                f"risk_preference must be one of {sorted(VALID_RISK_PREFERENCES)}"
            )
        if self.tolerance_band_pct < 0:
            raise ValueError("tolerance_band_pct must be non-negative")
        if self.penalty_rate_cny_per_mwh < 0:
            raise ValueError("penalty_rate_cny_per_mwh must be non-negative")
        if self.risk_aversion_lambda is not None and not (
            0.0 <= self.risk_aversion_lambda <= 1.0
        ):
            raise ValueError("risk_aversion_lambda must be within [0.0, 1.0]")
        if self.n_simulations < 50:
            raise ValueError("n_simulations must be at least 50")
        for ratio in self.compare_ratios:
            if not (0.0 <= ratio <= 1.0):
                raise ValueError(f"compare_ratios entries must be in [0, 1], got {ratio}")

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["forecast_signal"] = (
            self.forecast_signal.to_dict() if self.forecast_signal else None
        )
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProcurementRequest":
        copied = dict(data)
        raw_sig = copied.get("forecast_signal")
        if isinstance(raw_sig, dict):
            copied["forecast_signal"] = ForecastSignal.from_dict(raw_sig)
        valid = {k: copied[k] for k in cls.__dataclass_fields__ if k in copied}
        return cls(**valid)


@dataclass
class PlanResult:
    """Cost decomposition, distributional quantiles, CVaR-95, and stress impact."""

    da_ratio: float
    expected_total_cost: float
    expected_da_cost: float
    expected_rt_dev_cost: float
    expected_penalty_cost: float
    p10_cost: float
    p50_cost: float
    p90_cost: float
    p95_cost: float
    cvar_95: float
    stress_rt_price: float
    stress_total_cost: float
    stress_extra_cost: float
    stress_extra_cost_vs_expected: float
    objective_value: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "da_ratio": self.da_ratio,
            "day_ahead_cost": self.expected_da_cost,
            "realtime_dev_cost": self.expected_rt_dev_cost,
            "penalty_cost": self.expected_penalty_cost,
            "total_cost_expected": self.expected_total_cost,
            "p10_cost": self.p10_cost,
            "p50_cost": self.p50_cost,
            "p90_cost": self.p90_cost,
            "p95_cost": self.p95_cost,
            "cvar_95": self.cvar_95,
            "stress_rt_price": self.stress_rt_price,
            "stress_total_cost": self.stress_total_cost,
            "stress_extra_cost": self.stress_extra_cost,
            "stress_extra_cost_vs_expected": self.stress_extra_cost_vs_expected,
            "objective_value": self.objective_value,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlanResult":
        mapped = dict(data)
        aliases = {
            "day_ahead_cost": "expected_da_cost",
            "realtime_dev_cost": "expected_rt_dev_cost",
            "penalty_cost": "expected_penalty_cost",
            "total_cost_expected": "expected_total_cost",
        }
        for src, dst in aliases.items():
            if src in mapped and dst not in mapped:
                mapped[dst] = mapped[src]
        valid = {k: mapped[k] for k in cls.__dataclass_fields__ if k in mapped}
        return cls(**valid)


@dataclass
class ProcurementResponse:
    """Full decision-support payload returned to Hanwen's UI / MCP."""

    target_date: str
    forecast_signal: Dict[str, Any]
    recommended_da_ratio: float
    recommended_plan: Dict[str, Any]
    plan_comparison: List[Dict[str, Any]]
    rationale: str
    quality_status: str = "ok"
    data_quality_warnings: List[str] = field(default_factory=list)
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["meta"] = dict(self.meta)
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProcurementResponse":
        valid = {k: data[k] for k in cls.__dataclass_fields__ if k in data}
        return cls(**valid)
