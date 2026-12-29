import argparse
import json
import logging

from .service import latest_forecast, performance, run_analysis


def main():
    parser = argparse.ArgumentParser(description="Research analysis for Hindustan Aeronautics Limited.")
    parser.add_argument("command", choices=("run", "latest", "performance"))
    parser.add_argument("--force", action="store_true", help="Run analysis outside NSE market hours.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.command == "run":
        result = run_analysis(force=args.force)
    elif args.command == "latest":
        result = latest_forecast()
    else:
        result = performance()
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
