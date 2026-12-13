"""Build the fork's GitHub Pages site, including an origin-local Python runtime."""
import hashlib
import json
import shutil
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "deploy/pages"
CDN = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"

def build(output):
    runtime = output / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    def get(name, digest=None):
        path = runtime / name
        if not path.exists() or (digest and hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            with urllib.request.urlopen(CDN + name, timeout=90) as response:
                data = response.read()
            if digest and hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Hash mismatch for " + name)
            path.write_bytes(data)
    get("pyodide-lock.json")
    packages = json.loads((runtime / "pyodide-lock.json").read_text())["packages"]
    required = {}
    def collect(name):
        if name not in required:
            item = packages[name]
            required[name] = (item["file_name"], item["sha256"])
            for dep in item["depends"]:
                collect(dep)
    collect("pandas")
    assets = [(file, None) for file in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip")] + list(required.values())
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda args: get(*args), assets))
    with zipfile.ZipFile(output / "application.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for directory in ("cost_downside_module", "forecasting_module", "trading_demo", "final",
                          "value_factor_module", "information_screening_module"):
            for path in sorted((ROOT / directory).rglob("*")):
                if path.is_file() and path.suffix in {".py", ".csv", ".json", ".jsonl", ".js", ".css", ".html"}:
                    archive.write(path, path.relative_to(ROOT))
    html = (ROOT / "trading_demo/live_demo.html").read_text(encoding="utf-8")
    html = html.replace('src="/live_demo.js"', 'src="bridge.js"></script><script src="live_demo.js"')
    html = html.replace('src="/news.js"', 'src="news.js"')
    (output / "index.html").write_text(html, encoding="utf-8")
    for path in (ASSETS / "bridge.js", ASSETS / "worker.js", ROOT / "trading_demo/live_demo.js",
                 ROOT / "trading_demo/explorer.js", ROOT / "trading_demo/screening.js", ROOT / "trading_demo/screening.css",
                 ROOT / "trading_demo/desk.css", ROOT / "trading_demo/power-grid.js",
                 ROOT / "trading_demo/news.js"):
        shutil.copy(path, output)
    (output / ".nojekyll").touch()

if __name__ == "__main__":
    build(Path(sys.argv[1]))
