"""Read-only inventory and sample-metadata inspection."""
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Iterable

import xarray as xr

from _config_loader import load_config, project_paths


def list_source_files(root: Path, patterns: Iterable[str]) -> list[Path]:
    """Return filenames only; do not open or modify source files."""
    files = []
    for pattern in patterns:
        files.extend(root.glob(pattern))
    return sorted(files)


def inspect_sample_metadata(*args, **kwargs):
    config = load_config()
    paths = project_paths(config)
    out = paths["results_root"] / "Data_Inspection"
    out.mkdir(parents=True, exist_ok=True)
    report = {"source_read_only": True, "o3": {}, "pm25": {}, "files": {}}

    o3_root = paths["o3_root"]
    pm_root = paths["pm25_root"]
    report["files"]["o3_top_level"] = [p.name for p in o3_root.iterdir()]
    report["files"]["pm25_top_level"] = [p.name for p in pm_root.iterdir()]

    o3_sample = next(iter((o3_root / "CHAP_O3_D1K_2025_V3").glob("*.nc")))
    with xr.open_dataset(o3_sample, decode_cf=False, mask_and_scale=False) as ds:
        report["o3"] = _dataset_metadata(ds, o3_sample)

    pm_archive = pm_root / "CHAP_PM2.5_D1K_2025_V4.rar"
    unrar = Path(r"D:\WinRAR\UnRAR.exe")
    report["pm25"]["archive"] = str(pm_archive)
    report["pm25"]["archive_exists"] = pm_archive.exists()
    report["pm25"]["unrar_exists"] = unrar.exists()
    if pm_archive.exists() and unrar.exists():
        listing = subprocess.run(
            [str(unrar), "lb", str(pm_archive)],
            capture_output=True,
            text=True,
            encoding="gb18030",
            errors="replace",
            check=True,
        )
        members = [x.strip() for x in listing.stdout.splitlines() if x.strip().endswith(".nc")]
        report["pm25"]["member_count"] = len(members)
        report["pm25"]["first_members"] = members[:5]
        if members:
            with tempfile.TemporaryDirectory(prefix="china_pm25_inspect_") as td:
                subprocess.run(
                    [str(unrar), "e", "-y", str(pm_archive), members[0], td],
                    capture_output=True,
                    check=True,
                )
                sample = Path(td) / Path(members[0]).name
                with xr.open_dataset(sample, decode_cf=False, mask_and_scale=False) as ds:
                    report["pm25"].update(_dataset_metadata(ds, sample))

    with (out / "metadata_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return report


def _dataset_metadata(ds: xr.Dataset, source: Path) -> dict:
    variables = {}
    for name, var in ds.data_vars.items():
        variables[name] = {
            "dims": list(var.dims),
            "dtype": str(var.dtype),
            "attrs": {k: str(v) for k, v in var.attrs.items()},
        }
    return {
        "source": str(source),
        "dimensions": {k: int(v) for k, v in ds.sizes.items()},
        "coordinates": list(ds.coords),
        "variables": variables,
        "global_attrs": {k: str(v) for k, v in ds.attrs.items()},
    }


if __name__ == "__main__":
    inspect_sample_metadata()
