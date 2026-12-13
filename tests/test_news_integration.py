import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'trading_demo'))
import news_service
from mcp_server import handle
from online_demo import create_dispatch


class NewsIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dispatch = staticmethod(create_dispatch())

    def read(self, route):
        body, _, status = self.dispatch(route)
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_reveal_and_reset_do_not_mix_outcomes(self):
        route = '/api/news/replay?date=2026-09-17&model=har_weather'
        before = self.read(route)
        self.assertNotIn('actual', before)
        after = self.read(route + '&reveal=true')
        self.assertAlmostEqual(after['actual'], 446.5678368470461)
        self.assertAlmostEqual(after['text_error'], abs(after['text'] - after['actual']))
        self.assertNotIn('actual', self.read(route))
        body, _, status = self.dispatch('/api/news/replay?date=1900-01-01')
        self.assertEqual(status, 400)

    def test_semantic_case_and_absent_fields(self):
        case = self.read('/api/news/factors?date=2025-08-08')
        self.assertEqual(case['fields']['crude_oil.price_outlook'], -0.5)
        self.assertEqual(case['oil_case']['字段'], 'crude_oil.price_outlook')
        empty = self.read('/api/news/factors?date=2025-01-01')
        self.assertIsNone(empty['fields']['crude_oil.price_outlook'])
        values = [v for r in news_service.load('factors') for k, v in r.items() if '.' in k]
        self.assertTrue(any(v == '0' or v == '0.0' for v in values))

    def test_mcp_and_http_match(self):
        http = self.read('/api/news/replay?date=2026-09-17&model=har_weather&reveal=true')
        mcp = handle({'method':'tools/call', 'params': {'name':'get_volatility_replay',
                      'arguments': {'target_date':'2026-09-17', 'model':'har_weather', 'reveal':True}}})
        self.assertEqual(http, json.loads(mcp['content'][0]['text']))


if __name__ == '__main__':
    unittest.main()
