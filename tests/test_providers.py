import json
import unittest
import urllib.parse
from unittest.mock import patch

from hal_analyst.providers import (
    _parse_sentiment_payload,
    _available_gemini_flash_models,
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

    def test_gemini_404_uses_available_flash_model(self):
        response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '{"sentiment_score": 0.4, "summary": "Positive news."}'
                            }
                        ]
                    }
                }
            ]
        }
        with (
            patch("hal_analyst.providers.GEMINI_MODEL", "gemini-2.5-flash"),
            patch(
                "hal_analyst.providers._gemini_generate",
                side_effect=[
                    RuntimeError("Gemini API returned HTTP 404"),
                    RuntimeError("Gemini API returned HTTP 503"),
                    response,
                ],
            ) as generate,
            patch(
                "hal_analyst.providers._available_gemini_flash_models",
                return_value=["gemini-3-flash-lite", "gemini-3-flash"],
            ),
        ):
            score, summary = _score_with_gemini(
                [{"title": "HAL wins order", "source": "example", "published": ""}]
            )

        self.assertEqual(score, 0.4)
        self.assertIn("Gemini model: gemini-3-flash", summary)
        self.assertEqual(generate.call_args_list[1].args[0], "gemini-3-flash-lite")
        self.assertEqual(generate.call_args_list[2].args[0], "gemini-3-flash")

    def test_model_discovery_skips_audio_and_image_flash_models(self):
        models = {
            "models": [
                {
                    "name": "models/gemini-2.5-flash-preview-tts",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-3-flash-image",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-3-flash-lite",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-3-flash",
                    "supportedGenerationMethods": ["generateContent"],
                },
            ]
        }
        with patch("hal_analyst.providers._get_json", return_value=models):
            self.assertEqual(
                _available_gemini_flash_models(),
                ["gemini-3-flash-lite", "gemini-3-flash"],
            )

    def test_news_query_groups_or_terms_for_gdelt(self):
        with patch("hal_analyst.providers._get_json", return_value={"articles": []}) as get_json:
            with patch(
                "hal_analyst.providers._fetch_yahoo_news",
                return_value=[{"title": "HAL news"}],
            ):
                self.assertEqual(fetch_news(), [{"title": "HAL news"}])

        query = get_json.call_args.args[0].split("?", 1)[1]
        parameters = urllib.parse.parse_qs(query)
        self.assertEqual(
            parameters["query"][0],
            '("Hindustan Aeronautics" OR "HAL India" OR "HAL.NS")',
        )

    def test_yahoo_news_is_used_when_gdelt_is_rate_limited(self):
        yahoo_response = {
            "news": [
                {
                    "title": "HAL wins aircraft order",
                    "link": "https://example.test/hal",
                    "publisher": "Example News",
                    "providerPublishTime": 1798736400,
                }
            ]
        }
        with patch(
            "hal_analyst.providers._fetch_gdelt_news",
            side_effect=RuntimeError("HTTP Error 429: Too Many Requests"),
        ), patch("hal_analyst.providers._get_json", return_value=yahoo_response) as get_json:
            articles = fetch_news()

        self.assertEqual(articles[0]["title"], "HAL wins aircraft order")
        self.assertEqual(articles[0]["source"], "Example News")
        self.assertEqual(articles[0]["url"], "https://example.test/hal")
        self.assertTrue(articles[0]["published"].startswith("2026-12-31"))
        self.assertIn("query1.finance.yahoo.com/v1/finance/search", get_json.call_args.args[0])

    def test_google_news_is_used_when_other_sources_have_no_headlines(self):
        google_articles = [
            {
                "title": "HAL receives new aircraft order",
                "url": "https://example.test/hal",
                "source": "Example News",
                "published": "Wed, 31 Dec 2026 10:00:00 GMT",
            }
        ]
        with (
            patch("hal_analyst.providers._fetch_gdelt_news", return_value=[]),
            patch("hal_analyst.providers._fetch_yahoo_news", return_value=[]),
            patch("hal_analyst.providers._fetch_google_news", return_value=google_articles),
        ):
            self.assertEqual(fetch_news(), google_articles)


if __name__ == "__main__":
    unittest.main()
