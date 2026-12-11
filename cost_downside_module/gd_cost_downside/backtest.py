"""Strict chronological out-of-sample rolling backtest and benchmark figures."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .cost_engine import RULE_VERSION, cost_components, verify_poster_case_02b
from .data_loader import load_data
from .distribution_model import (
    calibration_metrics,
    causal_signal,
    evaluate_distribution,
    evaluate_gaussian_baseline,
)

POLICY_ORDER = [
    "S0_All_DA",
    "S1a_PlanA_80",
    "S1b_PlanB_50",
    "S2_MeanOnly_Greedy",
    "S2_RiskAware_Balanced",
    "S2_RiskAware_Conservative",
    "S4_Perfect_Foresight_Oracle",
]


def _run_scenario(
    df: pd.DataFrame,
    warmup: int,
    demand_mwh: float,
    vol: float,
    tol: float,
    pen: float,
    seed: int,
    n_simulations: int = 600,
) -> Tuple[pd.DataFrame, List[str], List[str]]:
    rows: List[Dict[str, Any]] = []
    skipped_warmup: List[str] = []
    skipped_missing: List[str] = []

    demand_rng = np.random.default_rng(seed + 999)
    ratio_grid = np.round(np.arange(0.0, 1.0001, 0.05), 2)

    for idx, row in df.iterrows():
        date_str = str(row["market_date"].date())
        if idx < warmup:
            skipped_warmup.append(date_str)
            continue
        if pd.isna(row["avg_dayahead_price"]) or pd.isna(row["realtime_avg"]):
            skipped_missing.append(date_str)
            continue

        hist = causal_signal(df, date_str, window=180)
        best_greedy, _ = evaluate_distribution(
            demand=demand_mwh,
            pred_da_price=hist["pred_da_price"],
            spread_samples=hist["spread_samples"],
            vol=vol,
            tol=tol,
            pen=pen,
            n=n_simulations,
            stress=None,
            seed=seed + idx,
            ratios=[1.0, 0.8, 0.5],
            lam=0.0,
            da_delta_samples=hist["da_delta_samples"],
        )
        best_bal, fixed_bal = evaluate_distribution(
            demand=demand_mwh,
            pred_da_price=hist["pred_da_price"],
            spread_samples=hist["spread_samples"],
            vol=vol,
            tol=tol,
            pen=pen,
            n=n_simulations,
            stress=None,
            seed=seed + idx,
            ratios=[1.0, 0.8, 0.5],
            lam=0.50,
            da_delta_samples=hist["da_delta_samples"],
        )
        best_con, _ = evaluate_distribution(
            demand=demand_mwh,
            pred_da_price=hist["pred_da_price"],
            spread_samples=hist["spread_samples"],
            vol=vol,
            tol=tol,
            pen=pen,
            n=n_simulations,
            stress=None,
            seed=seed + idx,
            ratios=[1.0, 0.8, 0.5],
            lam=0.75,
            da_delta_samples=hist["da_delta_samples"],
        )
        plan_b_emp = fixed_bal[2]

        # Parametric Gaussian benchmark (same causal window & seed) on S2_Balanced and Plan B (50%)
        gauss_bal = evaluate_gaussian_baseline(
            demand=demand_mwh,
            da_ratio=best_bal.da_ratio,
            pred_da_price=hist["pred_da_price"],
            spread_samples=hist["spread_samples"],
            da_delta_samples=hist["da_delta_samples"],
            vol=vol,
            tol=tol,
            pen=pen,
            n=n_simulations,
            seed=seed + idx,
        )
        gauss_plan_b = evaluate_gaussian_baseline(
            demand=demand_mwh,
            da_ratio=0.50,
            pred_da_price=hist["pred_da_price"],
            spread_samples=hist["spread_samples"],
            da_delta_samples=hist["da_delta_samples"],
            vol=vol,
            tol=tol,
            pen=pen,
            n=n_simulations,
            seed=seed + idx,
        )

        # Deterministic point-forecast benchmark (no uncertainty distribution)
        base_rt_est = hist["pred_da_price"] + float(np.mean(hist["spread_samples"]))
        point_bal = cost_components(
            demand_mwh, best_bal.da_ratio, hist["pred_da_price"], base_rt_est, tol, pen, demand_mwh
        )["total_cost"]
        point_plan_b = cost_components(
            demand_mwh, 0.50, hist["pred_da_price"], base_rt_est, tol, pen, demand_mwh
        )["total_cost"]

        # Shared realized demand draw across all policies on day t
        q_rt_realized = (
            max(0.0, demand_mwh * (1.0 + float(demand_rng.normal(0.0, vol))))
            if vol > 0
            else demand_mwh
        )
        p_da_real = float(row["avg_dayahead_price"])
        p_rt_real = float(row["realtime_avg"])

        policy_ratios = {
            "S0_All_DA": 1.0,
            "S1a_PlanA_80": 0.80,
            "S1b_PlanB_50": 0.50,
            "S2_MeanOnly_Greedy": best_greedy.da_ratio,
            "S2_RiskAware_Balanced": best_bal.da_ratio,
            "S2_RiskAware_Conservative": best_con.da_ratio,
        }
        costs: Dict[str, float] = {}
        for name, ratio in policy_ratios.items():
            costs[name] = cost_components(
                demand_mwh, ratio, p_da_real, p_rt_real, tol, pen, q_rt_realized
            )["total_cost"]

        oracle_cost = min(
            cost_components(
                demand_mwh, float(w), p_da_real, p_rt_real, tol, pen, q_rt_realized
            )["total_cost"]
            for w in ratio_grid
        )
        costs["S4_Perfect_Foresight_Oracle"] = float(oracle_cost)

        rows.append(
            {
                "market_date": date_str,
                "p_da_real": p_da_real,
                "p_rt_real": p_rt_real,
                "q_rt_realized": q_rt_realized,
                "ratio_greedy": best_greedy.da_ratio,
                "ratio_balanced": best_bal.da_ratio,
                "ratio_conservative": best_con.da_ratio,
                **costs,
                "pred_p50": best_bal.p50_cost,
                "pred_p90": best_bal.p90_cost,
                "pred_p95": best_bal.p95_cost,
                "gauss_bal_p50": gauss_bal["p50_cost"],
                "gauss_bal_p90": gauss_bal["p90_cost"],
                "gauss_bal_p95": gauss_bal["p95_cost"],
                "point_bal": point_bal,
                "emp_planb_p50": plan_b_emp.p50_cost,
                "emp_planb_p90": plan_b_emp.p90_cost,
                "emp_planb_p95": plan_b_emp.p95_cost,
                "gauss_planb_p50": gauss_plan_b["p50_cost"],
                "gauss_planb_p90": gauss_plan_b["p90_cost"],
                "gauss_planb_p95": gauss_plan_b["p95_cost"],
                "point_planb": point_plan_b,
            }
        )

    return pd.DataFrame(rows), skipped_warmup, skipped_missing


def _summarize_scenario(
    out: pd.DataFrame,
    skipped_warmup: List[str],
    skipped_missing: List[str],
) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for policy in POLICY_ORDER:
        series = out[policy]
        q95 = float(series.quantile(0.95))
        tail = series[series >= q95]
        cvar_95 = float(tail.mean()) if len(tail) else q95
        summary[policy] = {
            "mean_daily_cost": float(series.mean()),
            "cumulative_cost": float(series.sum()),
            "mean_regret_vs_oracle": float(
                (series - out["S4_Perfect_Foresight_Oracle"]).mean()
            ),
            "p50": float(series.quantile(0.50)),
            "p90": float(series.quantile(0.90)),
            "p95": q95,
            "cvar_95": cvar_95,
            "worst_5pct_mean_cost": cvar_95,
            "non_implementable_bound": policy == "S4_Perfect_Foresight_Oracle",
        }

    y_bal = out["S2_RiskAware_Balanced"].to_numpy(dtype=float)
    y_planb = out["S1b_PlanB_50"].to_numpy(dtype=float)

    emp_bal_cal = calibration_metrics(
        y_bal,
        {
            0.5: out["pred_p50"].to_numpy(dtype=float),
            0.9: out["pred_p90"].to_numpy(dtype=float),
            0.95: out["pred_p95"].to_numpy(dtype=float),
        },
    )
    gauss_bal_cal = calibration_metrics(
        y_bal,
        {
            0.5: out["gauss_bal_p50"].to_numpy(dtype=float),
            0.9: out["gauss_bal_p90"].to_numpy(dtype=float),
            0.95: out["gauss_bal_p95"].to_numpy(dtype=float),
        },
    )
    point_bal_cal = calibration_metrics(
        y_bal,
        {
            0.5: out["point_bal"].to_numpy(dtype=float),
            0.9: out["point_bal"].to_numpy(dtype=float),
            0.95: out["point_bal"].to_numpy(dtype=float),
        },
    )

    emp_planb_cal = calibration_metrics(
        y_planb,
        {
            0.5: out["emp_planb_p50"].to_numpy(dtype=float),
            0.9: out["emp_planb_p90"].to_numpy(dtype=float),
            0.95: out["emp_planb_p95"].to_numpy(dtype=float),
        },
    )
    gauss_planb_cal = calibration_metrics(
        y_planb,
        {
            0.5: out["gauss_planb_p50"].to_numpy(dtype=float),
            0.9: out["gauss_planb_p90"].to_numpy(dtype=float),
            0.95: out["gauss_planb_p95"].to_numpy(dtype=float),
        },
    )
    point_planb_cal = calibration_metrics(
        y_planb,
        {
            0.5: out["point_planb"].to_numpy(dtype=float),
            0.9: out["point_planb"].to_numpy(dtype=float),
            0.95: out["point_planb"].to_numpy(dtype=float),
        },
    )

    summary["calibration"] = emp_bal_cal
    summary["distribution_benchmarks"] = {
        "on_S2_RiskAware_Balanced": {
            "Point_Constant": point_bal_cal,
            "Gaussian_Normal": gauss_bal_cal,
            "Empirical_Joint_Ours": emp_bal_cal,
        },
        "on_S1b_PlanB_50": {
            "Point_Constant": point_planb_cal,
            "Gaussian_Normal": gauss_planb_cal,
            "Empirical_Joint_Ours": emp_planb_cal,
        },
    }
    summary["avg_recommended_ratio_greedy"] = float(out["ratio_greedy"].mean())
    summary["avg_recommended_ratio_balanced"] = float(out["ratio_balanced"].mean())
    summary["avg_recommended_ratio_conservative"] = float(out["ratio_conservative"].mean())
    summary["n_evaluated"] = int(len(out))
    summary["n_skipped_warmup"] = int(len(skipped_warmup))
    summary["n_skipped_missing_rt"] = int(len(skipped_missing))
    summary["skipped_missing_rt_dates"] = skipped_missing
    return summary


def _generate_figures(
    base_out: pd.DataFrame,
    base_summary: Dict[str, Any],
    pure_summary: Dict[str, Any],
    df: pd.DataFrame,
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
            "font.size": 10,
        }
    )

    # --- Figure 1: Historical Guangdong DA vs RT Prices & Asymmetric Spread Tail ---
    fig, axes = plt.subplots(2, 1, figsize=(10.5, 7.2), gridspec_kw={"height_ratios": [1.15, 1.0]})
    axes[0].plot(df["market_date"], df["avg_dayahead_price"], label="Day-Ahead Avg", color="#1f77b4", lw=1.2)
    axes[0].plot(df["market_date"], df["realtime_avg"], label="Real-Time Avg", color="#ff7f0e", lw=1.0, alpha=0.8)
    n_missing = int(df["realtime_avg"].isna().sum())
    axes[0].set_title(
        f"Guangdong Spot Daily Prices (2023-12-30 to 2026-10-17, N={len(df)}, {n_missing} RT-missing days flagged)"
    )
    axes[0].set_ylabel("Price (CNY/MWh)")
    axes[0].legend(loc="upper left", frameon=True)

    spread = df["realtime_gap"].dropna()
    p95_s = float(spread.quantile(0.95))
    max_s = float(spread.max())
    mean_s = float(spread.mean())
    axes[1].hist(spread, bins=50, color="#d95f02", alpha=0.82, edgecolor="white", linewidth=0.4)
    axes[1].axvline(mean_s, color="#2b2b2b", ls="-", lw=1.3, label=f"Mean: {mean_s:+.2f}")
    axes[1].axvline(p95_s, color="#7570b3", ls="--", lw=1.5, label=f"P95: {p95_s:+.1f}")
    axes[1].axvline(max_s, color="#e41a1c", ls="--", lw=1.6, label=f"Max upside spike: {max_s:+.2f}")
    axes[1].set_title("Asymmetric RT - DA Spread Distribution (Right-Tail Cost Risk)")
    axes[1].set_xlabel("Real-Time minus Day-Ahead Spread (CNY/MWh)")
    axes[1].set_ylabel("Days")
    axes[1].legend(loc="upper right", frameon=True)
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "fig1_gd_spread_tail_risk.png"), dpi=170)
    plt.close(fig)

    # --- Figure 2: Strategy Mean vs CVaR-95 Comparison + Poster 02B Stress Panel ---
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.3), gridspec_kw={"width_ratios": [1.75, 1.0]})
    short_labels = [
        "S0\n100% DA",
        "S1a\nPlan A 80%",
        "S1b\nPlan B 50%",
        "B2\nMean-Only\n(α=0)",
        "S2\nBalanced\n(α=0.5)",
        "S2\nConserv.\n(α=0.75)",
        "S4\nOracle*",
    ]
    means = [base_summary[p]["mean_daily_cost"] / 1000.0 for p in POLICY_ORDER]
    p95s = [base_summary[p]["p95"] / 1000.0 for p in POLICY_ORDER]
    cvars = [base_summary[p]["cvar_95"] / 1000.0 for p in POLICY_ORDER]

    x = np.arange(len(POLICY_ORDER))
    w = 0.26
    axes[0].bar(x - w, means, w, label="Mean Cost", color="#2b8cbe")
    axes[0].bar(x, p95s, w, label="P95 Cost", color="#fd8d3c")
    axes[0].bar(x + w, cvars, w, label="CVaR-95 (Downside)", color="#e31a1c")
    axes[0].set_xticks(x, short_labels, fontsize=8.8)
    axes[0].set_ylabel("Daily Cost (Thousand CNY, 100 MWh)")
    axes[0].set_ylim(0, max(cvars) * 1.24)
    axes[0].set_title(
        f"Out-of-Sample Backtest (N={base_summary['n_evaluated']} days, vol=5%, rule_v0)"
    )
    axes[0].legend(loc="upper left", ncol=3, frameon=True, fontsize=8.5)

    poster = verify_poster_case_02b()
    px = np.arange(2)
    pw = 0.32
    base_vals = [poster["plan_a_base"] / 1000.0, poster["plan_b_base"] / 1000.0]
    stress_vals = [poster["plan_a_stress"] / 1000.0, poster["plan_b_stress"] / 1000.0]
    axes[1].bar(px - pw / 2, base_vals, pw, label="Base (RT=440)", color="#41b6c4")
    axes[1].bar(px + pw / 2, stress_vals, pw, label="Spike (RT=600)", color="#bd0026")
    axes[1].set_xticks(px, ["Plan A\n(80% DA)", "Plan B\n(50% DA)"])
    axes[1].set_ylabel("Total Cost (Thousand CNY)")
    axes[1].set_title("Poster 02B Stress Case (DA=420, 100 MWh)")
    axes[1].annotate(
        f"+{poster['plan_a_extra']:,.0f} CNY",
        xy=(0 + pw / 2, stress_vals[0]),
        xytext=(0 + pw / 2, stress_vals[0] + 1.4),
        ha="center",
        fontweight="bold",
        color="#bd0026",
    )
    axes[1].annotate(
        f"+{poster['plan_b_extra']:,.0f} CNY",
        xy=(1 + pw / 2, stress_vals[1]),
        xytext=(1 + pw / 2, stress_vals[1] + 1.4),
        ha="center",
        fontweight="bold",
        color="#bd0026",
    )
    axes[1].set_ylim(0, max(stress_vals) * 1.18)
    axes[1].legend(loc="lower right", frameon=True)
    fig.suptitle(
        "Simulated Result, Not Measured Savings (*Oracle is non-implementable hindsight bound)",
        fontsize=9.5,
        color="#555555",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(output_dir, "fig2_strategy_cost_downside_comparison.png"), dpi=170)
    plt.close(fig)

    # --- Figure 3: Out-of-Sample Predictive Envelope & Calibration ---
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.0), gridspec_kw={"width_ratios": [1.65, 1.0]})
    recent = base_out.tail(180).copy()
    dates = pd.to_datetime(recent["market_date"])
    axes[0].fill_between(
        dates,
        recent["pred_p50"] / 1000.0,
        recent["pred_p95"] / 1000.0,
        color="#fdae6b",
        alpha=0.35,
        label="Predicted P50–P95 Band",
    )
    axes[0].plot(dates, recent["pred_p90"] / 1000.0, color="#e6550d", ls="--", lw=1.1, label="Predicted P90")
    axes[0].plot(dates, recent["pred_p95"] / 1000.0, color="#a63603", lw=1.2, label="Predicted P95")
    axes[0].plot(dates, recent["S2_RiskAware_Balanced"] / 1000.0, color="#1f78b4", lw=1.3, label="Realized Cost")
    axes[0].set_title("Recent 180-Day Out-of-Sample Envelope (S2 Balanced)")
    axes[0].set_ylabel("Daily Cost (Thousand CNY)")
    axes[0].tick_params(axis="x", rotation=25)
    axes[0].legend(loc="upper left", frameon=True, fontsize=8.5)

    cal = base_summary["calibration"]
    qs = [0.5, 0.9, 0.95]
    nom = [q * 100.0 for q in qs]
    emp = [cal[f"coverage_{q}"] * 100.0 for q in qs]
    pins = [cal[f"pinball_{q}"] for q in qs]

    cx = np.arange(len(qs))
    cw = 0.34
    axes[1].bar(cx - cw / 2, nom, cw, label="Nominal Target (%)", color="#9ecae1")
    axes[1].bar(cx + cw / 2, emp, cw, label="Empirical Coverage (%)", color="#3182bd")
    for idx_q, (e_val, p_val) in enumerate(zip(emp, pins)):
        axes[1].text(
            idx_q + cw / 2,
            e_val + 1.8,
            f"{e_val:.1f}%\n(PL={p_val:,.0f})",
            ha="center",
            fontsize=8.5,
        )
    axes[1].set_xticks(cx, ["P50", "P90", "P95"])
    axes[1].set_ylim(0, 114)
    axes[1].set_ylabel("Coverage (%)")
    axes[1].set_title(f"Full-Sample Calibration (N={base_summary['n_evaluated']} days)")
    axes[1].legend(loc="lower right", frameon=True, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "fig3_calibration_pinball.png"), dpi=170)
    plt.close(fig)

    # --- Figure 4: Benchmark Ablation (B2 Mean-Only Frontier + B4 Gaussian vs Empirical) ---
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.1), gridspec_kw={"width_ratios": [1.15, 1.15]})

    # Left panel: Pure-energy Mean Cost vs CVaR-95 trade-off (lower-left is better)
    scatter_policies = [
        ("S2_MeanOnly_Greedy", "B2: Mean-Only (α=0)", "#d95f02", "X", 115, (12, -0.08), "left"),
        ("S1b_PlanB_50", "Plan B (50% DA)", "#e41a1c", "s", 85, (10, 0.05), "left"),
        ("S1a_PlanA_80", "Plan A (80% DA)", "#984ea3", "^", 85, (10, 0.08), "left"),
        ("S0_All_DA", "S0 (100% DA)", "#4daf4a", "D", 80, (10, -0.05), "left"),
        ("S2_RiskAware_Conservative", "Ours: Conserv. (α=0.75)", "#377eb8", "o", 105, (-10, -0.58), "right"),
        ("S2_RiskAware_Balanced", "Ours: Balanced (α=0.50)", "#08519c", "*", 180, (-12, 0.25), "right"),
    ]
    for key, lbl, color, marker, sz, (dx_off, dy_off), ha in scatter_policies:
        mx = pure_summary[key]["mean_daily_cost"]
        cy = pure_summary[key]["cvar_95"] / 1000.0
        axes[0].scatter([mx], [cy], color=color, marker=marker, s=sz, zorder=4)
        axes[0].annotate(
            lbl,
            (mx, cy),
            xytext=(mx + dx_off, cy + dy_off),
            fontsize=8.3,
            color=color,
            fontweight="bold" if "Ours" in lbl or "Mean-Only" in lbl else "normal",
            ha=ha,
            va="center",
        )
    axes[0].set_title("Pure-Energy Trade-off: Mean Cost vs CVaR-95 (Lower-Left Better)")
    axes[0].set_xlabel("Mean Daily Cost (CNY/day, 100 MWh)")
    axes[0].set_ylabel("CVaR-95 Tail Cost (Thousand CNY/day)")
    xs_all = [pure_summary[k]["mean_daily_cost"] for k, *_ in scatter_policies]
    ys_all = [pure_summary[k]["cvar_95"] / 1000.0 for k, *_ in scatter_policies]
    axes[0].set_xlim(min(xs_all) - 45, max(xs_all) + 125)
    axes[0].set_ylim(min(ys_all) - 1.2, max(ys_all) + 1.3)

    # Right panel: Distribution Benchmark on Plan B (50% DA, exposed to RT right-skew)
    dist_b = base_summary["distribution_benchmarks"]["on_S1b_PlanB_50"]
    models = ["Point_Constant", "Gaussian_Normal", "Empirical_Joint_Ours"]
    model_labels = ["Point Constant\n(No Dist.)", "Gaussian Normal\n(Symmetric)", "Empirical Joint\n(Ours)"]
    pl90 = [dist_b[m]["pinball_0.9"] for m in models]
    pl95 = [dist_b[m]["pinball_0.95"] for m in models]
    cov95 = [dist_b[m]["coverage_0.95"] * 100.0 for m in models]

    dx = np.arange(len(models))
    dw = 0.34
    axes[1].bar(dx - dw / 2 - 0.02, pl90, dw, label="P90 Pinball Loss (↓ better)", color="#74a9cf")
    axes[1].bar(dx + dw / 2 + 0.02, pl95, dw, label="P95 Pinball Loss (↓ better)", color="#0570b0")
    for idx_m, (v90, v95, c95) in enumerate(zip(pl90, pl95, cov95)):
        axes[1].text(idx_m - dw / 2 - 0.02, v90 + 45, f"{v90:,.0f}", ha="center", fontsize=8.3)
        axes[1].text(
            idx_m + dw / 2 + 0.02,
            v95 + 45,
            f"{v95:,.0f}\nCov95={c95:.1f}%",
            ha="center",
            fontsize=7.9,
            fontweight="bold" if idx_m == 2 else "normal",
        )
    axes[1].set_xticks(dx, model_labels, fontsize=9)
    axes[1].set_ylim(0, max(pl90 + pl95) * 1.28)
    axes[1].set_ylabel("Out-of-Sample Pinball Loss (CNY/day)")
    axes[1].set_title("Tail Risk Accuracy on Exposed Plan B (50% DA, N=837)")
    axes[1].legend(loc="upper right", frameon=True, fontsize=8.5)

    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "fig4_benchmark_ablation.png"), dpi=170)
    plt.close(fig)


def run_backtest(
    warmup: int = 180,
    output_dir: Optional[str] = None,
    seed: int = 42,
) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Run strict causal rolling backtest (base rule_v0 + pure-energy sensitivity)."""
    resolved_out = output_dir or os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "outputs")
    )
    os.makedirs(resolved_out, exist_ok=True)
    df = load_data(cache_path=os.path.join(resolved_out, "gd_daily_prices_clean.csv"), export_csv=True)

    base_out, base_warm, base_miss = _run_scenario(
        df=df, warmup=warmup, demand_mwh=100.0, vol=0.05, tol=0.03, pen=50.0, seed=seed
    )
    base_summary = _summarize_scenario(base_out, base_warm, base_miss)

    pure_out, pure_warm, pure_miss = _run_scenario(
        df=df, warmup=warmup, demand_mwh=100.0, vol=0.0, tol=0.0, pen=0.0, seed=seed
    )
    pure_summary = _summarize_scenario(pure_out, pure_warm, pure_miss)

    full_summary: Dict[str, Any] = {
        "meta": {
            "rule_version": RULE_VERSION,
            "is_simulated": True,
            "warmup_days": warmup,
            "base_scenario": {"demand_mwh": 100.0, "vol": 0.05, "tol": 0.03, "penalty_rate": 50.0},
            "pure_energy_scenario": {"demand_mwh": 100.0, "vol": 0.0, "tol": 0.0, "penalty_rate": 0.0},
            "total_dataset_rows": int(len(df)),
            "total_missing_rt_rows": int(df["realtime_avg"].isna().sum()),
        },
        **base_summary,
        "pure_energy_sensitivity": pure_summary,
    }

    base_out.to_csv(os.path.join(resolved_out, "backtest_daily_results.csv"), index=False)

    csv_rows = []
    for scenario_name, block in [("base_rule_v0", base_summary), ("pure_energy", pure_summary)]:
        for policy in POLICY_ORDER:
            csv_rows.append({"scenario": scenario_name, "policy": policy, **block[policy]})
    pd.DataFrame(csv_rows).to_csv(os.path.join(resolved_out, "backtest_summary.csv"), index=False)

    with open(os.path.join(resolved_out, "backtest_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(full_summary, fh, indent=2, ensure_ascii=False)

    _generate_figures(base_out, base_summary, pure_summary, df, resolved_out)
    return full_summary, base_out
