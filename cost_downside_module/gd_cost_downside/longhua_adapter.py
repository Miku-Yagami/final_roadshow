"""Adapter integrating Longhua Zou's forecasting_module(1).zip (gd-da-week-v1).

Connects:
1. Updated 1,066-day Guangdong market data (2023-12-30 to 2026-11-29)
2. 283-day out-of-sample h=1 (next-day) rolling forecasts for true end-to-end
   Cost & Downside integration backtesting (Longhua + Jiaang full pipeline)
3. 7-day weekly forecast (next_week.csv: 2026-12-02 to 2026-12-08) combining
   Day-1 (h=1) execution recommendation with Day 2..7 weekly budget & CVaR-95 preview
"""

from __future__ import annotations

import io
import json
import os
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .cost_engine import RULE_VERSION, cost_components
from .distribution_model import (
    RISK_LAMBDA,
    calibration_metrics,
    causal_signal,
    evaluate_distribution,
    evaluate_gaussian_baseline,
)
from .schemas import ForecastSignal, ProcurementRequest
from .service import evaluate_procurement

DEFAULT_LONGHUA_ZIP = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "forecasting_module(1).zip")
)


def _read_csv_from_source(source_path: str, rel_path: str) -> pd.DataFrame:
    if os.path.isdir(source_path):
        full = os.path.join(source_path, rel_path)
        return pd.read_csv(full)
    with zipfile.ZipFile(source_path, "r") as zf:
        candidates = [rel_path, f"forecasting_module/{rel_path}"]
        for cand in candidates:
            if cand in zf.namelist():
                return pd.read_csv(io.BytesIO(zf.read(cand)))
    raise FileNotFoundError(f"Could not find {rel_path} inside {source_path}")


