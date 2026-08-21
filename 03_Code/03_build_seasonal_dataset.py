"""Build year-season grid means using the configured calendar-year winter."""
from calendar import monthrange
from datetime import date
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd
from tqdm import tqdm

from _config_loader import load_config, project_paths
from utils.io_utils import block_mean, open_daily_dataset


def build_seasonal_dataset(*args, **kwargs):
    cfg = load_config()
    paths = project_paths(cfg)
    out = paths["results_root"] / "Seasonal_Data"
    out.mkdir(parents=True, exist_ok=True)
    years = cfg["analysis"]["years"]
    seasons = cfg["analysis"]["seasons"]
    min_fraction = cfg["analysis"]["seasonal_valid_day_fraction"]
    block = round(cfg["analysis"]["target_resolution_deg"] / 0.01)
    records = []

    for year in years:
        for season, months in seasons.items():
            sums = {"O3": None, "PM25": None}
            counts = {"O3": None, "PM25": None}
            lat2 = lon2 = None
            total_days = sum(monthrange(year, m)[1] for m in months)
            with tempfile.TemporaryDirectory(prefix=f"china_daily_{year}_{season}_") as td:
                temp_dir = Path(td)
                for month in months:
                    for day in tqdm(range(1, monthrange(year, month)[1] + 1),
                                    desc=f"{year}-{season}-{month:02d}", leave=False):
                        daily = {}
                        try:
                            for pollutant, root, var in [
                                ("O3", paths["o3_root"], "O3"),
                                ("PM25", paths["pm25_root"], "PM2.5"),
                            ]:
                                with open_daily_dataset(root, year, month, day, pollutant, temp_dir) as ds:
                                    data = ds[var].values.astype("float32")
                                    lat = ds["lat"].values
                                    lon = ds["lon"].values
                                daily[pollutant] = block_mean(data, lat, lon, block)
                            if lat2 is None:
                                _, _, lat2, lon2 = daily["O3"]
                                for p in sums:
                                    sums[p] = np.zeros_like(daily[p][0], dtype="float64")
                                    counts[p] = np.zeros_like(daily[p][1], dtype="int32")
                            for p in sums:
                                mean, count, _, _ = daily[p]
                                sums[p] += np.nan_to_num(mean, nan=0.0)
                                counts[p] += (count > 0)
                        except Exception as exc:
                            records.append({"year": year, "season": season, "date": f"{year}-{month:02d}-{day:02d}", "status": "error", "error": repr(exc)})

            valid = (counts["O3"] >= total_days * min_fraction) & (counts["PM25"] >= total_days * min_fraction)
            o3_mean = np.divide(sums["O3"], counts["O3"], out=np.full(sums["O3"].shape, np.nan), where=counts["O3"] > 0)
            pm_mean = np.divide(sums["PM25"], counts["PM25"], out=np.full(sums["PM25"].shape, np.nan), where=counts["PM25"] > 0)
            yy, xx = np.meshgrid(lat2, lon2, indexing="ij")
            frame = pd.DataFrame({
                "lat": yy.ravel(), "lon": xx.ravel(), "O3": o3_mean.ravel(), "PM25": pm_mean.ravel(),
                "O3_valid_days": counts["O3"].ravel(), "PM25_valid_days": counts["PM25"].ravel(),
                "year": year, "season": season, "total_days": total_days,
            })
            frame.loc[~valid.ravel(), ["O3", "PM25"]] = np.nan
            frame.to_parquet(out / f"seasonal_grid_{year}_{season}.parquet", index=False)
            records.append({"year": year, "season": season, "status": "ok", "total_days": total_days,
                            "grid_cells": int(valid.size), "complete_cells": int(valid.sum())})
    pd.DataFrame(records).to_csv(out / "seasonal_build_log.csv", index=False, encoding="utf-8-sig")
    return records


if __name__ == "__main__":
    build_seasonal_dataset()
