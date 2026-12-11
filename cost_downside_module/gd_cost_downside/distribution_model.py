"""Causal conditional cost distribution model, CVaR-95 optimizer, and scoring."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .cost_engine import cost_components
from .schemas import ForecastSignal, PlanResult

RISK_LAMBDA: Dict[str, float] = {
    "conservative": 0.75,
    "balanced": 0.50,
    "aggressive": 0.20,
}


def causal_signal(
    df: pd.DataFrame,
    target_date: str,
    window: int = 180,
) -> Dict[str, Any]:
    """Build strictly causal (history_date < target_date) baseline signal & shocks.

    Returns joint empirical pairs (da_delta, rt_spread) from the trailing window
    so that Monte Carlo scenarios capture BOTH day-ahead forecast uncertainty
    and the real dependence between DA price jumps and RT spread spikes.
    """
    cutoff_ts = pd.Timestamp(target_date)
    hist = (
        df[df["market_date"] < cutoff_ts]
        .sort_values("market_date")
        .copy()
    )
    if hist.empty or hist["avg_dayahead_price"].dropna().empty:
        return {
            "pred_da_price": 350.0,
            "cutoff_time": f"{(cutoff_ts - pd.Timedelta(days=1)).strftime('%Y-%m-%d')}T23:59:59+08:00",
            "da_delta_samples": np.array([0.0]),
            "spread_samples": np.array([0.0]),
            "quality_status": "degraded",
            "signal_source": "internal_causal_baseline",
            "history_count": 0,
        }

    hist["da_delta"] = hist["avg_dayahead_price"].diff()
    valid_da = hist.dropna(subset=["avg_dayahead_price"])
    last_date = valid_da["market_date"].iloc[-1]
    pred_da = float(valid_da["avg_dayahead_price"].iloc[-1])
    cutoff_iso = f"{last_date.strftime('%Y-%m-%d')}T23:59:59+08:00"

    tail_window = hist.tail(window)
    joint = tail_window.dropna(subset=["da_delta", "realtime_gap"])
    if len(joint) >= 5:
        da_deltas = joint["da_delta"].to_numpy(dtype=float)
        spreads = joint["realtime_gap"].to_numpy(dtype=float)
    else:
        spreads = tail_window["realtime_gap"].dropna().to_numpy(dtype=float)
        da_deltas = tail_window["da_delta"].dropna().to_numpy(dtype=float)
        if len(spreads) == 0:
            spreads = np.array([0.0])
        if len(da_deltas) == 0:
            da_deltas = np.zeros_like(spreads)
        else:
            min_len = min(len(spreads), len(da_deltas))
            spreads = spreads[-min_len:]
            da_deltas = da_deltas[-min_len:]

    quality = "ok" if len(joint) >= 30 else "degraded"
    return {
        "pred_da_price": pred_da,
        "cutoff_time": cutoff_iso,
        "da_delta_samples": da_deltas,
        "spread_samples": spreads,
        "quality_status": quality,
        "signal_source": "internal_causal_baseline",
        "history_count": int(len(joint)),
    }


def _sample_from_quantiles(
    quantiles: Dict[str, float],
    n: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Sample smoothly from {p10, p50, p90} with linear tail extrapolation."""
    p10 = quantiles.get("p10")
    p50 = quantiles.get("p50")
    p90 = quantiles.get("p90")
    if p10 is None or p50 is None or p90 is None:
        center = float(p50 if p50 is not None else 0.0)
        return np.full(n, center, dtype=float)

    p10_f, p50_f, p90_f = float(p10), float(p50), float(p90)
    u = rng.random(n)
    out = np.empty(n, dtype=float)

    lower_slope = (p50_f - p10_f) / 0.4
    upper_slope = (p90_f - p50_f) / 0.4

    mask_lo = u < 0.1
    mask_mid1 = (u >= 0.1) & (u <= 0.5)
    mask_mid2 = (u > 0.5) & (u <= 0.9)
    mask_hi = u > 0.9

    out[mask_lo] = p10_f - (0.1 - u[mask_lo]) * lower_slope
    out[mask_mid1] = p10_f + (u[mask_mid1] - 0.1) * lower_slope
    out[mask_mid2] = p50_f + (u[mask_mid2] - 0.5) * upper_slope
    out[mask_hi] = p90_f + (u[mask_hi] - 0.9) * upper_slope
    return np.maximum(0.0, out)


