"""Moran's I and basic GWR/OLS diagnostic summaries."""
import numpy as np
import pandas as pd
from libpysal.weights import KNN
from esda.moran import Moran
from pyproj import Transformer

from _config_loader import load_config, project_paths


def run_diagnostics(*args, **kwargs):
    cfg = load_config()
    paths = project_paths(cfg)
    root = paths["results_root"]
    out = root / "Diagnostics"
    out.mkdir(parents=True, exist_ok=True)
    transformer = Transformer.from_crs(
        "EPSG:4326",
        "+proj=aea +lat_1=25 +lat_2=47 +lat_0=35 +lon_0=105 +datum=WGS84 +units=m +no_defs",
        always_xy=True,
    )
    rows = []
    for file in sorted((root / "OLS").glob("ols_residuals_*.parquet")):
        df = pd.read_parquet(file).dropna(subset=["residual"])
        x, y = transformer.transform(df["lon"].to_numpy(), df["lat"].to_numpy())
        w = KNN.from_array(np.column_stack([x, y]), k=8)
        w.transform = "r"
        mi = Moran(df["residual"].to_numpy(), w, permutations=99)
        rows.append({"file": file.name, "model_type": "OLS", "morans_i": float(mi.I),
                     "expected_i": float(mi.EI), "p_permutation": float(mi.p_sim), "n": len(df)})
    for file in sorted((root / "GWR").glob("gwr_coefficients_*.parquet")):
        df = pd.read_parquet(file).dropna(subset=["local_residual"])
        x, y = transformer.transform(df["lon"].to_numpy(), df["lat"].to_numpy())
        w = KNN.from_array(np.column_stack([x, y]), k=8)
        w.transform = "r"
        mi = Moran(df["local_residual"].to_numpy(), w, permutations=99)
        rows.append({"file": file.name, "model_type": "GWR", "morans_i": float(mi.I),
                     "expected_i": float(mi.EI), "p_permutation": float(mi.p_sim), "n": len(df)})
    result = pd.DataFrame(rows)
    result.to_csv(out / "morans_i_summary.csv", index=False, encoding="utf-8-sig")
    print(result.to_string(index=False))
    return result


if __name__ == "__main__":
    run_diagnostics()
