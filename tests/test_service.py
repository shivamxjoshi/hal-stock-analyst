import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from hal_analyst.service import run_analysis


def historical_bars(count=320):
    bars = []
    price = 100.0
    start = datetime(2024, 1, 1)
    for index in range(count):
        price *= 1.004 if index % 3 else 0.991
        bars.append(
            {
                "date": (start + timedelta(days=index)).date().isoformat(),
                "timestamp": (start + timedelta(days=index)).isoformat(),
                "open": price * 0.998,
                "high": price * 1.01,
                "low": price * 0.99,
                "close": price,
                "volume": 1000 + index * 3,
            }
        )
    return bars


class AnalysisServiceTests(unittest.TestCase):
    def test_news_feed_failure_is_reported_without_discarding_price_forecast(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch("hal_analyst.service.DATABASE_PATH", Path(directory) / "hal.db"),
                patch(
                    "hal_analyst.service.fetch_yahoo_bars",
                    side_effect=[historical_bars(), []],
                ),
                patch(
                    "hal_analyst.service.fetch_news",
                    side_effect=RuntimeError("test news outage"),
                ),
            ):
                result = run_analysis(force=True)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["news_score"], 0)
        self.assertIn("test news outage", result["warnings"][0])
        self.assertIsNotNone(result["forecast_id"])


if __name__ == "__main__":
    unittest.main()
