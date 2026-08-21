"""Create publication-quality national GWR grid maps and export plot data."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm, Normalize

from _config_loader import load_config, project_paths


BOUNDARY = Path(r"F:\陈赛赛工作\论文思路\1\2023年地级\地级.shp")


def _edges(values):
    values = np.asarray(values, dtype=float)
    if len(values) == 1:
        return np.array([values[0] - 0.125, values[0] + 0.125])
    d = np.diff(values)
    return np.r_[values[0] - d[0] / 2, values[:-1] + d / 2, values[-1] + d[-1] / 2]


def _grid_arrays(df, column):
    lats = np.sort(df["lat"].unique())
    lons = np.sort(df["lon"].unique())
    table = df.pivot(index="lat", columns="lon", values=column).reindex(index=lats, columns=lons)
    return lons, lats, table.to_numpy(float)


def _plot_panel(ax, df, column, cmap, norm, boundary, title, show_sig=False):
    lons, lats, values = _grid_arrays(df, column)
    masked = np.ma.masked_invalid(values)
    mesh = ax.pcolormesh(_edges(lons), _edges(lats), masked, cmap=cmap, norm=norm, shading="flat", rasterized=True)
    boundary.boundary.plot(ax=ax, color="#777777", linewidth=0.22, alpha=0.75)
    if show_sig:
        sig = df[df["local_p_fdr"] < 0.05]
        ax.scatter(sig["lon"], sig["lat"], s=0.35, c="black", alpha=0.55, linewidths=0, rasterized=True)
    ax.set_xlim(73, 136)
    ax.set_ylim(3, 54)
    ax.set_aspect(1.25)
    ax.set_title(title, fontsize=10, pad=4)
    ax.set_xlabel("Longitude (°E)", fontsize=8)
    ax.set_ylabel("Latitude (°N)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(True, linewidth=0.25, color="#cccccc", alpha=0.45)
    return mesh


def _model_label(model):
    return "PM$_{2.5}$ ~ O$_3$" if model == "PM25_on_O3" else "O$_3$ ~ PM$_{2.5}$"


def run_plotting(*args, **kwargs):
    cfg = load_config()
    paths = project_paths(cfg)
    gwr_root = paths["results_root"] / "GWR"
    fig_root = paths["figures_root"] / "National_GWR"
    data_root = paths["figures_root"] / "Figure_Data"
    fig_root.mkdir(parents=True, exist_ok=True)
    data_root.mkdir(parents=True, exist_ok=True)
    boundary = gpd.read_file(BOUNDARY).to_crs("EPSG:4326")
    years = cfg["analysis"]["years"]
    seasons = list(cfg["analysis"]["seasons"].keys())
    all_data = []
    manifest = []

    for model in ["PM25_on_O3", "O3_on_PM25"]:
        files = sorted(gwr_root.glob(f"gwr_coefficients_*_{model}.parquet"))
        frames = []
        for file in files:
            df = pd.read_parquet(file)
            stem = file.stem.replace("gwr_coefficients_", "").replace(f"_{model}", "")
            year, season = stem.split("_", 1)
            df["year"] = int(year)
            df["season"] = season
            df["model"] = model
            frames.append(df)
        combined = pd.concat(frames, ignore_index=True)
        all_data.append(combined)
        combined.to_parquet(data_root / f"{model}_all_grid_data.parquet", index=False)
        combined.to_csv(data_root / f"{model}_all_grid_data.csv", index=False, encoding="utf-8-sig")

        slope_limit = float(np.nanquantile(np.abs(combined["local_slope"]), 0.975))
        slope_norm = TwoSlopeNorm(vmin=-slope_limit, vcenter=0, vmax=slope_limit)
        r2_norm = Normalize(vmin=0, vmax=1)

        for metric, cmap, norm, label, suffix, sig in [
            ("local_slope", "RdBu_r", slope_norm, "Local regression coefficient", "coefficient", True),
            ("local_r2", "viridis", r2_norm, "Local R²", "local_r2", False),
        ]:
            for season in seasons:
                fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.8), constrained_layout=True)
                axes = axes.ravel()
                mesh = None
                for ax, year in zip(axes, years):
                    df = combined[(combined["year"] == year) & (combined["season"] == season)].copy()
                    mesh = _plot_panel(ax, df, metric, cmap, norm, boundary,
                                       f"{year} {season.title()}", show_sig=sig)
                for ax in axes[len(years):]:
                    ax.set_visible(False)
                fig.suptitle(f"National GWR {label}: {_model_label(model)}", fontsize=13)
                cbar = fig.colorbar(mesh, ax=axes.tolist(), orientation="horizontal", fraction=0.035, pad=0.04)
                cbar.set_label(label + ("; black dots: FDR-adjusted p < 0.05" if sig else ""), fontsize=9)
                base = fig_root / f"{model}_{suffix}_by_{season}"
                fig.savefig(str(base) + ".png", dpi=300, bbox_inches="tight")
                fig.savefig(str(base) + ".pdf", bbox_inches="tight")
                plt.close(fig)
                manifest.append({"figure": str(base), "model": model, "comparison": "year", "season": season,
                                 "value": metric, "color_limit_abs": slope_limit if metric == "local_slope" else None})

            for year in years:
                fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.8), constrained_layout=True)
                axes = axes.ravel()
                mesh = None
                for ax, season in zip(axes, seasons):
                    df = combined[(combined["year"] == year) & (combined["season"] == season)].copy()
                    mesh = _plot_panel(ax, df, metric, cmap, norm, boundary,
                                       f"{year} {season.title()}", show_sig=sig)
                fig.suptitle(f"National GWR {label}: {_model_label(model)} ({year})", fontsize=13)
                cbar = fig.colorbar(mesh, ax=axes.tolist(), orientation="horizontal", fraction=0.035, pad=0.04)
                cbar.set_label(label + ("; black dots: FDR-adjusted p < 0.05" if sig else ""), fontsize=9)
                base = fig_root / f"{model}_{year}_{suffix}_seasons"
                fig.savefig(str(base) + ".png", dpi=300, bbox_inches="tight")
                fig.savefig(str(base) + ".pdf", bbox_inches="tight")
                plt.close(fig)
                manifest.append({"figure": str(base), "model": model, "comparison": "season", "year": year,
                                 "value": metric, "color_limit_abs": slope_limit if metric == "local_slope" else None})

    manifest_path = fig_root / "figure_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Created {len(manifest)} figures")
    print(f"Plot data: {data_root}")
    return manifest


def plot_results(*args, **kwargs):
    raise NotImplementedError


if __name__ == "__main__":
    run_plotting()