def load_longhua_market_data(
    source_path: Optional[str] = None,
) -> pd.DataFrame:
    """Load updated 1,066-day Guangdong market CSV from Longhua's zip."""
    resolved = source_path or DEFAULT_LONGHUA_ZIP
    df = _read_csv_from_source(resolved, "inputs/market.csv")
    df["market_date"] = pd.to_datetime(df["market_date"], format="%Y-%m-%d")
    for col in ["avg_dayahead_price", "realtime_avg", "max_price", "min_price", "gas_coal_spread"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["realtime_gap"] = df["realtime_avg"] - df["avg_dayahead_price"]

    req_cols = ["market_date", "avg_dayahead_price", "realtime_avg", "realtime_gap"]
    miss = df[req_cols].isna().apply(lambda r: [c for c in req_cols if r[c]], axis=1)
    df["missing_fields"] = miss.map(lambda x: ",".join(x))
    df["quality_status"] = miss.map(lambda x: "degraded" if x else "ok")
    return df.sort_values("market_date").reset_index(drop=True)


def load_longhua_backtest_signals(
    source_path: Optional[str] = None,
    horizon: int = 1,
    split: str = "test",
) -> List[Tuple[ForecastSignal, Dict[str, Any]]]:
    """Load Longhua's rolling h-day-ahead forecasts from results/backtest.csv."""
    resolved = source_path or DEFAULT_LONGHUA_ZIP
    bt = _read_csv_from_source(resolved, "results/backtest.csv")
    sub = bt[(bt["split"] == split) & (bt["h"] == int(horizon))].copy()
    sub = sub.sort_values("target").reset_index(drop=True)

    records: List[Tuple[ForecastSignal, Dict[str, Any]]] = []
    for _, row in sub.iterrows():
        q_status = "ok" if str(row.get("source_status", "approved")) == "approved" else str(
            row.get("source_status")
        )
        sig = ForecastSignal(
            target_date=str(row["target"]),
            cutoff_time=str(row["cutoff"]),
            pred_da_price=float(row["point"]),
            pred_da_quantiles={
                "p10": float(row["lower"]),
                "p50": float(row["point"]),
                "p90": float(row["upper"]),
            },
            model_version="gd-da-week-v1",
            signal_source="external_longhua_gd_da_week_v1",
            quality_status=q_status,
        )
        aux = {
            "origin": str(row["origin"]),
            "horizon": int(row["h"]),
            "actual_da": float(row["actual"]) if pd.notna(row["actual"]) else None,
            "last_price": float(row["last_price"]) if pd.notna(row["last_price"]) else None,
            "last_date": str(row["last_date"]) if pd.notna(row.get("last_date")) else None,
            "last_rt_date": str(row["last_rt_date"]) if pd.notna(row["last_rt_date"]) else None,
        }
        records.append((sig, aux))
    return records


def load_longhua_week_signals(
    source_path: Optional[str] = None,
    which: str = "next_week",
) -> List[Tuple[ForecastSignal, Dict[str, Any]]]:
    """Load Longhua's 7-day forecast table (next_week or project_week)."""
    if which not in {"next_week", "project_week"}:
        raise ValueError("which must be 'next_week' or 'project_week'")
    resolved = source_path or DEFAULT_LONGHUA_ZIP
    df = _read_csv_from_source(resolved, f"results/{which}.csv")
    df = df.sort_values("horizon").reset_index(drop=True)

    items: List[Tuple[ForecastSignal, Dict[str, Any]]] = []
    for _, row in df.iterrows():
        q_raw = str(row.get("quality_status", "ok"))
        sig = ForecastSignal(
            target_date=str(row["target_date"]),
            cutoff_time=str(row["cutoff_time"]),
            pred_da_price=float(row["da_point"]),
            pred_da_quantiles={
                "p10": float(row["da_lower80"]),
                "p50": float(row["da_point"]),
                "p90": float(row["da_upper80"]),
            },
            model_version=str(row.get("model_version", "gd-da-week-v1")),
            signal_source="external_longhua_gd_da_week_v1",
            quality_status="ok" if q_raw in {"ok", "numeric_usable"} else q_raw,
        )
        aux = {
            "horizon": int(row["horizon"]),
            "last_rt_date": str(row["last_rt_date"]) if pd.notna(row.get("last_rt_date")) else None,
            "factor_age_days": int(row["factor_age"]) if pd.notna(row.get("factor_age")) else None,
            "semantic_status": str(row.get("semantic_status", "")),
            "module_run": str(row.get("module_run", "")),
            "input_version": str(row.get("input_version", "")),
        }
        items.append((sig, aux))
    return items


def evaluate_weekly_procurement(
    demand_mwh_per_day: float = 100.0,
    demand_volatility_pct: float = 0.05,
    risk_preference: str = "balanced",
    tolerance_band_pct: float = 0.03,
    penalty_rate_cny_per_mwh: float = 50.0,
    stress_rt_price: Optional[float] = None,
    which: str = "next_week",
    source_path: Optional[str] = None,
    seed: int = 42,
    n_simulations: int = 2000,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate a full 7-day procurement & downside risk schedule from Longhua's week CSV.

    - Horizon h=1 (Day 1): marked 'execution_recommendation' (actionable next-day decision).
    - Horizon h=2..7 (Days 2-7): marked 'weekly_budget_preview' (cash-flow & tail risk preview,
      to be refreshed daily with h=1 forecasts as delivery approaches).
    """
    market_df = load_longhua_market_data(source_path)
    week_items = load_longhua_week_signals(source_path, which=which)

    daily_results: List[Dict[str, Any]] = []
    for idx, (sig, aux) in enumerate(week_items):
        # Strictly restrict historical spread pool to published RT dates (<= last_rt_date)
        if aux.get("last_rt_date"):
            causal_df = market_df[market_df["market_date"] <= pd.Timestamp(aux["last_rt_date"])].copy()
        else:
            causal_df = market_df[market_df["market_date"] < pd.Timestamp(sig.target_date)].copy()

        req = ProcurementRequest(
            target_date=sig.target_date,
            demand_mwh=demand_mwh_per_day,
            demand_volatility_pct=demand_volatility_pct,
            risk_preference=risk_preference,
            compare_ratios=[1.0, 0.8, 0.5],
            tolerance_band_pct=tolerance_band_pct,
            penalty_rate_cny_per_mwh=penalty_rate_cny_per_mwh,
            stress_rt_price=stress_rt_price,
            forecast_signal=sig,
            n_simulations=n_simulations,
            seed=seed + idx,
        )
        resp = evaluate_procurement(req, df=causal_df).to_dict()
        horizon = aux["horizon"]
        role = "execution_recommendation" if horizon == 1 else "weekly_budget_preview"
        plan_a = next(p for p in resp["plan_comparison"] if p["strategy"] == "Plan A (80% DA)")
        plan_b = next(p for p in resp["plan_comparison"] if p["strategy"] == "Plan B (50% DA)")

        daily_results.append(
            {
                "horizon": horizon,
                "decision_role": role,
                "target_date": sig.target_date,
                "cutoff_time": sig.cutoff_time,
                "pred_da_p10": sig.pred_da_quantiles["p10"],
                "pred_da_p50": sig.pred_da_quantiles["p50"],
                "pred_da_p90": sig.pred_da_quantiles["p90"],
                "recommended_da_ratio": resp["recommended_da_ratio"],
                "recommended_expected_cost": resp["recommended_plan"]["total_cost_expected"],
                "recommended_p50_cost": resp["recommended_plan"]["p50_cost"],
                "recommended_p90_cost": resp["recommended_plan"]["p90_cost"],
                "recommended_p95_cost": resp["recommended_plan"]["p95_cost"],
                "recommended_cvar_95": resp["recommended_plan"]["cvar_95"],
                "plan_a_expected_cost": plan_a["total_cost_expected"],
                "plan_a_cvar_95": plan_a["cvar_95"],
                "plan_b_expected_cost": plan_b["total_cost_expected"],
                "plan_b_cvar_95": plan_b["cvar_95"],
                "quality_status": resp["quality_status"],
                "data_quality_warnings": resp["data_quality_warnings"],
                "upstream_meta": aux,
                "full_response": resp,
            }
        )

    summary = {
        "week_name": which,
        "date_range": f"{daily_results[0]['target_date']} to {daily_results[-1]['target_date']}",
        "cutoff_time": daily_results[0]["cutoff_time"],
        "demand_mwh_per_day": demand_mwh_per_day,
        "weekly_total_demand_mwh": demand_mwh_per_day * len(daily_results),
        "risk_preference": risk_preference,
        "weekly_recommended_expected_cost": float(
            sum(d["recommended_expected_cost"] for d in daily_results)
        ),
        "weekly_recommended_p95_sum": float(
            sum(d["recommended_p95_cost"] for d in daily_results)
        ),
        "weekly_recommended_cvar95_sum": float(
            sum(d["recommended_cvar_95"] for d in daily_results)
        ),
        "weekly_plan_a_expected_cost": float(
            sum(d["plan_a_expected_cost"] for d in daily_results)
        ),
        "weekly_plan_a_cvar95_sum": float(
            sum(d["plan_a_cvar_95"] for d in daily_results)
        ),
        "weekly_plan_b_expected_cost": float(
            sum(d["plan_b_expected_cost"] for d in daily_results)
        ),
        "weekly_plan_b_cvar95_sum": float(
            sum(d["plan_b_cvar_95"] for d in daily_results)
        ),
        "weekly_cvar95_reduction_vs_plan_b": float(
            sum(d["plan_b_cvar_95"] - d["recommended_cvar_95"] for d in daily_results)
        ),
        "day1_execution_focus": {
            "target_date": daily_results[0]["target_date"],
            "recommended_da_ratio": daily_results[0]["recommended_da_ratio"],
            "expected_cost": daily_results[0]["recommended_expected_cost"],
            "cvar_95": daily_results[0]["recommended_cvar_95"],
            "note": "Use h=1 forecast for actionable next-day nomination; h=2..7 are rolling weekly budget previews.",
        },
        "meta": {
            "upstream_model": "gd-da-week-v1",
            "rule_version": RULE_VERSION,
            "is_simulated": True,
            "disclaimer": "Simulated weekly procurement & downside scenario combining Longhua gd-da-week-v1 DA intervals with historical Guangdong RT-DA spread risk.",
        },
        "daily_schedule": [
            {k: v for k, v in d.items() if k != "full_response"} for d in daily_results
        ],
    }

    if output_dir is not None:
        os.makedirs(output_dir, exist_ok=True)
        with open(
            os.path.join(output_dir, f"weekly_plan_{which}.json"), "w", encoding="utf-8"
        ) as fh:
            json.dump(summary, fh, indent=2, ensure_ascii=False)
        pd.DataFrame(
            [
                {
                    k: v
                    for k, v in d.items()
                    if k not in {"full_response", "upstream_meta", "data_quality_warnings"}
                }
                for d in daily_results
            ]
        ).to_csv(os.path.join(output_dir, f"weekly_plan_{which}.csv"), index=False)

    return summary


def run_longhua_integration_backtest(
    source_path: Optional[str] = None,
    output_dir: Optional[str] = None,
    demand_mwh: float = 100.0,
    vol: float = 0.05,
    tol: float = 0.03,
    pen: float = 50.0,
    seed: int = 42,
    n_simulations: int = 800,
) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Run true end-to-end 283-day out-of-sample integration backtest (h=1).

    Compares on identical common test days (2026-01-02 to 2026-10-11):
    1. Point Constant Baseline (no distribution)
    2. Internal Causal Baseline (no Longhua — lag-1 DA + trailing 180d shocks)
    3. Full Integrated Pipeline (Longhua gd-da-week-v1 h=1 P10/P50/P90 + Jiaang Cost & Downside)
    """
    resolved_out = output_dir or os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "outputs")
    )
    os.makedirs(resolved_out, exist_ok=True)

    market_df = load_longhua_market_data(source_path)
    market_by_date = market_df.set_index(market_df["market_date"].dt.strftime("%Y-%m-%d"))
    signals = load_longhua_backtest_signals(source_path, horizon=1, split="test")

    demand_rng = np.random.default_rng(seed + 2026)
    rows: List[Dict[str, Any]] = []
    skipped_missing_rt: List[str] = []

    for idx, (sig, aux) in enumerate(signals):
        target = sig.target_date
        if target not in market_by_date.index:
            skipped_missing_rt.append(target)
            continue
        mkt_row = market_by_date.loc[target]
        p_da_real = float(mkt_row["avg_dayahead_price"]) if pd.notna(mkt_row["avg_dayahead_price"]) else None
        p_rt_real = float(mkt_row["realtime_avg"]) if pd.notna(mkt_row["realtime_avg"]) else None
        if p_da_real is None or p_rt_real is None:
            skipped_missing_rt.append(target)
            continue

        # Respect exact published DA & RT availability (last_date / last_rt_date)
        # so both Internal Baseline and Longhua operate under identical zero-leakage cutoff
        if aux.get("last_date"):
            da_published_df = market_df[market_df["market_date"] <= pd.Timestamp(aux["last_date"])]
            # causal_signal uses market_date < target_date, so pass last_date + 1 day as cutoff
            base_cutoff_str = str((pd.Timestamp(aux["last_date"]) + pd.Timedelta(days=1)).date())
        else:
            da_published_df = market_df[market_df["market_date"] < pd.Timestamp(target)]
            base_cutoff_str = target

        if aux.get("last_rt_date"):
            hist_df = market_df[market_df["market_date"] <= pd.Timestamp(aux["last_rt_date"])]
        else:
            hist_df = da_published_df

        # 1. Internal causal baseline (strictly published-as-of-cutoff, no Longhua)
        base_hist = causal_signal(da_published_df, base_cutoff_str, window=180)
        if aux.get("last_price") is not None:
            base_hist["pred_da_price"] = float(aux["last_price"])
        base_bal, base_fixed = evaluate_distribution(
            demand=demand_mwh,
            pred_da_price=base_hist["pred_da_price"],
            spread_samples=hist_df["realtime_gap"].dropna().tail(180).to_numpy(dtype=float),
            da_delta_samples=base_hist["da_delta_samples"],
            vol=vol,
            tol=tol,
            pen=pen,
            n=n_simulations,
            seed=seed + idx,
            ratios=[1.0, 0.8, 0.5],
            lam=RISK_LAMBDA["balanced"],
        )

        # 2. Longhua gd-da-week-v1 integrated signal (P10/P50/P90 DA + causal RT-DA spreads)
        spreads_published = hist_df["realtime_gap"].dropna().tail(180).to_numpy(dtype=float)
        lh_bal, lh_fixed = evaluate_distribution(
            demand=demand_mwh,
            pred_da_price=sig.pred_da_price,
            spread_samples=spreads_published,
            vol=vol,
            tol=tol,
            pen=pen,
            n=n_simulations,
            seed=seed + idx,
            ratios=[1.0, 0.8, 0.5],
            lam=RISK_LAMBDA["balanced"],
            signal=sig,
        )

        # 3. Point-constant baseline (lag-1 DA + mean spread, zero uncertainty)
        mean_sp = float(np.mean(base_hist["spread_samples"]))
        point_cost_pred = cost_components(
            demand_mwh,
            base_bal.da_ratio,
            base_hist["pred_da_price"],
            base_hist["pred_da_price"] + mean_sp,
            tol,
            pen,
            demand_mwh,
        )["total_cost"]

        # Shared realized demand draw
        q_rt_real = (
            max(0.0, demand_mwh * (1.0 + float(demand_rng.normal(0.0, vol))))
            if vol > 0
            else demand_mwh
        )
        real_s0 = cost_components(demand_mwh, 1.0, p_da_real, p_rt_real, tol, pen, q_rt_real)["total_cost"]
        real_plana = cost_components(demand_mwh, 0.8, p_da_real, p_rt_real, tol, pen, q_rt_real)["total_cost"]
        real_planb = cost_components(demand_mwh, 0.5, p_da_real, p_rt_real, tol, pen, q_rt_real)["total_cost"]
        real_base_bal = cost_components(
            demand_mwh, base_bal.da_ratio, p_da_real, p_rt_real, tol, pen, q_rt_real
        )["total_cost"]
        real_lh_bal = cost_components(
            demand_mwh, lh_bal.da_ratio, p_da_real, p_rt_real, tol, pen, q_rt_real
        )["total_cost"]

        rows.append(
            {
                "target_date": target,
                "cutoff_time": sig.cutoff_time,
                "p_da_real": p_da_real,
                "p_rt_real": p_rt_real,
                "lh_da_p10": sig.pred_da_quantiles["p10"],
                "lh_da_p50": sig.pred_da_quantiles["p50"],
                "lh_da_p90": sig.pred_da_quantiles["p90"],
                "lag1_da": base_hist["pred_da_price"],
                "q_rt_real": q_rt_real,
                "real_s0": real_s0,
                "real_plan_a": real_plana,
                "real_plan_b": real_planb,
                "real_base_bal": real_base_bal,
                "real_lh_bal": real_lh_bal,
                "point_pred": point_cost_pred,
                "base_p50": base_bal.p50_cost,
                "base_p90": base_bal.p90_cost,
                "base_p95": base_bal.p95_cost,
                "lh_p50": lh_bal.p50_cost,
                "lh_p90": lh_bal.p90_cost,
                "lh_p95": lh_bal.p95_cost,
                "base_planb_p50": base_fixed[2].p50_cost,
                "base_planb_p90": base_fixed[2].p90_cost,
                "base_planb_p95": base_fixed[2].p95_cost,
                "lh_planb_p50": lh_fixed[2].p50_cost,
                "lh_planb_p90": lh_fixed[2].p90_cost,
                "lh_planb_p95": lh_fixed[2].p95_cost,
            }
        )

    out_df = pd.DataFrame(rows)

    # Evaluate price MAE & cost-distribution accuracy on identical 283-day window
    lag1_mae = float(np.mean(np.abs(out_df["p_da_real"] - out_df["lag1_da"])))
    lh_mae = float(np.mean(np.abs(out_df["p_da_real"] - out_df["lh_da_p50"])))

    y_cost = out_df["real_lh_bal"].to_numpy(dtype=float)
    y_planb = out_df["real_plan_b"].to_numpy(dtype=float)

    cal_point = calibration_metrics(
        y_cost,
        {
            0.5: out_df["point_pred"].to_numpy(dtype=float),
            0.9: out_df["point_pred"].to_numpy(dtype=float),
            0.95: out_df["point_pred"].to_numpy(dtype=float),
        },
    )
    cal_internal = calibration_metrics(
        y_cost,
        {
            0.5: out_df["base_p50"].to_numpy(dtype=float),
            0.9: out_df["base_p90"].to_numpy(dtype=float),
            0.95: out_df["base_p95"].to_numpy(dtype=float),
        },
    )
    cal_longhua = calibration_metrics(
        y_cost,
        {
            0.5: out_df["lh_p50"].to_numpy(dtype=float),
            0.9: out_df["lh_p90"].to_numpy(dtype=float),
            0.95: out_df["lh_p95"].to_numpy(dtype=float),
        },
    )

    cal_internal_planb = calibration_metrics(
        y_planb,
        {
            0.5: out_df["base_planb_p50"].to_numpy(dtype=float),
            0.9: out_df["base_planb_p90"].to_numpy(dtype=float),
            0.95: out_df["base_planb_p95"].to_numpy(dtype=float),
        },
    )
    cal_longhua_planb = calibration_metrics(
        y_planb,
        {
            0.5: out_df["lh_planb_p50"].to_numpy(dtype=float),
            0.9: out_df["lh_planb_p90"].to_numpy(dtype=float),
            0.95: out_df["lh_planb_p95"].to_numpy(dtype=float),
        },
    )

    def _pol_stats(col: str) -> Dict[str, float]:
        s = out_df[col]
        q95 = float(s.quantile(0.95))
        return {
            "mean_daily_cost": float(s.mean()),
            "p50": float(s.quantile(0.50)),
            "p95": q95,
            "cvar_95": float(s[s >= q95].mean()),
        }

    # Also compute live 7-day weekly plan (next_week: 2026-12-02 to 2026-12-08)
    weekly_plan = evaluate_weekly_procurement(
        demand_mwh_per_day=demand_mwh,
        demand_volatility_pct=vol,
        risk_preference="balanced",
        tolerance_band_pct=tol,
        penalty_rate_cny_per_mwh=pen,
        which="next_week",
        source_path=source_path,
        seed=seed,
        output_dir=resolved_out,
    )

    summary = {
        "meta": {
            "upstream_source": "forecasting_module(1).zip (gd-da-week-v1)",
            "horizon_used_for_backtest": 1,
            "test_date_range": f"{out_df['target_date'].min()} to {out_df['target_date'].max()}",
            "n_evaluated": int(len(out_df)),
            "n_skipped_missing_rt": int(len(skipped_missing_rt)),
            "skipped_dates": skipped_missing_rt,
            "rule_version": RULE_VERSION,
            "is_simulated": True,
            "scenario": {"demand_mwh": demand_mwh, "vol": vol, "tol": tol, "penalty_rate": pen},
        },
        "upstream_da_price_mae": {
            "lag1_baseline_mae": lag1_mae,
            "longhua_gd_da_week_v1_h1_mae": lh_mae,
            "mae_reduction_cny_mwh": lag1_mae - lh_mae,
            "mae_reduction_pct": (lag1_mae - lh_mae) / lag1_mae * 100.0,
        },
        "cost_distribution_accuracy_on_recommended": {
            "Point_Constant": cal_point,
            "Internal_Baseline_No_Longhua": cal_internal,
            "Longhua_Integrated_Full_Pipeline": cal_longhua,
            "pinball_p50_improvement_vs_internal_pct": (
                (cal_internal["pinball_0.5"] - cal_longhua["pinball_0.5"])
                / cal_internal["pinball_0.5"]
                * 100.0
            ),
            "pinball_p90_improvement_vs_internal_pct": (
                (cal_internal["pinball_0.9"] - cal_longhua["pinball_0.9"])
                / cal_internal["pinball_0.9"]
                * 100.0
            ),
            "pinball_p95_improvement_vs_internal_pct": (
                (cal_internal["pinball_0.95"] - cal_longhua["pinball_0.95"])
                / cal_internal["pinball_0.95"]
                * 100.0
            ),
        },
        "cost_distribution_accuracy_on_plan_b_50": {
            "Internal_Baseline_No_Longhua": cal_internal_planb,
            "Longhua_Integrated_Full_Pipeline": cal_longhua_planb,
        },
        "strategy_realized_costs_283d": {
            "S0_All_DA": _pol_stats("real_s0"),
            "S1a_PlanA_80": _pol_stats("real_plan_a"),
            "S1b_PlanB_50": _pol_stats("real_plan_b"),
            "S2_Internal_Balanced": _pol_stats("real_base_bal"),
            "S2_Longhua_Integrated_Balanced": _pol_stats("real_lh_bal"),
        },
        "weekly_plan_next_week_summary": {
            k: v for k, v in weekly_plan.items() if k != "daily_schedule"
        },
    }

    out_df.to_csv(os.path.join(resolved_out, "longhua_integration_backtest_daily.csv"), index=False)
    with open(
        os.path.join(resolved_out, "longhua_integration_summary.json"), "w", encoding="utf-8"
    ) as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    _plot_integration_figure(summary, weekly_plan, resolved_out)
    return summary, out_df


