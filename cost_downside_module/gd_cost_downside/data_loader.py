"""Data loader for Guangdong daily electricity spot prices from raw.zip.

Strictly preserves missing observations (e.g. missing realtime_avg on 8 days
including 2026-10-17) and annotates every row with explicit quality flags.
"""

from __future__ import annotations

import json
import os
import zipfile
from typing import Optional

import pandas as pd

REQUIRED_FIELDS = ["market_date", "avg_dayahead_price", "realtime_avg", "realtime_gap"]

NUMERIC_FIELDS = [
    "avg_dayahead_price",
    "realtime_avg",
    "realtime_gap",
    "range_width",
    "gas_coal_spread",
    "self_ratio_pct",
    "high_band_share",
    "low_band_share",
    "max_price",
    "min_price",
]

DEFAULT_ZIP_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "raw.zip")
)
DEFAULT_CACHE_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "outputs", "gd_daily_prices_clean.csv")
)


def _extract_structured_json(html_text: str) -> dict:
    marker = "const STRUCTURED = "
    idx = html_text.find(marker)
    if idx == -1:
        raise ValueError("Could not find 'const STRUCTURED = ' inside raw/gd_mevr.html")
    decoder = json.JSONDecoder()
    data, _ = decoder.raw_decode(html_text[idx + len(marker) :])
    if not isinstance(data, dict) or not data:
        raise ValueError("Parsed STRUCTURED object is empty or invalid")
    return data


def load_data(
    zip_path: Optional[str] = None,
    cache_path: Optional[str] = None,
    export_csv: bool = True,
) -> pd.DataFrame:
    """Load 1,022 daily Guangdong electricity records from raw.zip.

    Missing values are never imputed; each row carries `missing_fields` and
    `quality_status` ('ok' vs 'degraded').
    """
    resolved_zip = zip_path or DEFAULT_ZIP_PATH
    resolved_cache = cache_path or DEFAULT_CACHE_PATH
    if not os.path.exists(resolved_zip):
        if os.path.exists(resolved_cache):
            df = pd.read_csv(resolved_cache)
            df["market_date"] = pd.to_datetime(df["market_date"])
            for col in NUMERIC_FIELDS:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
            if "missing_fields" in df.columns:
                df["missing_fields"] = df["missing_fields"].fillna("")
            return df.sort_values("market_date").reset_index(drop=True)
        raise FileNotFoundError(
            f"Neither raw.zip ({resolved_zip}) nor bundled clean CSV ({resolved_cache}) was found."
        )

    with zipfile.ZipFile(resolved_zip, "r") as zf:
        html_text = zf.read("raw/gd_mevr.html").decode("utf-8", errors="replace")

    structured = _extract_structured_json(html_text)
    rows = []
    for date_key, record in structured.items():
        row = {
            "market_date": record.get("market_date", date_key),
            "month_key": record.get("month_key"),
            "signal_label": record.get("signal_label"),
            "status": record.get("status"),
            "realtime_status": record.get("realtime_status"),
            "published_at": record.get("published_at"),
            "flags": "; ".join(record.get("flags") or [])
            if isinstance(record.get("flags"), list)
            else str(record.get("flags") or ""),
        }
        for col in NUMERIC_FIELDS:
            row[col] = record.get(col)
        rows.append(row)

    df = pd.DataFrame(rows)
    df["market_date"] = pd.to_datetime(df["market_date"], format="%Y-%m-%d")
    for col in NUMERIC_FIELDS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    missing_lists = df[REQUIRED_FIELDS].isna().apply(
        lambda r: [col for col in REQUIRED_FIELDS if r[col]], axis=1
    )
    df["missing_fields"] = missing_lists.map(lambda items: ",".join(items))
    df["quality_status"] = missing_lists.map(lambda items: "degraded" if items else "ok")

    df = df.sort_values("market_date").reset_index(drop=True)

    if export_csv:
        resolved_cache = cache_path or DEFAULT_CACHE_PATH
        os.makedirs(os.path.dirname(resolved_cache), exist_ok=True)
        df.to_csv(resolved_cache, index=False)

    return df
