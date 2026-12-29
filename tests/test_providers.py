import unittest

from hal_analyst.providers import lexical_news_sentiment


class NewsSentimentTests(unittest.TestCase):
    def test_positive_and_negative_headlines_are_scored(self):
        score, _ = lexical_news_sentiment(
            [
                {"title": "HAL secures major aircraft order, growth, contract, and approval", "source": "example", "published": ""},
                {"title": "HAL reports strong growth and positive expansion", "source": "example", "published": ""},
                {"title": "Project delay raises concern", "source": "example", "published": ""},
            ]
        )
        self.assertGreater(score, 0)

    def test_empty_news_has_neutral_score(self):
        score, summary = lexical_news_sentiment([])
        self.assertEqual(score, 0)
        self.assertIn("No relevant", summary)


if __name__ == "__main__":
    unittest.main()