def _plot_integration_figure(
    summary: Dict[str, Any],
    weekly_plan: Dict[str, Any],
    output_dir: str,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update(
        {
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "font.size": 9.8,
        }
    )

    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.2), gridspec_kw={"width_ratios": [1.08, 1.25]})

    # Left: Pinball Loss reduction from Point -> Internal Baseline -> Full Longhua Integration
    acc = summary["cost_distribution_accuracy_on_recommended"]
    models = [
        ("Point_Constant", "Point\nConstant"),
        ("Internal_Baseline_No_Longhua", "Internal\nBaseline"),
        ("Longhua_Integrated_Full_Pipeline", "Longhua + Ours\n(Full Pipeline)"),
    ]
    pl50 = [acc[m]["pinball_0.5"] for m, _ in models]
    pl90 = [acc[m]["pinball_0.9"] for m, _ in models]
    pl95 = [acc[m]["pinball_0.95"] for m, _ in models]

    x = np.arange(len(models))
    w = 0.25
    axes[0].bar(x - w, pl50, w, label="P50 Pinball (↓)", color="#6baed6")
    axes[0].bar(x, pl90, w, label="P90 Pinball (↓)", color="#fd8d3c")
    axes[0].bar(x + w, pl95, w, label="P95 Pinball (↓)", color="#e31a1c")
    for idx_m in range(len(models)):
        axes[0].text(x[idx_m] - w, pl50[idx_m] + 45, f"{pl50[idx_m]:,.0f}", ha="center", fontsize=8.0)
        axes[0].text(x[idx_m], pl90[idx_m] + 45, f"{pl90[idx_m]:,.0f}", ha="center", fontsize=8.0)
        axes[0].text(
            x[idx_m] + w,
            pl95[idx_m] + 45,
            f"{pl95[idx_m]:,.0f}",
            ha="center",
            fontsize=8.0,
            fontweight="bold" if idx_m == 2 else "normal",
        )
    axes[0].set_xticks(x, [lbl for _, lbl in models])
    axes[0].set_ylim(0, max(pl50 + pl90 + pl95) * 1.22)
    axes[0].set_ylabel("Out-of-Sample Pinball Loss (CNY/day)")
    n_eval = summary["meta"]["n_evaluated"]
    axes[0].set_title(f"End-to-End Integration Gain (h=1, N={n_eval} Test Days)")
    axes[0].legend(loc="upper right", frameon=True, fontsize=8.5)

    # Right: Live 7-Day Weekly Procurement Budget & Downside Preview (2026-12-02 to 2026-12-08)
    sched = weekly_plan["daily_schedule"]
    days = [f"{d['target_date'][5:]}\n(D+{d['horizon']})" for d in sched]
    exp_k = [d["recommended_expected_cost"] / 1000.0 for d in sched]
    p95_k = [d["recommended_p95_cost"] / 1000.0 for d in sched]
    cvar_k = [d["recommended_cvar_95"] / 1000.0 for d in sched]
    planb_cvar_k = [d["plan_b_cvar_95"] / 1000.0 for d in sched]

    dx = np.arange(len(sched))
    axes[1].fill_between(dx, exp_k, p95_k, color="#9ecae1", alpha=0.45, label="Recommended: Expected to P95")
    axes[1].plot(dx, exp_k, marker="o", color="#08519c", lw=2.0, label="Recommended Expected Cost")
    axes[1].plot(dx, cvar_k, marker="s", color="#e6550d", lw=1.8, ls="--", label="Recommended CVaR-95")
    axes[1].plot(dx, planb_cvar_k, marker="^", color="#cb181d", lw=1.6, ls=":", label="Plan B (50% DA) CVaR-95")
    axes[1].axvspan(-0.35, 0.35, color="#31a354", alpha=0.12)
    axes[1].text(
        0,
        min(exp_k) - 3.2,
        "Actionable\nD+1 (h=1)",
        ha="center",
        fontsize=7.8,
        color="#1b7837",
        fontweight="bold",
    )
    axes[1].set_xticks(dx, days, fontsize=8.5)
    axes[1].set_ylabel("Daily Cost (Thousand CNY, 100 MWh)")
    axes[1].set_ylim(min(exp_k) - 5.5, max(planb_cvar_k) * 1.12)
    axes[1].set_title(f"Live 7-Day Schedule ({weekly_plan['date_range']}, rule_v0)")
    axes[1].legend(loc="upper left", frameon=True, fontsize=8.0)

    fig.suptitle(
        "Full Pipeline: Longhua gd-da-week-v1 Forecast + Jiaang Cost & Downside (Simulated, Not Measured Savings)",
        fontsize=9.5,
        color="#555555",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(output_dir, "fig5_longhua_integration_weekly.png"), dpi=170)
    plt.close(fig)
