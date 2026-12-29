import math
import unittest

from hal_analyst.model import _feature_vector, forecast


def sample_bars(count=320):
    bars = []
    price = 100.0
    for index in range(count):
        price *= 1.004 if index % 3 else 0.991
        bars.append(
            {
                "session_date": f"2025-{(index // 28) + 1:02d}-{(index % 28) + 1:02d}",
                "open": price * 0.998,
                "high": price * 1.01,
                "low": price * 0.99,
                "close": price,
                "volume": 1000 + index * 3,
            }
        )
    return bars


class ForecastModelTests(unittest.TestCase):
    def test_feature_vector_is_finite_and_has_expected_shape(self):
        bars = sample_bars()
        features = _feature_vector(bars, len(bars) - 1)
        self.assertEqual(len(features), 9)
        self.assertTrue(all(math.isfinite(value) for value in features))

    def test_forecast_is_bounded_and_uses_history(self):
        result = forecast(sample_bars(), news_score=0.25)
        self.assertGreater(result["direction_probability"], 0)
        self.assertLess(result["direction_probability"], 1)
        self.assertGreater(result["upper_price"], result["lower_price"])
        self.assertGreater(result["sample_count"], 50)
        self.assertEqual(result["model_name"], "regularized-logistic-technical-v1")

    def test_insufficient_history_fails_clearly(self):
        with self.assertRaisesRegex(ValueError, "At least 220"):
            forecast(sample_bars(100), news_score=0)


if __name__ == "__main__":
    unittest.main()
