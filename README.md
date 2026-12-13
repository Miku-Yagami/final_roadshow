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
```

Run these commands from the extracted repository folder. Keep that terminal
open while the server runs. Open `http://127.0.0.1:8766/?lang=zh` in a browser.
The HTML page needs the Python service. Opening the HTML file directly or
using a plain static file server cannot run the purchase calculation APIs.

On macOS or Linux, use `python3 -m venv .venv`,
`.venv/bin/python -m pip install -r requirements.txt`, then
`.venv/bin/python trading_demo/online_demo.py`.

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

Longhua's corrected aggregate seven-day study is available under **Market
evidence → Research results → Seven-day forecast study** and at
`GET /api/forecast-study`. Its final ensemble has a mean absolute budget error
of 5,970.84 CNY per 100 MWh over 283 decision dates, versus 7,143.93 for the
last-known-price baseline. The corrected study uses IPCA K=2 and formal SRF.
It is a separate experiment version: same-version daily forecasts and interval
coverage have not been exported, so the date-selectable purchase desk continues
to use the archived seven-day output. Do not read the study's aggregate scores
as the accuracy of a selected desk date.

The default deviation charge of 50 CNY/MWh is a research assumption. The
buyer must verify its own terms and execute trades in its own system.

## Roadshow preview

Pushes to `main` or `codex/roadshow-demo` build and publish the GitHub Pages preview. In this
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

### Add a question to the evidence explorer

The evidence page shows one answer at a time. Choose a phase and a question, or
link to it with `?lang=zh&page=evidence&origin=2026-09-15&topic=forecast`.
The ranking, source index and procurement engine use their existing data.

Register a topic in `trading_demo/explorer.js` with a unique ID, phase
(`before`, `after`, or `research`), short navigation label, question title,
owner, optional related topic IDs and a render function. Labels use
`[English, 中文]`. The menu and section heading are generated from the registry.

The renderer receives an empty answer element, the selected decision context
and a callback that checks whether its request still belongs to the visible
question and date. Give one answer first. Put the supporting figures and
methods in a native disclosure using `detail`. For async results, recheck
`current()` after every await before updating the DOM. Use text nodes for
source data and bilingual empty states for missing records. Keep outcome
queries inside after-delivery renderers; `reviewRecord` checks the delivery
date. Do not load or use settlement results when rendering pre-decision topics.

For example, a future qualitative module can register one dated evidence
question under `before` and one evaluation question under `research`.
It does not need another permanent block or changes to the navigation layout.

## News factors and volatility review

Open Market evidence, then News factors. The answer pane includes Scores and source evidence and Volatility forecast review, with Chinese/English switching. Select a 2025 factor target date to inspect semantic scores and evidence. The oil case opens on 8 August 2025. Blank evidence remains missing and observed zero scores remain zero.

The volatility panel reads Jun Zhang’s frozen paired forecasts for 74 delivery dates, 21 stations and six model settings. Select a date, station and model, then reveal the observed outcome. Changing the selection clears revealed results. This target is next-day intraday realized volatility in CNY/MWh.

HTTP routes are `/api/news/catalog`, `/api/news/factors?date=2025-08-08` and `/api/news/replay?date=2026-09-17&model=har_weather&reveal=false`. MCP tools `get_news_factors` and `get_volatility_replay` read the same records. The historical oil-source availability follows the handoff replay convention and its surviving copy has a later archive timestamp, shown in the source details.

Portable demonstration records are in `trading_demo/news_data/`, exported from Jun’s SRF volatility handoff. They contain dated scores, evidence indexes and paired research forecasts.

### Local product walkthrough

Open `/?lang=zh` or `/?lang=en` for the overview. The guided demo loads the
September 15 case and leads through the buying plan, market shortlist, oil
source, forecast comparison and two delivery checks. The overview also offers
April 14 and March 6 cases. The animated grid is illustrative. Use its pause
control or the device's reduced-motion setting.

Use `/?lang=zh&page=desk&origin=2026-09-15` to skip the overview. Selecting
a day on the chart updates that delivery day's bill. Recalculate after editing
inputs. Restore inputs compares only scenarios with the same decision date.
The separate archived procurement comparison always uses 100 MWh and a
50 CNY/MWh deviation fee, even when the interactive desk has other inputs.

With a local server running and Playwright available to Node, run
`ROADSHOW_URL=http://127.0.0.1:8767 node tests/desk-flow.cjs`.
Use `CHROME_BIN` to point to an existing Chromium executable if necessary.
