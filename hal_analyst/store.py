import json
import sqlite3
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS daily_bars (
                session_date TEXT PRIMARY KEY,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS intraday_bars (
                timestamp TEXT PRIMARY KEY,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS forecasts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                origin_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                reference_price REAL NOT NULL,
                direction_probability REAL NOT NULL,
                expected_return REAL NOT NULL,
                target_price REAL NOT NULL,
                lower_price REAL NOT NULL,
                upper_price REAL NOT NULL,
                news_score REAL NOT NULL,
                news_summary TEXT NOT NULL,
                model_name TEXT NOT NULL,
                rationale TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS evaluations (
                forecast_id INTEGER PRIMARY KEY REFERENCES forecasts(id),
                target_date TEXT NOT NULL,
                actual_return REAL NOT NULL,
                direction_correct INTEGER NOT NULL,
                brier_score REAL NOT NULL
            );
            """
        )
        columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(forecasts)")
        }
        if "reference_price" not in columns:
            self.connection.execute(
                "ALTER TABLE forecasts ADD COLUMN reference_price REAL NOT NULL DEFAULT 0"
            )
            self.connection.execute(
                """
                UPDATE forecasts
                SET reference_price = COALESCE((
                    SELECT close FROM daily_bars
                    WHERE daily_bars.session_date = forecasts.origin_date
                ), 0)
                WHERE reference_price = 0
                """
            )
        if "news_summary" not in columns:
            self.connection.execute(
                "ALTER TABLE forecasts ADD COLUMN news_summary TEXT NOT NULL DEFAULT ''"
            )
        self.connection.commit()

    def close(self):
        self.connection.close()

    def upsert_daily_bars(self, bars):
        self.connection.executemany(
            """
            INSERT INTO daily_bars(session_date, open, high, low, close, volume)
            VALUES(:date, :open, :high, :low, :close, :volume)
            ON CONFLICT(session_date) DO UPDATE SET
                open=excluded.open, high=excluded.high, low=excluded.low,
                close=excluded.close, volume=excluded.volume
            """,
            bars,
        )
        self.connection.commit()

    def upsert_intraday_bars(self, bars):
        self.connection.executemany(
            """
            INSERT INTO intraday_bars(timestamp, open, high, low, close, volume)
            VALUES(:timestamp, :open, :high, :low, :close, :volume)
            ON CONFLICT(timestamp) DO UPDATE SET
                open=excluded.open, high=excluded.high, low=excluded.low,
                close=excluded.close, volume=excluded.volume
            """,
            bars,
        )
        self.connection.commit()

    def daily_bars(self):
        return [
            dict(row)
            for row in self.connection.execute(
                "SELECT * FROM daily_bars ORDER BY session_date"
            )
        ]

    def recent_daily_bars(self, limit=180):
        rows = self.connection.execute(
            "SELECT * FROM daily_bars ORDER BY session_date DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def recent_forecasts(self, limit=30):
        rows = self.connection.execute(
            """
            SELECT f.id, f.created_at, f.origin_date, f.reference_price,
                   f.direction_probability, f.expected_return, f.target_price,
                   f.lower_price, f.upper_price, f.news_score, f.news_summary, f.model_name,
                   e.target_date, e.actual_return, e.direction_correct, e.brier_score
            FROM forecasts f LEFT JOIN evaluations e ON e.forecast_id = f.id
            ORDER BY f.id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

    def latest_intraday_bars(self, limit=48):
        rows = self.connection.execute(
            "SELECT * FROM intraday_bars ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def add_forecast(self, forecast):
        cursor = self.connection.execute(
            """
            INSERT INTO forecasts(
                created_at, origin_date, symbol, reference_price,
                direction_probability, expected_return, target_price, lower_price, upper_price,
                news_score, news_summary, model_name, rationale
            ) VALUES(
                :created_at, :origin_date, :symbol, :reference_price,
                :direction_probability, :expected_return, :target_price, :lower_price, :upper_price,
                :news_score, :news_summary, :model_name, :rationale
            )
            """,
            forecast,
        )
        self.connection.commit()
        return cursor.lastrowid

    def evaluate_matured_forecasts(self):
        bars = self.daily_bars()
        if len(bars) < 2:
            return 0
        by_date = {bar["session_date"]: bar["close"] for bar in bars}
        pending = self.connection.execute(
            """
            SELECT f.* FROM forecasts f
            LEFT JOIN evaluations e ON e.forecast_id = f.id
            WHERE e.forecast_id IS NULL
            """
        ).fetchall()
        evaluated = 0
        for forecast in pending:
            later_dates = [day for day in by_date if day > forecast["origin_date"]]
            if not later_dates or forecast["origin_date"] not in by_date:
                continue
            target_date = min(later_dates)
            if forecast["reference_price"] <= 0:
                continue
            actual_return = (
                by_date[target_date] / forecast["reference_price"]
            ) - 1
            outcome = 1 if actual_return > 0 else 0
            probability = forecast["direction_probability"]
            self.connection.execute(
                """
                INSERT INTO evaluations(
                    forecast_id, target_date, actual_return, direction_correct, brier_score
                ) VALUES(?, ?, ?, ?, ?)
                """,
                (
                    forecast["id"],
                    target_date,
                    actual_return,
                    int((probability >= 0.5) == bool(outcome)),
                    (probability - outcome) ** 2,
                ),
            )
            evaluated += 1
        self.connection.commit()
        return evaluated

    def latest_forecast(self):
        row = self.connection.execute(
            "SELECT * FROM forecasts ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def performance(self):
        row = self.connection.execute(
            """
            SELECT COUNT(*) AS evaluated,
                   AVG(direction_correct) AS direction_accuracy,
                   AVG(brier_score) AS brier_score,
                   AVG(ABS(actual_return)) AS mean_absolute_return
            FROM evaluations
            """
        ).fetchone()
        return dict(row)

    def recent_evaluations(self, limit=30):
        rows = self.connection.execute(
            """
            SELECT f.created_at, f.origin_date, e.target_date,
                   f.direction_probability, e.actual_return,
                   e.direction_correct, e.brier_score
            FROM evaluations e JOIN forecasts f ON f.id = e.forecast_id
            ORDER BY e.target_date DESC, f.created_at DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

    def as_json(self, value):
        return json.dumps(value, indent=2, default=str)
