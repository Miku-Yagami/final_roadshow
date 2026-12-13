"""Read-only MCP adapter for the purchasing desk's current calculation path.

Run with the project virtual environment. Each tool uses Longhua's available
day-ahead forecast, the dated RT-DA spread forecast, and Jiaang's cost engine.
No tool places an electricity order.
"""

import json
import sys
from functools import lru_cache

import pandas as pd
import news_service

from online_demo import PROJECT, calculate_run, load_forecasts, load_longhua_market_data
from spread_forecast import predict_spread
from gd_cost_downside.schemas import ForecastSignal
from gd_cost_downside.service import evaluate_procurement


@lru_cache(maxsize=1)
def _context():
    dates, forecasts, published = load_forecasts()
    market = load_longhua_market_data(str(PROJECT / "forecasting_module"))
    return dates, forecasts, published, market


def _select_origin(origin_date=None):
    dates, forecasts, published, market = _context()
    origin = origin_date or published
    if origin not in forecasts:
        raise ValueError("Choose an available decision date")
    return origin, forecasts, market


def _run(origin_date=None, demand_mwh=100.0, risk_preference="balanced",
         penalty_rate_cny_per_mwh=0.0):
    origin, forecasts, market = _select_origin(origin_date)
    return calculate_run(origin, float(demand_mwh), risk_preference,
                         float(penalty_rate_cny_per_mwh), forecasts, market)


def _filter_days(run, target_date):
    days = [day for day in run["daily_schedule"]
            if not target_date or day["target_date"] == target_date]
    if not days:
        raise ValueError("The target date is not in this seven-day forecast")
    return days


def get_price_forecast(arguments):
    run = _run(arguments.get("origin_date"))
    days = _filter_days(run, arguments.get("target_date"))
    return {
        "origin_date": run["origin_date"],
        "cutoff_time": run["cutoff_time"],
        "data_update_date": run["meta"]["data_update_date"],
        "unit": "CNY/MWh",
        "forecast": [{
            "target_date": day["target_date"],
            "horizon": day["horizon"],
            "da_point": day["pred_da_p50"],
            "da_lower80": day["pred_da_p10"],
            "da_upper80": day["pred_da_p90"],
            "rt_point": day["pred_rt_p50"],
            "rt_minus_da_point": day["pred_spread"],
            "da_model_version": run["meta"]["upstream_model"],
            "spread_model_version": run["meta"]["spread_model"],
        } for day in days],
    }


def get_purchase_plan(arguments):
    allowed = {"origin_date", "target_date", "demand_mwh", "risk_preference",
               "penalty_rate_cny_per_mwh"}
    extra = set(arguments) - allowed
    if extra:
        raise ValueError("Unknown input field(s): " + ", ".join(sorted(extra)))
    run = _run(arguments.get("origin_date"), arguments.get("demand_mwh", 100),
               arguments.get("risk_preference", "balanced"),
               arguments.get("penalty_rate_cny_per_mwh", 0))
    run["daily_schedule"] = _filter_days(run, arguments.get("target_date"))
    return run


def evaluate_procurement_scenario(arguments):
    allowed = {"origin_date", "target_date", "demand_mwh", "demand_volatility_pct",
               "risk_preference", "risk_aversion_lambda", "compare_ratios",
               "tolerance_band_pct", "penalty_rate_cny_per_mwh", "stress_rt_price",
               "n_simulations", "seed"}
    extra = set(arguments) - allowed
    if extra:
        raise ValueError("Unknown input field(s): " + ", ".join(sorted(extra)))
    origin, forecasts, market = _select_origin(arguments.get("origin_date"))
    rows = forecasts[origin]
    target = arguments.get("target_date") or rows[0]["target"]
    row = next((item for item in rows if item["target"] == target), None)
    if row is None:
        raise ValueError("The target date is not in this seven-day forecast")
    history = market.loc[market["market_date"] <= pd.Timestamp(row["last_rt_date"])].copy()
    spread = predict_spread(history, target)
    cutoff = row["cutoff"]
    if not cutoff.endswith("+08:00"):
        cutoff += "+08:00"
    quality = (row["quality_status"] if row.get("published") else
               ("ok" if row["source_status"] in ("approved", "public-source") else row["source_status"]))
    signal = ForecastSignal(
        target_date=target,
        cutoff_time=cutoff,
        pred_da_price=float(row["point"]),
        pred_spread=spread["pred_spread_cny_mwh"],
        pred_da_quantiles={"p10": float(row["lower"]), "p50": float(row["point"]),
                           "p90": float(row["upper"])},
        model_version="gd-da-week-v1+rolling-weekday-median-v1",
        signal_source="forecasting_module plus trading_demo/spread_forecast.py",
        quality_status=quality,
    )
    request = {key: value for key, value in arguments.items() if key in allowed and key != "origin_date"}
    request.setdefault("demand_mwh", 100.0)
    request.setdefault("demand_volatility_pct", 0.05)
    request.setdefault("risk_preference", "balanced")
    request.setdefault("compare_ratios", [])
    request.setdefault("tolerance_band_pct", 0.03)
    request.setdefault("penalty_rate_cny_per_mwh", 0.0)
    request.setdefault("n_simulations", 2000)
    request.setdefault("seed", (41 if row.get("published") else 42) + int(row["h"]))
    request["target_date"] = target
    request["forecast_signal"] = signal.to_dict()
    result = evaluate_procurement(request, df=history).to_dict()
    result["integration"] = {
        "origin_date": origin,
        "da_forecast_used": True,
        "spread_forecast_used": True,
        "forecast_cutoff": cutoff,
        "calculation": "on_request",
        "order_execution": False,
    }
    return result


