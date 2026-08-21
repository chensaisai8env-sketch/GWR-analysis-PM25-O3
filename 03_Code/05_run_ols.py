"""Run global OLS baseline and reverse model."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import statsmodels.api as sm

from _config_loader import load_config, project_paths


def run_ols(*args, **kwargs):
    cfg = load_config()
    paths = project_paths(cfg)
    seasonal = paths["results_root"] / "Seasonal_Data"
    out = paths["results_root"] / "OLS"
    out.mkdir(parents=True, exist_ok=True)
    summaries = []
    for file in sorted(seasonal.glob("seasonal_grid_*.parquet")):
        df = pd.read_parquet(file).dropna(subset=["O3", "PM25"])
        if df.empty:
            continue
        year = int(df["year"].iloc[0])
        season = str(df["season"].iloc[0])
        for name, ycol, xcol in [("PM25_on_O3", "PM25", "O3"), ("O3_on_PM25", "O3", "PM25")]:
            X = sm.add_constant(df[[xcol]].astype(float), has_constant="add")
            y = df[ycol].astype(float)
            model = sm.OLS(y, X, missing="drop").fit()
            n = int(model.nobs)
            k = int(len(model.params))
            aicc = float(model.aic + (2 * k * (k + 1)) / max(n - k - 1, 1))
            summaries.append({
                "year": year, "season": season, "model": name, "n": n,
                "intercept": float(model.params["const"]),
                "slope": float(model.params[xcol]),
                "slope_se": float(model.bse[xcol]),
                "slope_p": float(model.pvalues[xcol]),
                "slope_ci_low": float(model.conf_int().loc[xcol, 0]),
                "slope_ci_high": float(model.conf_int().loc[xcol, 1]),
                "r2": float(model.rsquared), "adj_r2": float(model.rsquared_adj),
                "rmse": float(np.sqrt(np.mean(model.resid ** 2))),
                "mae": float(np.mean(np.abs(model.resid))), "aic": float(model.aic), "aicc": aicc,
            })
            residual = df[["lat", "lon", "O3", "PM25"]].copy()
            residual["fitted"] = model.fittedvalues
            residual["residual"] = model.resid
            residual.to_parquet(out / f"ols_residuals_{year}_{season}_{name}.parquet", index=False)
    result = pd.DataFrame(summaries)
    result.to_csv(out / "ols_summary.csv", index=False, encoding="utf-8-sig")
    print(result.to_string(index=False))
    return result


if __name__ == "__main__":
    run_ols()
