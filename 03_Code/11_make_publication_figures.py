"""Reproducible A4 landscape 4x4 publication figures for national GWR."""
from pathlib import Path
import json
import string

import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize, TwoSlopeNorm
from mpl_toolkits.axes_grid1.inset_locator import inset_axes
import numpy as np
import pandas as pd
from pyproj import CRS, Transformer

from _config_loader import load_config, project_paths


BOUNDARY = Path(r"F:\陈赛赛工作\论文思路\1\2023年地级\地级.shp")
NATIONAL_BORDER = Path(r"F:\陈赛赛工作\论文思路\1\国界\国家矢量.shp")
NINE_DASH_LINE = Path(r"F:\陈赛赛工作\论文思路\1\九段线\九段线.shp")
YEARS = [2019, 2021, 2023, 2025]
SEASONS = ["spring", "summer", "autumn", "winter"]
MAIN_XLIM = (73, 136)
MAIN_YLIM = (18, 54)
SCS_XLIM = (105, 123)
SCS_YLIM = (3, 18.5)
OFFICIAL_CRS = CRS.from_proj4(
    "+proj=aea +lat_1=25 +lat_2=47 +lat_0=0 +lon_0=105 "
    "+datum=WGS84 +units=m +no_defs"
)
OFFICIAL_TO_WGS84 = Transformer.from_crs(OFFICIAL_CRS, CRS.from_epsg(4326), always_xy=True)
STANDARD_LINE_LAYERS = [
    ("中国国界（含跳绘国界）", "#222222", 0.42),
    ("中国国界线（连续）", "#222222", 0.42),
    ("海岸线（中国）", "#111111", 0.48),
    ("岛礁（中国）", "#222222", 0.38),
    ("岛点（中国）", "#222222", 0.36),
    ("省级界（含跳绘省级界）", "#777777", 0.18),
    ("省级界（连续）", "#777777", 0.18),
]


def edges(values):
    values = np.asarray(values, dtype=float)
    d = np.diff(values)
    return np.r_[values[0] - d[0] / 2, values[:-1] + d / 2, values[-1] + d[-1] / 2]


def grid_values(df, column):
    lats = np.sort(df.lat.unique())
    lons = np.sort(df.lon.unique())
    values = df.pivot(index="lat", columns="lon", values=column).reindex(index=lats, columns=lons).to_numpy(float)
    return lons, lats, values


def decode_standard_lines(path):
    """Decode official TopoJSON line layers into WGS84 coordinate arrays."""
    topo = json.loads(path.read_text(encoding="utf-8"))
    transform = topo.get("transform")
    if transform:
        scale_x, scale_y = transform["scale"]
        trans_x, trans_y = transform["translate"]
    decoded = {}

    def decode_arc(index):
        reverse = index < 0
        key = ~index if reverse else index
        if key not in decoded:
            points = []
            if transform:
                x = y = 0.0
                raw_points = []
                for dx, dy in topo["arcs"][key]:
                    x += dx
                    y += dy
                    raw_points.append((x * scale_x + trans_x, y * scale_y + trans_y))
            else:
                raw_points = [(float(x), float(y)) for x, y in topo["arcs"][key]]
            for px, py in raw_points:
                lon, lat = OFFICIAL_TO_WGS84.transform(px, py)
                points.append((lon, lat))
            decoded[key] = np.asarray(points, dtype=float)
        result = decoded[key]
        return result[::-1] if reverse else result

    lines = []
    for layer_name, color, width in STANDARD_LINE_LAYERS:
        obj = topo["objects"].get(layer_name)
        if not obj:
            continue
        for geometry in obj.get("geometries", []):
            arc_groups = geometry.get("arcs", [])
            if arc_groups and isinstance(arc_groups[0], list):
                arc_groups = [index for group in arc_groups for index in group]
            for arc_index in arc_groups:
                lines.append((decode_arc(arc_index), color, width))
    return lines


def draw_standard_lines(ax, lines):
    for coords, color, width in lines:
        ax.add_collection(LineCollection([coords], colors=[color], linewidths=width,
                                          alpha=0.9, zorder=5, rasterized=True))


def model_label(model):
    return "PM$_{2.5}$ ~ O$_3$" if model == "PM25_on_O3" else "O$_3$ ~ PM$_{2.5}$"


def load_model_data(gwr_root, model):
    frames = []
    for year in YEARS:
        for season in SEASONS:
            path = gwr_root / f"gwr_coefficients_{year}_{season}_{model}.parquet"
            df = pd.read_parquet(path)
            df["year"] = year
            df["season"] = season
            frames.append(df)
    return pd.concat(frames, ignore_index=True)


