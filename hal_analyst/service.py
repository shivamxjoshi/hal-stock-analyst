import json
import logging
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from .config import DATABASE_PATH, SYMBOL
from .model import forecast
from .providers import fetch_news, fetch_yahoo_bars, score_news
from .store import Store

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


def _market_is_open(now=None):
    now = (now or datetime.now(IST)).astimezone(IST)
    return now.weekday() < 5 and time(9, 15) <= now.time() < time(15, 30)


def run_analysis(force=False):
    if not force and not _market_is_open():
        return {"status": "skipped", "reason": "NSE market-hours window is closed."}

    store = Store(DATABASE_PATH)
    try:
        daily = fetch_yahoo_bars("5y", "1d")
        intraday = fetch_yahoo_bars("5d", "30m")
        if not daily:
            raise RuntimeError("The price provider returned no daily history.")
        store.upsert_daily_bars(daily)
        store.upsert_intraday_bars(intraday)
        evaluated = store.evaluate_matured_forecasts()
        news_warning = None
        try:
            articles = fetch_news()
            sentiment, sentiment_summary = score_news(articles)
        except RuntimeError as error:
            news_warning = f"News analysis unavailable; forecast uses neutral news input. {error}"
            logger.warning(news_warning)
            articles = []
            sentiment = 0.0
            sentiment_summary = news_warning
        bars = store.daily_bars()
        prediction = forecast(bars, sentiment)
        created_at = datetime.now(timezone.utc).isoformat()
        origin_date = bars[-1]["session_date"]
        up_move = prediction["direction_probability"] >= 0.5
        rationale = (
            f"Model estimates {prediction['direction_probability']:.1%} probability of an "
            f"up day. News sentiment {sentiment:+.2f}: {sentiment_summary} "
            f"Technical features: {json.dumps(prediction['technical_features'], sort_keys=True)} "
            f"Training examples: {prediction['sample_count']}."
        )
        forecast_row = {
            "created_at": created_at,
            "origin_date": origin_date,
            "symbol": SYMBOL,
            "reference_price": prediction["current_price"],
            "direction_probability": prediction["direction_probability"],
            "expected_return": prediction["expected_return"],
            "target_price": prediction["target_price"],
            "lower_price": prediction["lower_price"],
            "upper_price": prediction["upper_price"],
            "news_score": sentiment,
            "news_summary": sentiment_summary,
            "model_name": prediction["model_name"],
            "rationale": rationale,
        }
        forecast_id = store.add_forecast(forecast_row)
        result = {
            "status": "ok",
            "forecast_id": forecast_id,
            "symbol": SYMBOL,
            "origin_session": origin_date,
            "target_horizon": "next observed NSE trading session",
            "created_at": created_at,
            "current_price": prediction["current_price"],
            "direction": "up" if up_move else "down",
            "probability_up": prediction["direction_probability"],
            "expected_return": prediction["expected_return"],
            "expected_price": prediction["target_price"],
            "indicative_range": [prediction["lower_price"], prediction["upper_price"]],
            "daily_volatility": prediction["daily_volatility"],
            "news_score": sentiment,
            "news_summary": sentiment_summary,
            "headlines_used": len(articles),
            "training_examples": prediction["sample_count"],
            "evaluations_added": evaluated,
            "model": prediction["model_name"],
            "rationale": rationale,
            "warnings": [news_warning] if news_warning else [],
            "disclaimer": "Probabilistic research estimate, not financial advice or a guaranteed price.",
        }
        logger.info("Forecast: %s", json.dumps(result, sort_keys=True))
        return result
    finally:
        store.close()


def latest_forecast():
    store = Store(DATABASE_PATH)
    try:
        return store.latest_forecast()
    finally:
        store.close()


def performance():
    store = Store(DATABASE_PATH)
    try:
        return {
            "summary": store.performance(),
            "recent_evaluations": store.recent_evaluations(),
        }
    finally:
        store.close()
