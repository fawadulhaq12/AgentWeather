"""Resume a bounded IFS Single Runs backfill without touching reference data."""
import argparse
from datetime import UTC, date, datetime, timedelta
import json
from time import sleep

from config.settings import Settings, get_settings
from src.ingestion.http import IngestionError
from src.ingestion.ifs_runs import OPERATIONAL_START, cache_ifs_run, run_folder


def backfill_runs(settings: Settings, start: date, end: date) -> dict[str, int]:
    if start < OPERATIONAL_START or not start <= end < datetime.now(UTC).date():
        raise ValueError("Select a past UTC date range in the operational 50r1 cycle")
    if (end - start).days >= 210:
        raise ValueError("Limit a backfill command to 210 daily runs")
    result = dict(downloaded=0, cached=0, failed=0)
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        try:
            _, created = cache_ifs_run(settings, day)
        except IngestionError as error:
            result["failed"] += 1
            path = run_folder(settings) / "failures.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as log:
                log.write(json.dumps({"requested_day": str(day), "time_utc": datetime.now(UTC).isoformat(),
                                      "http_status": error.status, "error": str(error)}) + "\n")
            if error.status == 429:
                break  # The shared transport already attempted bounded retries.
            sleep(0.5)
            continue
        result["downloaded" if created else "cached"] += 1
        if created:
            sleep(0.25)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    result = backfill_runs(get_settings(), args.start, args.end)
    print(json.dumps(result))
    return int(result["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
