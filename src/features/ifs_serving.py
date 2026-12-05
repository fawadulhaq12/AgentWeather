"""Build a complete numerical shadow issue strictly from captured forecasts."""
import pandas as pd

from src.features.training_data import WEATHER_INPUTS, weather_design
from src.ingestion.http import IngestionError
from src.ingestion.ifs_runs import ASSUMED_DELAY, cache_ifs_run


def issue_design(settings, origin):
    """Use the same 00 UTC run-selection policy as the retrospective experiment."""
    midnight = origin.floor("D")
    selected = midnight if origin > midnight + ASSUMED_DELAY else midnight - pd.Timedelta(days=1)
    path, first_capture = cache_ifs_run(settings, selected.date())
    keys = pd.DataFrame({"city_id": settings.city_id, "issue_time": origin, "lead_hours": range(1, 25)})
    keys["target_time"] = origin + pd.to_timedelta(keys.lead_hours, unit="h")
    raw = pd.read_parquet(path)
    preview = weather_design(keys, raw, settings.timezone, retrospective=False)
    if len(preview) != 24 or preview[list(WEATHER_INPUTS)].isna().any().any():
        raise IngestionError("The selected IFS capture cannot serve all 24 horizons before issuance")
    return preview, first_capture
