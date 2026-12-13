"""Export Jun's shared research records into the portable demo data directory."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = next((ROOT.parent / 'ele_fin' / 'final').glob('SRF*'))
OUTPUT = ROOT / 'trading_demo' / 'news_data'
OUTPUT.mkdir(exist_ok=True)


def read(name):
    with next(SOURCE.rglob(name)).open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


rows = [dict(model=r['模型'], date=r['目标日'], city=r['城市'],
             station=r['物理站'], node=r['节点号'], cutoff=r['历史截点'],
             baseline=float(r['无文预测']), text=float(r['有文预测']),
             actual=float(r['实测波动']))
        for r in read('测试逐站实价与误差.csv')]
case = json.loads((SOURCE / '原油案例核对.json').read_text(encoding='utf-8-sig'))
exports = {'replays': rows, 'factors': read('真实文本因子_2025_365日.csv'),
           'oil_case': case, 'metrics': read('六组验证与测试.csv'),
           'evidence': json.loads(next(SOURCE.rglob('文本因子证据索引.json')).read_text(encoding='utf-8-sig'))}
for name, data in exports.items():
    (OUTPUT / (name + '.json')).write_text(
        json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
print(len(rows), 'station/model/date replay records exported')
