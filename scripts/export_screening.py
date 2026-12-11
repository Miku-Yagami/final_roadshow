"""Copy public, decision-time fields from the frozen personal module for demo dates."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "information_screening_module/outputs"

def export(source):
    def origins(file, field):
        with (ROOT / file).open(encoding="utf-8-sig") as handle:
            return {r[field][:10] for r in csv.DictReader(handle)}
    dates = origins("forecasting_module/results/backtest.csv", "origin")
    dates.update(origins("forecasting_module/results/next_week.csv", "cutoff_time"))
    fields = "origin_date commodity_id name sector rank score eligible selected reason".split()
    with (source / "daily_rankings.csv").open(encoding="utf-8-sig") as f, (OUT / "ranking_audit.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(r for r in csv.DictReader(f) if r["origin_date"] in dates)
    quote_fields = ["commodity_id", "trade_date", "available_at", "ret_1d"]
    quotes = source.parent / "data/processed/commodities.csv"
    with quotes.open(encoding="utf-8-sig") as f, (OUT / "quote_history.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=quote_fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(r for r in csv.DictReader(f) if r["trade_date"] >= "2025-11-01")
    common_file = ROOT / "final/Lutao_Yan_handoff/Data/before.jsonl"
    with common_file.open(encoding="utf8") as f:
        common = {json.loads(line)["origin_date"] for line in f}
    with (OUT / "screening_handoff.jsonl").open(encoding="utf8") as f:
        missing = {key for r in map(json.loads, f) if r["origin_date"] in dates-common for key in r["selected_source_ids"]}
    with (source / "evidence_index.jsonl").open(encoding="utf8") as f:
        refs = [r for r in map(json.loads, f) if r["evidence_id"] in missing]
    if {r["evidence_id"] for r in refs} != missing:
        raise ValueError("Incomplete source index")
    (OUT / "extension_evidence.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in refs),encoding="utf8")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outputs", type=Path)
    export(parser.parse_args().outputs)