TOOLS = [
    {"name": "get_news_factors", "description": "Read dated semantic factors and their source evidence.",
     "inputSchema": {"type": "object", "properties": {"target_date": {"type": "string", "default": "2025-08-08"}}, "additionalProperties": False}},
    {"name": "get_volatility_replay", "description": "Read paired frozen volatility forecasts, optionally revealing the observed outcome.",
     "inputSchema": {"type": "object", "properties": {
         "target_date": {"type": "string", "default": "2026-09-17"},
         "station": {"type": "string", "default": "东莞则徐站"},
         "model": {"type": "string", "default": "har_weather"},
         "reveal": {"type": "boolean", "default": False}}, "additionalProperties": False}},
    {"name": "get_price_forecast", "description": "Read day-ahead and real-time price forecasts up to the data update.",
     "inputSchema": {"type": "object", "properties": {
         "origin_date": {"type": "string", "description": "Optional available decision date."},
         "target_date": {"type": "string", "description": "Optional delivery date."}},
         "additionalProperties": False}},
    {"name": "get_purchase_plan", "description": "Calculate the recommended purchase using the same inputs as the web page.",
     "inputSchema": {"type": "object", "properties": {
         "origin_date": {"type": "string", "description": "Optional available decision date."},
         "target_date": {"type": "string", "description": "Optional delivery date."},
         "demand_mwh": {"type": "number", "exclusiveMinimum": 0, "default": 100},
         "risk_preference": {"type": "string", "enum": ["conservative", "balanced", "aggressive"], "default": "balanced"},
         "penalty_rate_cny_per_mwh": {"type": "number", "minimum": 0, "default": 0}},
         "additionalProperties": False}},
    {"name": "evaluate_procurement", "description": "Calculate a read-only cost scenario using both price forecasts.",
     "inputSchema": {"type": "object", "properties": {
         "origin_date": {"type": "string", "description": "Optional available decision date."},
         "target_date": {"type": "string", "description": "Optional delivery date."},
         "demand_mwh": {"type": "number", "exclusiveMinimum": 0, "default": 100},
         "demand_volatility_pct": {"type": "number", "minimum": 0, "default": 0.05},
         "risk_preference": {"type": "string", "enum": ["conservative", "balanced", "aggressive"], "default": "balanced"},
         "risk_aversion_lambda": {"type": "number", "minimum": 0, "maximum": 1},
         "compare_ratios": {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1}},
         "tolerance_band_pct": {"type": "number", "minimum": 0, "default": 0.03},
         "penalty_rate_cny_per_mwh": {"type": "number", "minimum": 0, "default": 0},
         "stress_rt_price": {"type": "number", "minimum": 0},
         "n_simulations": {"type": "integer", "minimum": 50, "default": 2000},
         "seed": {"type": "integer", "default": 42}}, "additionalProperties": False}},
]


def handle(message):
    method = message.get("method")
    if method == "initialize":
        return {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}},
                "serverInfo": {"name": "guangdong-purchasing", "version": "2.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            raise ValueError("arguments must be an object")
        if name == 'get_news_factors':
            payload = news_service.factors(args.get('target_date', '2025-08-08'))
        elif name == 'get_volatility_replay':
            payload = news_service.replay(args.get('target_date', '2026-09-17'),
                                          args.get('station', '东莞则徐站'),
                                          args.get('model', 'har_weather'), args.get('reveal', False))
        elif name == "get_price_forecast":
            payload = get_price_forecast(args)
        elif name == "get_purchase_plan":
            payload = get_purchase_plan(args)
        elif name == "evaluate_procurement":
            payload = evaluate_procurement_scenario(args)
        else:
            raise ValueError("Unknown tool: " + str(name))
        return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, default=str)}],
                "isError": False}
    raise ValueError("Unknown method: " + str(method))


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
            if "id" not in message:
                continue
            response = {"jsonrpc": "2.0", "id": message["id"], "result": handle(message)}
        except Exception as exc:
            response = {"jsonrpc": "2.0", "id": message.get("id") if "message" in locals() else None,
                        "error": {"code": -32602, "message": str(exc)}}
        sys.stdout.write(json.dumps(response, ensure_ascii=False, default=str) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
