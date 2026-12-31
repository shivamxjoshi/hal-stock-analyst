# HAL Stock Analyst

A research tool for Hindustan Aeronautics Limited (`HAL.NS`). It downloads five years of daily price history and recent 30-minute bars, scores recent news, estimates the probability of an up day for the next observed trading session, stores each forecast, and evaluates it once the next session's price is available.

This is an experimental analysis project, **not investment advice**. Stock prices are uncertain; forecasts can be wrong and do not guarantee returns. Backtests and reported accuracy are not a guarantee of future performance.

## What it does

- Uses Yahoo Finance chart data for historical daily and recent intraday bars. Yahoo's endpoint is unofficial and subject to availability, rate limits, and terms; use a licensed market-data provider before relying on it operationally.
- Reads recent HAL-related headlines through GDELT, falling back to Yahoo Finance and then Google News RSS when earlier sources are unavailable or return no headlines. With `GEMINI_API_KEY`, Gemini evaluates headline sentiment; `OPENAI_API_KEY` is used as an OpenAI-compatible fallback, and without an AI key a transparent keyword lexicon is used. AI news scoring changes the technical model's log-odds modestly; it does not invent price targets. If all news sources fail, the run reports a warning and uses neutral news sentiment rather than skipping the price model.
- Fits a regularized logistic regression on rolling 1/5/20-session returns, RSI, moving-average distances, volatility, and volume features using up to five years of observations. It outputs an up-day probability, expected price, and a one-standard-deviation indicative range.
- Stores daily/intraday bars, forecast snapshots, and scored outcomes in SQLite. On each later run, forecasts are evaluated against the next observed session, so exchange holidays/weekends do not require hard-coded dates. The model retrains from the expanding history each run; performance metrics are tracked, not used to claim guaranteed accuracy.
- Exposes forecast/run/performance tools through a local stdio MCP server (`python -m hal_analyst.mcp_server`).
- Publishes a static dashboard (`site/`) with the latest forecast, historical price graph, and scored forecast outcomes using GitHub Pages.

## Run locally

Requires Python 3.10+ and no third-party packages.

```bash
cp .env.example .env
set -a; . ./.env; set +a
python -m unittest discover -s tests -v
python -m hal_analyst.cli run --force
python -m hal_analyst.cli latest
python -m hal_analyst.cli performance
python -m hal_analyst.site_data
cd site && python -m http.server 8000
```

The first analysis needs at least 220 daily bars; five years of history normally exceeds that. By default, scheduled-style runs are skipped outside weekdays from 09:15 to 15:30 India time. `--force` is intended for setup/manual runs and bypasses only that time check.

### MCP client configuration

Configure an MCP-compatible client to launch the server in this repository:

```json
{
  "mcpServers": {
    "hal-stock-analyst": {
      "command": "python",
      "args": ["-m", "hal_analyst.mcp_server"],
      "cwd": "/path/to/hal-stock-analyst"
    }
  }
}
```

The MCP tools are `hal_run_analysis`, `hal_latest_forecast`, and `hal_forecast_performance`. The MCP server is a local stdio process; clients that only support hosted MCP servers need a separate, authenticated deployment.

## GitHub Actions

The workflow has 30-minute cron slots from 08:30 through 16:00 India time on weekdays (`03:00`-`10:30` UTC). The application skips runs before 09:15 market open and at/after 15:30 close. GitHub cron is UTC-based; scheduled events can be delayed or dropped during high load, so this is not a real-time feed. Verify actual starts in the repository's Actions tab; the schedule only applies to the default branch.

1. Push this repository to GitHub and enable Actions.
2. Add repository secret `GEMINI_API_KEY` for Gemini AI analysis.
3. Optionally add repository variables `GEMINI_MODEL` (default `gemini-2.5-flash`) and `GEMINI_BASE_URL`.
4. Alternatively, configure `OPENAI_API_KEY` as a fallback and optionally set `OPENAI_MODEL` and `OPENAI_BASE_URL`.
5. Run **HAL market analysis** manually once with `workflow_dispatch` to seed state.

The workflow stores its SQLite database in one replaceable GitHub Actions artifact and restores it before each run. Its token has read-only artifact access; the upload action manages the artifact. The history is therefore tied to the repository's artifact retention and should be backed up for long-term use. Each successful workflow deploys the static dashboard to `https://OWNER.github.io/REPOSITORY/` once Pages is enabled. The workflow tries to configure Pages automatically; if repository permissions prevent it, set **Settings → Pages → Build and deployment → Source: GitHub Actions** once.

## MCP tools and output

- `hal_run_analysis`: fetch and analyze, optionally forcing a run outside market hours.
- `hal_latest_forecast`: return the newest persisted forecast.
- `hal_forecast_performance`: return evaluated count, direction accuracy, Brier score, and recent outcomes.

Each forecast states its data session and uses the next **observed** session as its evaluation target. Forecasts created during the same session are separate snapshots and each is evaluated, which makes the timing of each estimate visible.

## Limitations

- This is a compact, explainable baseline, not a financial-grade market model. News coverage and sentiment classification can be incomplete or wrong.
- Yahoo/GDELT endpoints are external dependencies, not service-level-guaranteed feeds. Failures are reported rather than converted into a fabricated forecast.
- The AI provider is configurable using an OpenAI-compatible API URL/model; no key is required to run the non-LLM fallback.
- NSE holidays are handled by evaluating against the next observed daily bar, not by forecasting a calendar date.
