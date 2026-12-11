"""CLI entry point for poster verification, demo, single evaluation, and backtest."""

from __future__ import annotations

import argparse
import json
import os
from typing import Optional, Sequence

from .backtest import run_backtest
from .cost_engine import verify_poster_case_02b
from .longhua_adapter import evaluate_weekly_procurement, run_longhua_integration_backtest
from .schemas import ForecastSignal, ProcurementRequest
from .service import evaluate_procurement, export_mcp_tool_schema


def _write_json(path: str, payload: object) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Guangdong Electricity Procurement Cost & Downside Risk CLI"
    )
    parser.add_argument(
        "--mode",
        choices=[
            "poster-check",
            "demo",
            "evaluate",
            "backtest",
            "longhua-backtest",
            "weekly-plan",
        ],
        default="demo",
    )
    parser.add_argument("--week", choices=["next_week", "project_week"], default="next_week")
    parser.add_argument("--target-date", type=str, default=None)
    parser.add_argument("--demand", type=float, default=100.0)
    parser.add_argument("--vol", type=float, default=0.05)
    parser.add_argument(
        "--risk",
        choices=["conservative", "balanced", "aggressive"],
        default="balanced",
    )
    parser.add_argument("--tol", type=float, default=0.03)
    parser.add_argument("--penalty", type=float, default=50.0)
    parser.add_argument("--stress-rt", type=float, default=None)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--json", action="store_true", help="Print compact/clean JSON output")
    args = parser.parse_args(argv)

    out_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "outputs"))
    os.makedirs(out_dir, exist_ok=True)

    if args.mode == "poster-check":
        result = verify_poster_case_02b()
    elif args.mode == "backtest":
        result, _ = run_backtest(output_dir=out_dir, seed=args.seed)
    elif args.mode == "longhua-backtest":
        result, _ = run_longhua_integration_backtest(
            output_dir=out_dir,
            demand_mwh=args.demand,
            vol=args.vol,
            tol=args.tol,
            pen=args.penalty,
            seed=args.seed,
        )
    elif args.mode == "weekly-plan":
        result = evaluate_weekly_procurement(
            demand_mwh_per_day=args.demand,
            demand_volatility_pct=args.vol,
            risk_preference=args.risk,
            tolerance_band_pct=args.tol,
            penalty_rate_cny_per_mwh=args.penalty,
            stress_rt_price=args.stress_rt,
            which=args.week,
            seed=args.seed,
            output_dir=out_dir,
        )
    elif args.mode == "demo":
        req = ProcurementRequest(
            target_date=args.target_date,
            demand_mwh=args.demand,
            demand_volatility_pct=args.vol,
            risk_preference=args.risk,
            tolerance_band_pct=args.tol,
            penalty_rate_cny_per_mwh=args.penalty,
            stress_rt_price=args.stress_rt,
            seed=args.seed,
        )
        result = evaluate_procurement(req).to_dict()
        _write_json(os.path.join(out_dir, "sample_api_request.json"), req.to_dict())
        _write_json(os.path.join(out_dir, "sample_api_response.json"), result)
        _write_json(os.path.join(out_dir, "mcp_tool_schema.json"), export_mcp_tool_schema())

        sample_longhua = ForecastSignal(
            target_date="2026-10-18",
            cutoff_time="2026-10-17T22:00:00+08:00",
            pred_da_price=420.0,
            pred_rt_price=445.0,
            pred_spread=25.0,
            pred_da_quantiles={"p10": 370.0, "p50": 420.0, "p90": 485.0},
            pred_rt_quantiles={"p10": 360.0, "p50": 445.0, "p90": 590.0},
            model_version="longhua-price-v1-template",
            signal_source="external_longhua_forecast",
            quality_status="ok",
        )
        _write_json(
            os.path.join(out_dir, "sample_longhua_signal.json"),
            sample_longhua.to_dict(),
        )
    else:  # evaluate
        req = ProcurementRequest(
            target_date=args.target_date,
            demand_mwh=args.demand,
            demand_volatility_pct=args.vol,
            risk_preference=args.risk,
            tolerance_band_pct=args.tol,
            penalty_rate_cny_per_mwh=args.penalty,
            stress_rt_price=args.stress_rt,
            seed=args.seed,
        )
        result = evaluate_procurement(req).to_dict()

    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
