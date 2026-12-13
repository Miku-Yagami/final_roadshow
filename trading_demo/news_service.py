"""Read Jun Zhang's dated factor archive and paired volatility forecasts."""
import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'news_data'


@lru_cache(maxsize=None)
def load(name):
    return json.loads((DATA / (name + '.json')).read_text(encoding='utf-8'))


def catalog():
    rows = load('replays')
    return {'dates': sorted({r['date'] for r in rows}),
            'stations': sorted({r['station'] for r in rows}),
            'models': sorted({r['model'] for r in rows}),
            'factor_dates': [r['target_date'] for r in load('factors')],
            'metrics': load('metrics'), 'unit': 'CNY/MWh',
            'target': 'next_day_intraday_realized_volatility'}


def replay(target_date, station, model, reveal=False):
    record = next((r for r in load('replays') if r['date'] == target_date
                   and r['station'] == station and r['model'] == model), None)
    if record is None:
        raise ValueError('No paired forecast for this date, station and model')
    result = {k: v for k, v in record.items() if k != 'actual'}
    result.update(unit='CNY/MWh', target='next_day_intraday_realized_volatility',
                  source='Jun Zhang SRF volatility handoff, paired station forecasts',
                  revealed=bool(reveal))
    if reveal:
        result.update(actual=record['actual'],
                      baseline_error=abs(record['baseline'] - record['actual']),
                      text_error=abs(record['text'] - record['actual']))
    return result


def factors(target_date):
    row = next((r for r in load('factors') if r['target_date'] == target_date), None)
    if row is None:
        raise ValueError('No factor record for this target date')
    fields = {k: None if v == '' else float(v) for k, v in row.items() if '.' in k}
    result = {'target_date': target_date, 'fields': fields,
              'metadata': {k: v for k, v in row.items() if '.' not in k},
              'evidence': next((r for r in load('evidence') if r['target_date'] == target_date), {}),
              'source': 'Jun Zhang 2025 daily semantic factor archive'}
    if target_date == '2025-08-08':
        result['oil_case'] = load('oil_case')
    return result
