import tempfile
import unittest
from pathlib import Path

from hal_analyst.store import Store


class StoreTests(unittest.TestCase):
    def test_matured_forecast_is_scored_against_next_observed_session(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "hal.db")
            store.upsert_daily_bars(
                [
                    {"date": "2026-01-02", "open": 100, "high": 102, "low": 99, "close": 100, "volume": 1000},
                    {"date": "2026-01-05", "open": 103, "high": 105, "low": 102, "close": 104, "volume": 1100},
                ]
            )
            forecast_id = store.add_forecast(
                {
                    "created_at": "2026-01-02T10:00:00+00:00",
                    "origin_date": "2026-01-02",
                    "symbol": "HAL.NS",
                    "reference_price": 102,
                    "direction_probability": 0.8,
                    "expected_return": 0.01,
                    "target_price": 101,
                    "lower_price": 98,
                    "upper_price": 102,
                    "news_score": 0.2,
                    "news_summary": "test summary",
                    "model_name": "test",
                    "rationale": "test",
                }
            )
            self.assertEqual(store.evaluate_matured_forecasts(), 1)
            self.assertEqual(store.evaluate_matured_forecasts(), 0)
            evaluation = store.recent_evaluations()[0]
            self.assertEqual(evaluation["target_date"], "2026-01-05")
            self.assertEqual(evaluation["direction_correct"], 1)
            self.assertAlmostEqual(evaluation["actual_return"], 104 / 102 - 1)
            self.assertAlmostEqual(evaluation["brier_score"], 0.04)
            self.assertEqual(store.latest_forecast()["id"], forecast_id)
            store.close()


if __name__ == "__main__":
    unittest.main()