def _simulate_scenarios(
    demand_mwh: float,
    pred_da_price: float,
    spread_samples: np.ndarray,
    da_delta_samples: Optional[np.ndarray],
    demand_volatility_pct: float,
    n_simulations: int,
    seed: int,
    signal: Optional[ForecastSignal] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Draw a common scenario set (p_da, p_rt, q_rt) shared across all candidate ratios.

    Using common random numbers across candidate w in [0, 1] eliminates Monte Carlo
    jitter when comparing policies and guarantees smooth risk-aversion monotonicity.
    """
    rng = np.random.default_rng(seed)
    spreads = np.asarray(spread_samples, dtype=float)
    if spreads.size == 0:
        spreads = np.array([0.0], dtype=float)

    if da_delta_samples is not None and len(da_delta_samples) == len(spreads):
        da_deltas = np.asarray(da_delta_samples, dtype=float)
        idx = rng.integers(0, len(spreads), size=n_simulations)
        sampled_da_delta = da_deltas[idx]
        sampled_spread = spreads[idx]
    else:
        sampled_spread = rng.choice(spreads, size=n_simulations, replace=True)
        if da_delta_samples is not None and len(da_delta_samples) > 0:
            sampled_da_delta = rng.choice(
                np.asarray(da_delta_samples, dtype=float),
                size=n_simulations,
                replace=True,
            )
        else:
            sampled_da_delta = np.zeros(n_simulations, dtype=float)

    # 1. Day-ahead price distribution
    if signal and signal.pred_da_quantiles:
        p_da_sim = _sample_from_quantiles(signal.pred_da_quantiles, n_simulations, rng)
    else:
        p_da_sim = np.maximum(0.0, float(pred_da_price) + sampled_da_delta)

    # 2. Real-time price distribution (honors explicit pred_rt_quantiles, pred_rt_price, or pred_spread)
    if signal and signal.pred_rt_quantiles:
        p_rt_sim = _sample_from_quantiles(signal.pred_rt_quantiles, n_simulations, rng)
        base_rt_price = float(
            signal.pred_rt_price
            if signal.pred_rt_price is not None
            else signal.pred_rt_quantiles.get("p50", pred_da_price)
        )
    elif signal and signal.pred_rt_price is not None:
        target_spread = float(signal.pred_rt_price) - float(pred_da_price)
        centered_spread = sampled_spread - float(np.mean(spreads)) + target_spread
        p_rt_sim = np.maximum(0.0, p_da_sim + centered_spread)
        base_rt_price = float(signal.pred_rt_price)
    elif signal and signal.pred_spread is not None:
        centered_spread = sampled_spread - float(np.mean(spreads)) + float(signal.pred_spread)
        p_rt_sim = np.maximum(0.0, p_da_sim + centered_spread)
        base_rt_price = float(pred_da_price) + float(signal.pred_spread)
    else:
        p_rt_sim = np.maximum(0.0, p_da_sim + sampled_spread)
        base_rt_price = float(pred_da_price) + float(np.mean(spreads))

    # 3. Realized load scenarios
    if demand_volatility_pct > 0:
        q_rt_sim = np.maximum(
            0.0,
            float(demand_mwh) * (1.0 + rng.normal(0.0, float(demand_volatility_pct), size=n_simulations)),
        )
    else:
        q_rt_sim = np.full(n_simulations, float(demand_mwh), dtype=float)

    return p_da_sim, p_rt_sim, q_rt_sim, base_rt_price


def _evaluate_plan_on_scenarios(
    demand_mwh: float,
    da_ratio: float,
    pred_da_price: float,
    base_rt_price: float,
    p_da_sim: np.ndarray,
    p_rt_sim: np.ndarray,
    q_rt_sim: np.ndarray,
    tolerance_band_pct: float,
    penalty_rate_cny_per_mwh: float,
    stress_rt_price: float,
    risk_lambda: float,
) -> PlanResult:
    q_da = float(da_ratio) * float(demand_mwh)
    dev = q_rt_sim - q_da
    da_costs = q_da * p_da_sim
    rt_costs = dev * p_rt_sim
    pen_costs = (
        np.maximum(0.0, np.abs(dev) - float(tolerance_band_pct) * float(demand_mwh))
        * float(penalty_rate_cny_per_mwh)
    )
    total_costs = da_costs + rt_costs + pen_costs

    expected_total = float(np.mean(total_costs))
    p10, p50, p90, p95 = [float(v) for v in np.quantile(total_costs, [0.10, 0.50, 0.90, 0.95])]
    tail_count = max(1, int(np.ceil(0.05 * len(total_costs))))
    cvar_95 = float(np.mean(np.sort(total_costs)[-tail_count:]))

    # Deterministic stress test (consistent with Poster 02B definition)
    base_det = cost_components(
        demand_mwh,
        da_ratio,
        pred_da_price,
        base_rt_price,
        tolerance_band_pct,
        penalty_rate_cny_per_mwh,
        demand_mwh,
    )["total_cost"]
    stress_det = cost_components(
        demand_mwh,
        da_ratio,
        pred_da_price,
        stress_rt_price,
        tolerance_band_pct,
        penalty_rate_cny_per_mwh,
        demand_mwh,
    )["total_cost"]

    objective = (1.0 - float(risk_lambda)) * expected_total + float(risk_lambda) * cvar_95

    return PlanResult(
        da_ratio=float(da_ratio),
        expected_total_cost=expected_total,
        expected_da_cost=float(np.mean(da_costs)),
        expected_rt_dev_cost=float(np.mean(rt_costs)),
        expected_penalty_cost=float(np.mean(pen_costs)),
        p10_cost=p10,
        p50_cost=p50,
        p90_cost=p90,
        p95_cost=p95,
        cvar_95=cvar_95,
        stress_rt_price=float(stress_rt_price),
        stress_total_cost=float(stress_det),
        stress_extra_cost=float(stress_det - base_det),
        stress_extra_cost_vs_expected=float(stress_det - expected_total),
        objective_value=float(objective),
    )


def evaluate_distribution(
    demand: float,
    pred_da_price: float,
    spread_samples: Sequence[float],
    vol: float = 0.05,
    tol: float = 0.03,
    pen: float = 50.0,
    n: int = 2000,
    stress: Optional[float] = None,
    seed: int = 42,
    ratios: Optional[Sequence[float]] = None,
    lam: float = 0.50,
    signal: Optional[ForecastSignal] = None,
    da_delta_samples: Optional[Sequence[float]] = None,
) -> Tuple[PlanResult, List[PlanResult]]:
    """Optimize DA ratio w in [0, 1] and evaluate fixed comparison plans."""
    compare_ratios = list(ratios) if ratios is not None else [1.0, 0.8, 0.5]
    spreads_arr = np.asarray(spread_samples, dtype=float)
    if spreads_arr.size == 0:
        spreads_arr = np.array([0.0], dtype=float)

    p_da_sim, p_rt_sim, q_rt_sim, base_rt_price = _simulate_scenarios(
        demand_mwh=demand,
        pred_da_price=pred_da_price,
        spread_samples=spreads_arr,
        da_delta_samples=np.asarray(da_delta_samples, dtype=float)
        if da_delta_samples is not None
        else None,
        demand_volatility_pct=vol,
        n_simulations=n,
        seed=seed,
        signal=signal,
    )

    if stress is not None:
        stress_rt = float(stress)
    elif signal and signal.pred_rt_quantiles and signal.pred_rt_quantiles.get("p90") is not None:
        stress_rt = float(signal.pred_rt_quantiles["p90"])
    else:
        stress_rt = float(pred_da_price) + float(np.quantile(spreads_arr, 0.95))

    grid = np.round(np.arange(0.0, 1.0001, 0.05), 2)
    grid_plans = [
        _evaluate_plan_on_scenarios(
            demand_mwh=demand,
            da_ratio=float(w),
            pred_da_price=pred_da_price,
            base_rt_price=base_rt_price,
            p_da_sim=p_da_sim,
            p_rt_sim=p_rt_sim,
            q_rt_sim=q_rt_sim,
            tolerance_band_pct=tol,
            penalty_rate_cny_per_mwh=pen,
            stress_rt_price=stress_rt,
            risk_lambda=lam,
        )
        for w in grid
    ]
    best = min(grid_plans, key=lambda p: p.objective_value)

    fixed_plans = [
        _evaluate_plan_on_scenarios(
            demand_mwh=demand,
            da_ratio=float(w),
            pred_da_price=pred_da_price,
            base_rt_price=base_rt_price,
            p_da_sim=p_da_sim,
            p_rt_sim=p_rt_sim,
            q_rt_sim=q_rt_sim,
            tolerance_band_pct=tol,
            penalty_rate_cny_per_mwh=pen,
            stress_rt_price=stress_rt,
            risk_lambda=lam,
        )
        for w in compare_ratios
    ]
    return best, fixed_plans


def pinball_loss(y: Sequence[float], qpred: Sequence[float], q: float) -> float:
    y_arr = np.asarray(y, dtype=float)
    p_arr = np.asarray(qpred, dtype=float)
    diff = y_arr - p_arr
    return float(np.mean(np.where(diff >= 0, q * diff, (q - 1.0) * diff)))


def calibration_metrics(
    y: Sequence[float],
    preds: Dict[float, Sequence[float]],
) -> Dict[str, float]:
    out: Dict[str, float] = {}
    y_arr = np.asarray(y, dtype=float)
    for q in (0.5, 0.9, 0.95):
        p_arr = np.asarray(preds[q], dtype=float)
        out[f"pinball_{q}"] = pinball_loss(y_arr, p_arr, q)
    for q in (0.5, 0.9, 0.95):
        p_arr = np.asarray(preds[q], dtype=float)
        out[f"coverage_{q}"] = float(np.mean(y_arr <= p_arr))
    return out


def evaluate_gaussian_baseline(
    demand: float,
    da_ratio: float,
    pred_da_price: float,
    spread_samples: Sequence[float],
    da_delta_samples: Optional[Sequence[float]] = None,
    vol: float = 0.05,
    tol: float = 0.03,
    pen: float = 50.0,
    n: int = 2000,
    seed: int = 42,
) -> Dict[str, float]:
    """Parametric Gaussian Normal benchmark for cost distribution quantiles.

    Fits causal sample mean and covariance of (da_delta, rt_spread) assuming a
    symmetric bivariate Normal distribution, illustrating why Gaussian assumptions
    underestimate right-skewed electricity spike tails.
    """
    rng = np.random.default_rng(seed)
    spreads = np.asarray(spread_samples, dtype=float)
    if spreads.size < 2:
        spreads = np.array([0.0, 0.0], dtype=float)

    if da_delta_samples is not None and len(da_delta_samples) == len(spreads) and len(spreads) >= 2:
        da_deltas = np.asarray(da_delta_samples, dtype=float)
        mat = np.column_stack([da_deltas, spreads])
        mean_vec = np.mean(mat, axis=0)
        cov_mat = np.cov(mat, rowvar=False)
        # Ensure numerical PSD stability
        cov_mat = np.asarray(cov_mat, dtype=float) + np.eye(2) * 1e-6
        draws = rng.multivariate_normal(mean_vec, cov_mat, size=n)
        p_da_sim = np.maximum(0.0, float(pred_da_price) + draws[:, 0])
        p_rt_sim = np.maximum(0.0, p_da_sim + draws[:, 1])
    else:
        mu_s = float(np.mean(spreads))
        sd_s = float(np.std(spreads, ddof=1)) if spreads.size > 1 else 0.0
        p_da_sim = np.full(n, float(pred_da_price), dtype=float)
        p_rt_sim = np.maximum(0.0, p_da_sim + rng.normal(mu_s, sd_s, size=n))

    if vol > 0:
        q_rt_sim = np.maximum(0.0, float(demand) * (1.0 + rng.normal(0.0, float(vol), size=n)))
    else:
        q_rt_sim = np.full(n, float(demand), dtype=float)

    q_da = float(da_ratio) * float(demand)
    dev = q_rt_sim - q_da
    total = (
        q_da * p_da_sim
        + dev * p_rt_sim
        + np.maximum(0.0, np.abs(dev) - float(tol) * float(demand)) * float(pen)
    )
    p50, p90, p95 = [float(v) for v in np.quantile(total, [0.50, 0.90, 0.95])]
    tail_k = max(1, int(np.ceil(0.05 * n)))
    cvar_95 = float(np.mean(np.sort(total)[-tail_k:]))
    return {
        "mean_cost": float(np.mean(total)),
        "p50_cost": p50,
        "p90_cost": p90,
        "p95_cost": p95,
        "cvar_95": cvar_95,
    }

