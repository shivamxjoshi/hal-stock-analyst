import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from .config import DATABASE_PATH, SYMBOL
from .store import Store


def build_payload():
    store = Store(DATABASE_PATH)
    try:
        return {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "symbol": SYMBOL,
            "forecast": store.latest_forecast(),
            "performance": store.performance(),
            "prices": store.recent_daily_bars(),
            "recent_forecasts": store.recent_forecasts(),
            "disclaimer": "Probabilistic research estimate, not financial advice or a guaranteed price.",
        }
    finally:
        store.close()


def main():
    parser = argparse.ArgumentParser(description="Export public dashboard data from SQLite.")
    parser.add_argument("--output", type=Path, default=Path("site/data/latest.json"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build_payload(), indent=2, default=str) + "\n")


if __name__ == "__main__":
    main()
