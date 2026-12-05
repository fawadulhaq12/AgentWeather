"""Hour-stratified distribution shift with minimum sample sizes."""
import pandas as pd
from scipy.stats import ks_2samp


def compare(reference, current, *, minimum=30):
    reference, current = pd.Series(reference).dropna(), pd.Series(current).dropna()
    if min(len(reference), len(current)) < minimum:
        return None
    return float(ks_2samp(reference, current).statistic)


def monitor_calendar(store, features, cohort):
    """Record the issued calendar contract under an explicit comparison cohort."""
    columns = ["city_id", "issue_time", "lead_hours", "hour", "day_of_year_sin"]
    rows = features.loc[:, columns].rename(columns={"hour": "local_hour", "day_of_year_sin": "value"}).copy()
    rows["cohort"] = cohort
    rows["source"] = "calendar_v1"
    rows["metric"] = "day_of_year_sin"
    seasons = features[["season_djf", "season_mam", "season_jja", "season_son"]]
    rows["season"] = seasons.idxmax(axis=1).to_numpy()
    store.upsert("feature_monitoring", rows, ["city_id", "issue_time", "lead_hours", "cohort", "metric"])
