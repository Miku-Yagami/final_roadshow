"""Three-part electricity procurement execution cost engine (rule_v0)."""

from __future__ import annotations

from typing import Dict, Optional


RULE_VERSION = "rule_v0_unverified_assumption"


def cost_components(
    demand_mwh: float,
    da_ratio: float,
    p_da: float,
    p_rt: float,
    tolerance_band_pct: float = 0.03,
    penalty_rate_cny_per_mwh: float = 50.0,
    demand_realized: Optional[float] = None,
) -> Dict[str, float]:
    """Compute 3-part procurement execution cost under versioned rule_v0.

    C_DA      = q_DA * p_DA
    C_dev     = (q_RT - q_DA) * p_RT
    C_penalty = max(0, |q_RT - q_DA| - tolerance_band_pct * Q_forecast) * penalty_rate
    C_total   = C_DA + C_dev + C_penalty
    """
    q_forecast = float(demand_mwh)
    q_da = float(da_ratio) * q_forecast
    q_rt = q_forecast if demand_realized is None else max(0.0, float(demand_realized))
    deviation = q_rt - q_da

    da_cost = q_da * float(p_da)
    rt_dev_cost = deviation * float(p_rt)
    excess_dev = max(0.0, abs(deviation) - float(tolerance_band_pct) * q_forecast)
    penalty_cost = excess_dev * float(penalty_rate_cny_per_mwh)
    total_cost = da_cost + rt_dev_cost + penalty_cost

    return {
        "q_da_mwh": float(q_da),
        "q_rt_mwh": float(q_rt),
        "deviation_mwh": float(deviation),
        "day_ahead_cost": float(da_cost),
        "realtime_dev_cost": float(rt_dev_cost),
        "penalty_cost": float(penalty_cost),
        "total_cost": float(total_cost),
        "total_cost_expected": float(total_cost),
    }


def verify_poster_case_02b() -> Dict[str, float]:
    """Verify exact arithmetic of UCMP 6050 Final Poster Section 02B.

    Scenario: Demand = 100 MWh, Day-ahead = 420 CNY/MWh,
    Real-time rises from 440 -> 600 CNY/MWh (deterministic, zero penalty).
    - Plan A (80% DA): 42,400 -> 45,600 (+3,200)
    - Plan B (50% DA): 43,000 -> 51,000 (+8,000)
    """
    plan_a_base = cost_components(100.0, 0.80, 420.0, 440.0, 0.0, 0.0)
    plan_a_stress = cost_components(100.0, 0.80, 420.0, 600.0, 0.0, 0.0)
    plan_b_base = cost_components(100.0, 0.50, 420.0, 440.0, 0.0, 0.0)
    plan_b_stress = cost_components(100.0, 0.50, 420.0, 600.0, 0.0, 0.0)

    return {
        "demand_mwh": 100.0,
        "day_ahead_price": 420.0,
        "base_rt_price": 440.0,
        "stress_rt_price": 600.0,
        "plan_a_ratio": 0.80,
        "plan_a_base": plan_a_base["total_cost"],
        "plan_a_stress": plan_a_stress["total_cost"],
        "plan_a_extra": plan_a_stress["total_cost"] - plan_a_base["total_cost"],
        "plan_b_ratio": 0.50,
        "plan_b_base": plan_b_base["total_cost"],
        "plan_b_stress": plan_b_stress["total_cost"],
        "plan_b_extra": plan_b_stress["total_cost"] - plan_b_base["total_cost"],
    }


poster_02b_verification = verify_poster_case_02b
