"""Serve published and evaluated seven-day forecasts with on-request cost plans.

Longhua's latest published week is shown by default. Earlier evaluation dates
are available for comparison. Jiaang's cost engine runs on each browser request.
No realised target prices enter a purchase calculation.
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import news_service


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
LUTAO_DATA = next((PROJECT / "final").glob("Lutao*/Data"), None)
FORECASTS = PROJECT / "forecasting_module" / "results" / "backtest.csv"
PUBLISHED = PROJECT / "forecasting_module" / "results" / "next_week.csv"
sys.path.insert(0, str(PROJECT / "cost_downside_module"))

from gd_cost_downside.longhua_adapter import load_longhua_market_data  # noqa: E402
from gd_cost_downside.schemas import ForecastSignal, ProcurementRequest  # noqa: E402
from gd_cost_downside.service import evaluate_procurement  # noqa: E402
from spread_forecast import MODEL_VERSION as SPREAD_MODEL_VERSION  # noqa: E402
from spread_forecast import predict_spread  # noqa: E402


def load_forecasts():
    by_origin = defaultdict(list)
    with FORECASTS.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["split"] in ("test", "extension"):
                by_origin[row["origin"]].append(row)
    origins = sorted(by_origin)
    if not origins:
        raise ValueError("The forecast output has no evaluation decision dates")
    for origin in origins:
        rows = sorted(by_origin[origin], key=lambda value: int(value["h"]))
        if [int(row["h"]) for row in rows] != list(range(1, 8)):
            raise ValueError("Incomplete seven-day forecast for " + origin)
        by_origin[origin] = rows
    with PUBLISHED.open(encoding="utf-8-sig", newline="") as handle:
        published = list(csv.DictReader(handle))
    if [int(row["horizon"]) for row in published] != list(range(1, 8)):
        raise ValueError("The published week must contain seven ordered forecasts")
    published_origin = published[0]["cutoff_time"][:10]
    if any(row["cutoff_time"][:10] != published_origin for row in published):
        raise ValueError("Published forecasts have inconsistent cutoffs")
    if published_origin in by_origin:
        raise ValueError("Published week duplicates an evaluation decision date")
    by_origin[published_origin] = [{
        "origin": published_origin,
        "cutoff": row["cutoff_time"],
        "target": row["target_date"],
        "h": row["horizon"],
        "point": row["da_point"],
        "lower": row["da_lower80"],
        "upper": row["da_upper80"],
        "last_rt_date": row["last_rt_date"],
        "last_date": row["last_date"],
        "source_status": row["source_status"],
        "factor_date": row["factor_date"],
        "module_run": row["module_run"],
        "quality_status": row["quality_status"],
        "published": True,
    } for row in published]
    return sorted(origins + [published_origin]), by_origin, published_origin


def calculate_run(origin, demand_mwh, risk_preference, penalty_rate, forecasts, market):
    rows = forecasts[origin]
    cutoff = rows[0]["cutoff"]
    if not cutoff.endswith("+08:00"):
        cutoff += "+08:00"
    is_published = rows[0].get("published", False)
    daily = []
    for row in rows:
        history = market.loc[
            market["market_date"] <= pd.Timestamp(row["last_rt_date"])
        ].copy()
        spread_forecast = predict_spread(history, row["target"])
        signal = ForecastSignal(
            target_date=row["target"],
            cutoff_time=cutoff,
            pred_da_price=float(row["point"]),
            pred_spread=spread_forecast["pred_spread_cny_mwh"],
            pred_da_quantiles={
                "p10": float(row["lower"]),
                "p50": float(row["point"]),
                "p90": float(row["upper"]),
            },
            model_version="gd-da-week-v1",
            signal_source=(
                "forecasting_module/results/next_week.csv"
                if is_published else "forecasting_module/results/backtest.csv"
            ),
            quality_status=(
                row["quality_status"] if is_published else
                ("ok" if row["source_status"] in ("approved", "public-source") else row["source_status"])
            ),
        )
        request = ProcurementRequest(
            target_date=row["target"],
            demand_mwh=demand_mwh,
            demand_volatility_pct=0.05,
            risk_preference=risk_preference,
            compare_ratios=[],
            penalty_rate_cny_per_mwh=penalty_rate,
            forecast_signal=signal,
            n_simulations=2000,
            seed=(41 if is_published else 42) + int(row["h"]),
        )
        result = evaluate_procurement(request, df=history).to_dict()
        recommended = result["recommended_plan"]
        factor_age = None
        if row["factor_date"]:
            factor_age = (date.fromisoformat(origin) - date.fromisoformat(row["factor_date"])).days
        daily.append({
            "horizon": int(row["h"]),
            "target_date": row["target"],
            "cutoff_time": cutoff,
            "pred_da_p10": float(row["lower"]),
            "pred_da_p50": float(row["point"]),
            "pred_da_p90": float(row["upper"]),
            "pred_rt_p50": max(0.0, float(row["point"]) + spread_forecast["pred_spread_cny_mwh"]),
            "pred_spread": spread_forecast["pred_spread_cny_mwh"],
            "recommended_da_ratio": result["recommended_da_ratio"],
            "recommended_expected_cost": recommended["total_cost_expected"],
            "recommended_p95_cost": recommended["p95_cost"],
            "recommended_cvar_95": recommended["cvar_95"],
            "quality_status": (
                "cutoff_applied"
                if result["data_quality_warnings"] == ["target_date_not_in_historical_dataset"]
                else result["quality_status"]
            ),
            "data_quality_warnings": result["data_quality_warnings"],
            "upstream_meta": {
                "factor_age_days": factor_age,
                "semantic_status": "title_proxy_only",
                "source_status": row["source_status"],
                "module_run": row.get("module_run", "gd-da-week-v1-" + origin),
                "spread_model": spread_forecast["model_version"],
                "spread_last_date": spread_forecast["last_spread_date"],
                "spread_observations": spread_forecast["sample_count"],
            },
        })
    return {
        "run_kind": "published_week" if is_published else "evaluation_date",
        "origin_date": origin,
        "date_range": daily[0]["target_date"] + " to " + daily[-1]["target_date"],
        "cutoff_time": cutoff,
        "demand_mwh_per_day": demand_mwh,
        "risk_preference": risk_preference,
        "penalty_rate_cny_per_mwh": penalty_rate,
        "daily_schedule": daily,
        "meta": {
            "upstream_model": "gd-da-week-v1",
            "forecast_source": "published_week_output" if is_published else "evaluated_model_output",
            "spread_model": SPREAD_MODEL_VERSION,
            "cost_calculation": "on_request",
            "data_update_date": rows[0].get("last_date", ""),
            "rule_version": "rule_v0_unverified_assumption",
            "is_simulated": True,
        },
    }


def page_html():
    template = (HERE / "poster_demo_template.html").read_text(encoding="utf-8")
    start = template.split('<script type="application/json" id="embedded">', 1)[0]
    start = start.replace(
        '<button class="tab" data-page="mcp">MCP interface</button>',
        '<button class="tab" data-page="mcp">MCP interface</button>'
        '<button class="tab" data-page="factors">Upstream factors</button>'
        '<button id="lang-switch" class="lang-switch" type="button" aria-label="Switch language">中文</button>',
    )
    factor_page = '''<section id="factors" class="page">
    <div class="top"><div><span class="eyebrow">Team research outputs</span>
    <h1>Factors for this forecast</h1><div class="factor-date" id="factor-date">Loading decision date…</div></div></div>
    <section class="panel active-inputs"><h2>Inputs used for this decision</h2><div class="factor-tags" id="active-inputs"></div></section>
    <div class="factor-grid">
      <section class="panel factor-card"><h2>Ziwei Xu · commodity prices</h2>
        <div class="factor-number">21 <span>commodities</span></div>
        <div class="factor-number">1 <span>IPCA factor selected</span></div>
        <h3>High-exposure commodities</h3>
        <div class="factor-tags"><b>Crude oil</b><b>Nickel</b><b>Ferrosilicon</b><b>Fuel oil</b><b>Zinc</b><b>Silicomanganese</b></div>
        <div class="factor-status" id="ziwei-status"></div>
      </section>
      <section class="panel factor-card"><h2>Jun Zhang · news factors</h2>
        <div class="factor-number">7 <span>news channels</span></div>
        <div class="factor-tags"><b>Price signal</b><b>Electricity demand</b><b>Supply</b><b>Policy uncertainty</b><b>Disruption</b><b>Expectation gap</b><b>Buyer intention</b></div>
        <div class="factor-status" id="jun-status"></div>
      </section>
      <section class="panel factor-card"><h2>Lutao Yan · information screening</h2>
        <div class="factor-number">25 <span>candidate commodities</span></div>
        <h3>Selected for this decision date</h3>
        <div class="factor-list" id="selected-domains"></div>
        <div class="factor-status" id="lutao-status"></div>
      </section>
    </div></section>'''
    start = start.replace('</main></div>', factor_page + '</main></div>')
    start = start.replace(
        'Price outlook, cost comparison and downside in one place.',
        'Day-ahead and real-time forecasts, one purchase decision.',
    )
    start = start.replace(
        '<div class="days" id="days"></div>',
        '<div class="online-controls"><label for="demand">Forecast demand (MWh/day)</label>'
        '<input id="demand" type="number" min="1" max="10000" step="1" value="100">'
        '<label for="risk">Risk preference</label><select id="risk">'
        '<option value="balanced">Balanced</option><option value="conservative">Conservative</option>'
        '<option value="aggressive">Aggressive</option></select>'
        '<label for="penalty">Deviation charge (¥/MWh)</label>'
        '<input id="penalty" type="number" min="0" max="500" step="1" value="0">'
        '<button id="update-analysis" type="button">Update analysis</button>'
        '<span id="load-status" role="status"></span></div><div class="days" id="days"></div>',
    )
    start = start.replace(
        '<div class="metric teal"><label>Recommended ahead</label>',
        '<div class="metric"><label>Real-time forecast</label><strong id="rt-price"></strong></div>'
        '<div class="metric teal"><label>Recommended ahead</label>',
    )
    start = start.replace(
        'These figures were calculated by the cost module for the selected forecast.',
        'Recommended advance purchase for the selected forecast.',
    )
    start = start.replace(
        '<p class="sub">Select a plan. Recommended advance purchase for the selected forecast.</p>',
        '',
    )
    start = start.replace(
        '<p class="sub">The shaded range is the forecast 80% interval. Select a day to inspect its cost plans.</p>',
        '',
    )
    start = start.replace(
        '<span><i class="dot"></i>Point forecast</span>',
        '<span><i class="dot"></i>Day-ahead</span><span><i class="dot" style="background:#068b9a"></i>Real-time</span>',
    )
    start = start.replace(
        'Saved forecast and matched plan · Day 1 is the first horizon after the selected decision date. No transaction is submitted.',
        'Price forecasts come from the published or evaluated model output; the cost engine recalculates on request. No order is submitted.',
    )
    start = start.replace('</style>', '.online-controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 20px;font-size:17px}'
        '.online-controls label{font-weight:700}.online-controls input,.online-controls select{border:1px solid var(--line);border-radius:5px;padding:9px;font:inherit;color:var(--navy);background:white}'
        '.online-controls input{width:105px}.online-controls button{background:var(--navy);color:white;border:0;border-radius:5px;padding:10px 15px}'
        '#load-status{color:var(--muted);font-size:18px}.summary{grid-template-columns:repeat(4,1fr)}'
        '.metric label{font-size:18px}.metric strong{font-size:28px}.metric small{font-size:18px}'
        '.originbar span,.sub,.legend,.callout,.compare,.plan span,.top p,.tab,.online-controls{font-size:18px}'
        '.eyebrow,.stamp,.codehead,.tool span,.mcpmeta,.note,.footer,pre{font-size:18px}'
        '.plans{grid-template-columns:1fr}.plan b{font-size:20px}.plan strong{font-size:32px}'
        '#desk .quality,#desk .note,#desk .source,#desk .footer,.sidefoot{display:none}'
         '.top p,.originbar span,.stamp,.callout,.plan span,#mcp .sub,#mcp .tool span,#mcp .note,#mcp .footer,#mcp .mcpmeta{display:none}'
         '.content{margin:0 auto}.metric label,.legend,.compare span{color:var(--navy)}'
         '.factor-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}'
         '.factor-card h2{font-size:24px;min-height:58px}.factor-card h3{font-size:20px;margin:22px 0 12px}'
         '.factor-number{font-size:40px;font-weight:800;color:var(--navy);margin:14px 0}'
         '.factor-number span{font-size:19px;font-weight:600}.factor-tags{display:flex;flex-wrap:wrap;gap:10px}'
         '.factor-tags b{font-size:18px;background:#e8f5f4;color:var(--navy);padding:10px 13px;border-radius:5px}'
         '.factor-status{font-size:19px;font-weight:700;color:var(--navy);border-top:2px solid var(--line);margin-top:25px;padding-top:18px;line-height:1.4}'
         '.factor-date{font-size:21px;font-weight:700;color:var(--navy);margin-top:10px}'
         '.active-inputs{margin-bottom:18px}.active-inputs h2{margin-bottom:15px}'
         '.factor-list{display:grid;gap:10px}.factor-item{background:#e8f5f4;padding:10px 13px;border-radius:5px}'
         '.factor-item b{display:block;font-size:20px}.factor-item span{font-size:18px;color:var(--navy)}'
         '.lang-switch{border:1px solid #80c8dd;background:transparent;color:white;padding:11px 15px;border-radius:5px;text-align:left;font-size:18px;font-weight:700}'
         '@media(max-width:1100px){.factor-grid{grid-template-columns:1fr}}'
        '@media(max-width:1100px){.summary{grid-template-columns:repeat(2,1fr)}}'
        '@media(max-width:700px){.summary{grid-template-columns:1fr}}'
        '</style>')
    return (start + '<script src="/online_ui.js"></script></body></html>').encode("utf-8")


def create_dispatch():
    origins, forecasts, published_origin = load_forecasts()
    with (PROJECT / "forecasting_module" / "results" / "study_corrected.json").open(encoding="utf-8") as handle:
        forecast_study = json.load(handle)
    market = load_longhua_market_data(str(PROJECT / "forecasting_module"))
    factor_path = next(PROJECT.rglob("numerical_factors_for_downstream.csv"))
    with factor_path.open(encoding="utf-8-sig", newline="") as handle:
        numeric_factors = {row["factor_date"]: row for row in csv.DictReader(handle)}
    screening_path = PROJECT / "information_screening_module" / "outputs" / "screening_handoff.jsonl"
    with screening_path.open(encoding="utf-8") as handle:
        screening = {row["origin_date"]: row for row in map(json.loads, handle)}
    ranking = defaultdict(list)
    with (screening_path.parent / "ranking_audit.csv").open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            ranking[row["origin_date"]].append({
                "code": row["commodity_id"], "name": row["name"], "sector": row["sector"],
                "rank": int(float(row["rank"])) if row["rank"] else None,
                "score": float(row["score"]) if row["score"] else None,
                "eligible": row["eligible"] == "True", "selected": row["selected"] == "True",
                "reason": row["reason"],
            })
    with (screening_path.parent / "extension_evidence.jsonl").open(encoding="utf8") as f:
        source_index = {r["evidence_id"]: r for r in map(json.loads, f)}

    quote_series = defaultdict(list)
    with (screening_path.parent / "quote_history.csv").open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            quote_series[row["commodity_id"]].append(row)
    for series in quote_series.values():
        series.sort(key=lambda row: row["trade_date"])

    def selected_with_history(row):
        selected = []
        for candidate in row["candidates"]:
            if not candidate.get("selected"):
                continue
            window = [q for q in quote_series[candidate["commodity_id"]]
                      if q["available_at"] <= row["forecast_cutoff"] and q["trade_date"] <= candidate["trade_date"]][-20:]
            history = [{"date": q["trade_date"], "ret": float(q["ret_1d"]) if q["ret_1d"] else None} for q in window]
            selected.append({**candidate, "history": history})
        return selected

    replay_before = {}
    replay_after = {}
    if LUTAO_DATA:
        with (LUTAO_DATA / "before.jsonl").open(encoding="utf-8") as handle:
            replay_before = {row["origin_date"]: row for row in map(json.loads, handle)}
        with (LUTAO_DATA / "after.csv").open(encoding="utf-8-sig", newline="") as handle:
            replay_after = {row["origin_date"]: row for row in csv.DictReader(handle)}
    data_update_date = str(market["market_date"].max().date())
    html = (HERE / "live_demo.html").read_bytes()
    script = (HERE / "live_demo.js").read_bytes()
    legacy_html = page_html()
    legacy_script = (HERE / "online_ui.js").read_bytes()

    screening_assets = {
        "/desk.css": ((HERE / "desk.css").read_bytes(), "text/css; charset=utf-8", 200),
        "/power-grid.js": ((HERE / "power-grid.js").read_bytes(), "text/javascript; charset=utf-8", 200),
        "/explorer.js": ((HERE / "explorer.js").read_bytes(), "text/javascript; charset=utf-8", 200),
        "/screening.js": ((HERE / "screening.js").read_bytes(), "text/javascript; charset=utf-8", 200),
        "/screening.css": ((HERE / "screening.css").read_bytes(), "text/css; charset=utf-8", 200),
    }

    def json_response(payload, status=200):
        return json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8", status

    def dispatch(path):
        parsed = urlparse(path)
        if parsed.path == '/news.js':
            return (HERE / 'news.js').read_bytes(), 'text/javascript; charset=utf-8', 200
        if parsed.path.startswith('/api/news/'):
            query = parse_qs(parsed.query)
            try:
                if parsed.path == '/api/news/catalog':
                    return json_response(news_service.catalog())
                if parsed.path == '/api/news/factors':
                    return json_response(news_service.factors(query.get('date', ['2025-08-08'])[0]))
                if parsed.path == '/api/news/replay':
                    return json_response(news_service.replay(
                        query.get('date', ['2026-09-17'])[0],
                        query.get('station', ['东莞则徐站'])[0],
                        query.get('model', ['har_weather'])[0],
                        query.get('reveal', ['false'])[0] == 'true'))
                return json_response({'error': 'Unknown news route'}, 404)
            except ValueError as exc:
                return json_response({'error': str(exc)}, 400)
        if parsed.path in screening_assets:
            return screening_assets[parsed.path]
        if parsed.path in ("/", "/index.html"):
            return html, "text/html; charset=utf-8", 200
        if parsed.path == "/live_demo.js":
            return script, "text/javascript; charset=utf-8", 200
        if parsed.path == "/legacy":
            return legacy_html, "text/html; charset=utf-8", 200
        if parsed.path == "/online_ui.js":
            return legacy_script, "text/javascript; charset=utf-8", 200
        if parsed.path == "/api/dates":
            return json_response({"dates": origins, "default": published_origin,
                                   "published_origin": published_origin,
                                   "data_update_date": data_update_date,
                                   "last_forecast_date": forecasts[published_origin][-1]["target"]})
        if parsed.path == "/api/health":
            return json_response({"status": "ok", "forecast_dates": len(origins),
                                   "published_origin": published_origin,
                                   "data_update_date": data_update_date,
                                   "last_forecast_date": forecasts[published_origin][-1]["target"],
                                   "cost_engine": "on_request"})
        if parsed.path == "/api/forecast-study":
            return json_response(forecast_study)
        if parsed.path == "/api/context":
            origin = parse_qs(parsed.query).get("origin", [published_origin])[0]
            if origin not in forecasts:
                return json_response({"error": "Unknown decision date"}, 400)
            row = replay_before.get(origin)
            if row:
                return json_response({
                    "origin_date": origin, "target_date": row["target_date"],
                    "cutoff_time": row["forecast_cutoff"], "status": row["status"],
                    "eligible_count": row["eligible_count"], "ranking": ranking[origin],
                    "candidates": selected_with_history(row), "sources": row["sources"],
                    "risk": row["risk"], "team_da_replay": row["team_da_replay"],
                    "screening_scope": "independent_next_day_replay",
                })
            row = screening.get(origin)
            if row:
                return json_response({
                    "origin_date": origin, "target_date": row.get("target_date", ""),
                    "cutoff_time": row.get("forecast_cutoff", ""),
                    "status": row.get("status", ""),
                    "eligible_count": sum(item["eligible"] for item in ranking[origin]),
                    "ranking": ranking[origin],
                    "candidates": selected_with_history(row),
                    "sources": [source_index[key] for key in row["selected_source_ids"] if key in source_index],
                    "screening_scope": "screening_only",
                })
            return json_response({"origin_date": origin, "status": "unavailable",
                                   "candidates": [], "sources": [],
                                   "screening_scope": "none"})
        if parsed.path == "/api/after":
            origin = parse_qs(parsed.query).get("origin", [published_origin])[0]
            if origin not in forecasts:
                return json_response({"error": "Unknown decision date"}, 400)
            row = replay_after.get(origin)
            if not row:
                return json_response({"origin_date": origin, "available": False})
            return json_response({"origin_date": origin, "available": True,
                                   **{key: (float(value) if key not in ("origin_date", "target_date") else value)
                                      for key, value in row.items()}})
        if parsed.path == "/api/factors":
            origin = parse_qs(parsed.query).get("origin", [published_origin])[0]
            if origin not in forecasts:
                return json_response({"error": "Choose a decision date from the available list"}, 400)
            forecast = forecasts[origin][0]
            factor_date = forecast.get("factor_date", "")
            numeric = numeric_factors.get(factor_date, {})
            age = (date.fromisoformat(origin) - date.fromisoformat(factor_date)).days if factor_date else None
            numeric_columns = ("pca_k1_f1", "pca_k2_f1", "pca_k2_f2", "ipca_k1_f1", "ipca_k2_f1", "ipca_k2_f2")
            usable = bool(numeric and age is not None and age <= 10 and
                          numeric.get("quality_flag") == "usable" and
                          numeric.get("available_at", "")[:10] <= origin and
                          all(numeric.get(key) for key in numeric_columns))
            screen = screening.get(origin, {})
            selected = [dict(code=c["commodity_id"], name=c["name"], sector=c["sector"],
                             channel=c["channel"], interpretation=c["interpretation"])
                        for c in screen.get("candidates", []) if c.get("selected")]
            return json_response({"origin_date": origin,
                                   "ziwei": {"factor_date": factor_date, "factor_age_days": age,
                                              "factor_value": float(numeric["ipca_k1_f1"]) if usable else None,
                                              "used_in_price_forecast": usable,
                                              "panel_size": 21,
                                              "factor_name": "IPCA K=1"},
                                   "jun": {"native_factor_used": bool(forecast.get("srf_evidence")),
                                           "title_proxy_evidence": bool(forecast.get("title_evidence")),
                                           "title_count": (int(float(forecast["title_count"]))
                                                           if forecast.get("title_count") else None),
                                           "proxy_in_forecast": bool(forecast.get("title_count")),
                                           "native_factor_status": "not_in_published_forecast",
                                           "research_output": {"texts_checked": 6780,
                                                               "texts_passing_structure_and_citation": 6659,
                                                               "nonempty_daily_factor_cells_all_source": 5680}},
                                   "lutao": {"screening_available": bool(screen),
                                              "selected": selected,
                                              "used_in_price_forecast": False}})
        if parsed.path == "/api/decision":
            query = parse_qs(parsed.query)
            origin = query.get("origin", [published_origin])[0]
            risk = query.get("risk", ["balanced"])[0]
            try:
                demand = float(query.get("demand", ["100"])[0])
                penalty = float(query.get("penalty", ["0"])[0])
                if origin not in forecasts:
                    raise ValueError("Choose a decision date from the available list")
                if risk not in ("balanced", "conservative", "aggressive"):
                    raise ValueError("Unknown risk preference")
                if not 1 <= demand <= 10000:
                    raise ValueError("Demand must be between 1 and 10,000 MWh")
                if not 0 <= penalty <= 500:
                    raise ValueError("Deviation charge must be between 0 and 500 CNY/MWh")
                return json_response(calculate_run(origin, demand, risk, penalty, forecasts, market))
            except (ValueError, KeyError) as exc:
                return json_response({"error": str(exc)}, 400)
        return json_response({"error": "Not found"}, 404)

    return dispatch


def serve(host, port):
    dispatch = create_dispatch()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body, mime, status = dispatch(self.path)
            if isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer((host, port), Handler)
    print("Purchasing desk: http://%s:%s/" % (host, port), flush=True)
    print("Forecast: published or evaluated model output; cost: calculated on each request", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    serve(args.host, args.port)