def make_figure(data, boundary, national_border, nine_dash, model, metric, output_path,
                title, letters, norm, cmap, cbar_label, significance):
    fig, axes = plt.subplots(4, 4, figsize=(11.69, 8.27))
    axes = axes.ravel()
    mesh = None
    for i, (year, season) in enumerate((y, s) for y in YEARS for s in SEASONS):
        ax = axes[i]
        df = data[(data.year == year) & (data.season == season)]
        lons, lats, values = grid_values(df, metric)
        mesh = ax.pcolormesh(edges(lons), edges(lats), np.ma.masked_invalid(values), cmap=cmap, norm=norm,
                             shading="flat", rasterized=True)
        boundary.boundary.plot(ax=ax, color="#777777", linewidth=0.18, alpha=0.78, zorder=5)
        national_border.boundary.plot(ax=ax, color="#222222", linewidth=0.52, alpha=0.95, zorder=6)
        nine_dash.plot(ax=ax, color="#333333", linewidth=0.48, linestyle=(0, (3.2, 2.0)),
                       alpha=0.95, zorder=7)
        if significance:
            sig = df[df.local_p_fdr < 0.05]
            ax.scatter(sig.lon, sig.lat, s=0.22, c="black", alpha=0.50, linewidths=0, rasterized=True)
        # Crop the large low-latitude empty area in the main panel. The South
        # China Sea is retained in a compact inset below.
        ax.set_xlim(*MAIN_XLIM)
        ax.set_ylim(*MAIN_YLIM)
        # Fill the A4 4x4 panel slots. A fixed geographic aspect here creates
        # large horizontal gaps between the four columns.
        ax.set_aspect("auto")
        scs = inset_axes(ax, width="30%", height="30%", loc="lower right",
                         bbox_to_anchor=(0.0, 0.015, 0.985, 0.985),
                         bbox_transform=ax.transAxes, borderpad=0.0)
        scs.pcolormesh(edges(lons), edges(lats), np.ma.masked_invalid(values),
                       cmap=cmap, norm=norm, shading="flat", rasterized=True)
        boundary.boundary.plot(ax=scs, color="#777777", linewidth=0.16, alpha=0.78, zorder=5)
        national_border.boundary.plot(ax=scs, color="#222222", linewidth=0.48, alpha=0.95, zorder=6)
        nine_dash.plot(ax=scs, color="#333333", linewidth=0.48, linestyle=(0, (3.2, 2.0)),
                       alpha=0.95, zorder=7)
        if significance:
            scs_sig = df[df.local_p_fdr < 0.05]
            scs.scatter(scs_sig.lon, scs_sig.lat, s=0.16, c="black", alpha=0.50,
                        linewidths=0, rasterized=True)
        scs.set_xlim(*SCS_XLIM)
        scs.set_ylim(*SCS_YLIM)
        scs.set_aspect("auto")
        scs.set_xticks([])
        scs.set_yticks([])
        scs.patch.set_alpha(0.0)
        for spine in scs.spines.values():
            spine.set_visible(False)
        ax.text(0.02, 0.98, f"({letters[i]}) {year} {season.title()}", transform=ax.transAxes,
                ha="left", va="top", fontsize=8.0, color="black",
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.68, pad=1.2))
        ax.tick_params(labelsize=6, length=2, pad=1)
        ax.grid(True, linewidth=0.18, color="#cccccc", alpha=0.45)
        if i % 4 != 0:
            ax.set_ylabel("")
            ax.set_yticklabels([])
        else:
            ax.set_ylabel("Latitude (°N)", fontsize=7, labelpad=1)
        if i < 12:
            ax.set_xlabel("")
            ax.set_xticklabels([])
        else:
            ax.set_xlabel("Longitude (°E)", fontsize=7, labelpad=1)
    fig.suptitle(title, fontsize=11, y=0.945)
    fig.subplots_adjust(left=0.045, right=0.985, bottom=0.105, top=0.895, wspace=0.025, hspace=0.055)
    cbar = fig.colorbar(mesh, ax=axes.tolist(), orientation="horizontal", fraction=0.025, pad=0.035, aspect=55)
    cbar.set_label(cbar_label, fontsize=8)
    fig.text(0.5, 0.012, "Boundary sources: 2023 prefecture-level SHP; national border SHP; nine-dash-line SHP",
             ha="center", va="bottom", fontsize=5.5, color="#555555")
    cbar.ax.tick_params(labelsize=7, length=2)
    fig.savefig(output_path.with_suffix(".png"), dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(output_path.with_suffix(".pdf"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    cfg = load_config()
    paths = project_paths(cfg)
    gwr_root = paths["results_root"] / "GWR"
    out = paths["figures_root"] / "Publication_A4"
    out.mkdir(parents=True, exist_ok=True)
    boundary = gpd.read_file(BOUNDARY).to_crs("EPSG:4326")
    national_border = gpd.read_file(NATIONAL_BORDER).to_crs("EPSG:4326")
    nine_dash = gpd.read_file(NINE_DASH_LINE).to_crs("EPSG:4326")
    letters = list(string.ascii_lowercase[:16])
    manifest = []

    for model in ["PM25_on_O3", "O3_on_PM25"]:
        data = load_model_data(gwr_root, model)
        slope_limit = float(np.nanquantile(np.abs(data.local_slope), 0.975))
        slope_norm = TwoSlopeNorm(vmin=-slope_limit, vcenter=0, vmax=slope_limit)
        r2_norm = Normalize(vmin=0, vmax=1)
        for metric, suffix, norm, cmap, label, sig in [
            ("local_slope", "coefficient", slope_norm, "RdBu_r", "Local GWR coefficient; black dots: FDR-adjusted p < 0.05", True),
            ("local_r2", "local_R2", r2_norm, "viridis", "Local GWR R²", False),
        ]:
            path = out / f"{model}_A4_4x4_{suffix}"
            make_figure(data, boundary, national_border, nine_dash, model, metric, path,
                        f"National GWR {suffix.replace('_', ' ')}: {model_label(model)}",
                        letters, norm, cmap, label, sig)
            manifest.append({"file_stem": str(path), "model": model, "metric": metric,
                             "layout": "4 rows x 4 columns", "rows": YEARS, "columns": SEASONS,
                             "color_limit_abs": slope_limit if metric == "local_slope" else None,
                             "boundary": str(BOUNDARY),
                             "national_border": str(NATIONAL_BORDER),
                             "nine_dash_line": str(NINE_DASH_LINE),
                             "input_glob": f"gwr_coefficients_*_{model}.parquet"})
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"figures": len(manifest), "output": str(out)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
