"""Run a reproducible adaptive-neighbourhood national GWR.

The implementation uses a weighted local linear regression and a spatially
sampled cross-validation search for the adaptive neighbour count. It is
intended for the large 0.25-degree grid produced by this project.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from statsmodels.stats.multitest import multipletests
from pyproj import Transformer

from _config_loader import load_config, project_paths


def _project(lon, lat):
    transformer = Transformer.from_crs(
        "EPSG:4326",
        "+proj=aea +lat_1=25 +lat_2=47 +lat_0=35 +lon_0=105 +datum=WGS84 +units=m +no_defs",
        always_xy=True,
    )
    return np.column_stack(transformer.transform(lon, lat))


def _fit_local(xn, yn, d, x0, k):
    bw = max(float(d[-1]), 1.0)
    w = (1.0 - (d / bw) ** 2) ** 2
    w[d > bw] = 0.0
    sw = w.sum()
    swx = np.dot(w, xn)
    swy = np.dot(w, yn)
    swxx = np.dot(w, xn * xn)
    swxy = np.dot(w, xn * yn)
    swyy = np.dot(w, yn * yn)
    den = sw * swxx - swx * swx
    if den <= 1e-10 or sw <= 2:
        return np.nan, np.nan, np.nan, np.nan, np.nan, np.nan
    slope = (sw * swxy - swx * swy) / den
    intercept = (swy - slope * swx) / sw
    sse = swyy - 2 * intercept * swy - 2 * slope * swxy + intercept**2 * sw + 2 * intercept * slope * swx + slope**2 * swxx
    tss = swyy - swy**2 / sw
    r2 = 1.0 - max(sse, 0.0) / tss if tss > 1e-10 else np.nan
    sigma2 = max(sse, 0.0) / max(k - 2, 1)
    se = np.sqrt(max(sigma2 * sw / den, 0.0))
    tvalue = slope / se if se > 0 else np.nan
    fitted = intercept + slope * x0
    residual = np.nan
    return intercept, slope, se, tvalue, r2, fitted


def _cv_bandwidth(coords, x, y, candidates, sample_n=500):
    tree = cKDTree(coords)
    rng = np.random.default_rng(20260819)
    sample = rng.choice(len(y), size=min(sample_n, len(y)), replace=False)
    scores = []
    for k in candidates:
        kk = min(k + 1, len(y))
        dists, inds = tree.query(coords[sample], k=kk)
        errs = []
        for row, target in enumerate(sample):
            ids = inds[row]
            ds = dists[row]
            keep = ids != target
            ids, ds = ids[keep], ds[keep]
            a, b, *_ = _fit_local(x[ids], y[ids], ds, x[target], min(k, len(ids)))
            if np.isfinite(a) and np.isfinite(b):
                errs.append((y[target] - (a + b * x[target])) ** 2)
        scores.append({"k": k, "cv_mse": float(np.mean(errs)) if errs else np.inf, "cv_n": len(errs)})
    return min(scores, key=lambda z: z["cv_mse"]), pd.DataFrame(scores)


def _fit_all(coords, x, y, k):
    tree = cKDTree(coords)
    dists, inds = tree.query(coords, k=min(k, len(y)))
    out = np.full((len(y), 7), np.nan, dtype="float64")
    for start in range(0, len(y), 500):
        stop = min(start + 500, len(y))
        for row, target in enumerate(range(start, stop)):
            ids = inds[target]
            ds = dists[target]
            vals = _fit_local(x[ids], y[ids], ds, x[target], min(k, len(y)))
            out[target, :6] = vals
            out[target, 6] = y[target] - vals[5] if np.isfinite(vals[5]) else np.nan
    p = 2 * (1.0 - np.minimum(1.0, np.abs(out[:, 3]) / 10.0))
    # Exact two-sided t p-values are added below by scipy when available.
    try:
        from scipy.stats import t as student_t
        p = 2 * student_t.sf(np.abs(out[:, 3]), df=max(k - 2, 1))
    except Exception:
        pass
    out = np.column_stack([out, p, multipletests(np.nan_to_num(p, nan=1.0), method="fdr_bh")[1]])
    return out


def run_gwr(*args, **kwargs):
    cfg = load_config()
    paths = project_paths(cfg)
    seasonal = paths["results_root"] / "Seasonal_Data"
    out = paths["results_root"] / "GWR"
    out.mkdir(parents=True, exist_ok=True)
    candidates = [25, 50, 100, 250, 500, 1000]
    summaries = []
    for file in sorted(seasonal.glob("seasonal_grid_*.parquet")):
        df = pd.read_parquet(file).dropna(subset=["O3", "PM25"]).reset_index(drop=True)
        coords = _project(df["lon"].to_numpy(), df["lat"].to_numpy())
        year = int(df["year"].iloc[0])
        season = str(df["season"].iloc[0])
        for model, ycol, xcol in [("PM25_on_O3", "PM25", "O3"), ("O3_on_PM25", "O3", "PM25")]:
            x = df[xcol].to_numpy(float)
            y = df[ycol].to_numpy(float)
            best, cv = _cv_bandwidth(coords, x, y, [k for k in candidates if k < len(y)])
            cv.to_csv(out / f"bandwidth_cv_{year}_{season}_{model}.csv", index=False)
            arr = _fit_all(coords, x, y, int(best["k"]))
            result = df[["lat", "lon", "O3", "PM25"]].copy()
            result["local_intercept"] = arr[:, 0]
            result["local_slope"] = arr[:, 1]
            result["local_se"] = arr[:, 2]
            result["local_t"] = arr[:, 3]
            result["local_r2"] = arr[:, 4]
            result["local_fitted"] = arr[:, 5]
            result["local_residual"] = arr[:, 6]
            result["local_p"] = arr[:, 7]
            result["local_p_fdr"] = arr[:, 8]
            result.to_parquet(out / f"gwr_coefficients_{year}_{season}_{model}.parquet", index=False)
            summaries.append({"year": year, "season": season, "model": model, "n": len(df),
                              "selected_k": int(best["k"]), "cv_mse": best["cv_mse"],
                              "slope_mean": float(np.nanmean(arr[:, 1])),
                              "slope_median": float(np.nanmedian(arr[:, 1])),
                              "slope_sd": float(np.nanstd(arr[:, 1])),
                              "slope_min": float(np.nanmin(arr[:, 1])),
                              "slope_max": float(np.nanmax(arr[:, 1])),
                              "local_r2_mean": float(np.nanmean(arr[:, 4])),
                              "fdr_significant_fraction": float(np.nanmean(arr[:, 8] < 0.05))})
    summary = pd.DataFrame(summaries)
    summary.to_csv(out / "gwr_summary.csv", index=False, encoding="utf-8-sig")
    print(summary.to_string(index=False))
    return summary
if __name__ == "__main__":
    run_gwr()
