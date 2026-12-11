# Guangdong electricity purchasing roadshow

This repository contains the group's live decision-support demo. It uses dated
seven-day price forecasts, a procurement cost engine, commodity factors and
screened market evidence. It does not place electricity orders or update the
market data when the page opens.

## Run on Windows

```powershell
py -3 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe .\trading_demo\online_demo.py
Start-Process 'http://127.0.0.1:8766/'
```

Use the decision date, demand, risk preference and deviation charge controls
to calculate a seven-day plan. The Market evidence page shows source records
available at the decision cutoff. Click **Show after-delivery review** to fetch
the separate realised-price comparison. The MCP adapter is read-only:

```powershell
& .\.venv\Scripts\python.exe .\trading_demo\mcp_server.py
```

The forecast values are from Longhua Zou. The cost model is Jiaang Du's.
Ziwei Xu supplied the dated commodity factor. Lutao Yan supplied market
screening, evidence and the separate next-day replay. The headline-count proxy
comes from the forecasting module; Jun Zhang's native semantic factor is not
used in the published seven-day result. Hanwen Sun built this interface.

The default deviation charge of 50 CNY/MWh is a research assumption. The
buyer must verify its own terms and execute trades in its own system.

## Roadshow preview

The fork publishes `codex/roadshow-demo` to GitHub Pages on every push. In this
preview the browser downloads a pinned Pyodide runtime and the archived inputs
from the site itself. A background worker executes the same Python request
handler and cost engine as the local server when a user changes parameters.
The first visit downloads the scientific libraries. For the native HTTP API,
legacy interface and MCP integration, use the Python server locally.

Build and serve the browser preview locally:
```sh
python3 deploy/pages/build.py /tmp/roadshow-site
python3 -m http.server 8080 --bind 127.0.0.1 --directory /tmp/roadshow-site
```

### Market intelligence replay

Open the evidence view with `?lang=zh&page=evidence&origin=2026-09-15`.
Replay the ranking, inspect each selected commodity and its available sources,
then reveal the after-delivery comparison. On 14 April the risk panel explains
the alerts. On 6 March the retrospective shows the change in the day-ahead
share. The 283-day procurement replay uses fixed historical assumptions.
The request-driven seven-day desk continues to use its own spread model.

The additional CSV and JSONL files are frozen views of Lutao's v1.1 output.
Regenerate them with `python3 scripts/export_screening.py /path/to/information_screening_module/outputs`.
Run `python -m unittest discover -s tests` after changing a data snapshot.
