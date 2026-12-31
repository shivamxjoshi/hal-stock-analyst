import json
import unittest
import urllib.parse
from unittest.mock import patch

from hal_analyst.providers import (
    _parse_sentiment_payload,
    _score_with_gemini,
    fetch_news,
    lexical_news_sentiment,
)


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

    def test_gemini_json_payload_is_parsed(self):
        score, summary = _parse_sentiment_payload(
            '{"sentiment_score": 0.75, "summary": "Positive order news."}'
        )
        self.assertEqual(score, 0.75)
        self.assertEqual(summary, "Positive order news.")

    def test_gemini_request_returns_headline_sentiment(self):
        response = json.dumps(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"sentiment_score": 0.4, "summary": "Moderately positive news."}'
                                }
                            ]
                        }
                    }
                ]
            }
        ).encode("utf-8")

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return response

        with (
            patch("hal_analyst.providers.GEMINI_API_KEY", "test-key"),
            patch("hal_analyst.providers.GEMINI_MODEL", "gemini-2.5-flash"),
            patch(
                "hal_analyst.providers.GEMINI_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta",
            ),
            patch("urllib.request.urlopen", return_value=Response()),
        ):
            score, summary = _score_with_gemini(
                [{"title": "HAL wins aircraft order", "source": "example", "published": ""}]
            )

        self.assertEqual(score, 0.4)
        self.assertEqual(summary, "Moderately positive news.")

    def test_news_query_groups_or_terms_for_gdelt(self):
        with patch("hal_analyst.providers._get_json", return_value={"articles": []}) as get_json:
            self.assertEqual(fetch_news(), [])

        query = get_json.call_args.args[0].split("?", 1)[1]
        parameters = urllib.parse.parse_qs(query)
        self.assertEqual(
            parameters["query"][0],
            '("Hindustan Aeronautics" OR "HAL India" OR "HAL.NS")',
        )


if __name__ == "__main__":
    unittest.main()
