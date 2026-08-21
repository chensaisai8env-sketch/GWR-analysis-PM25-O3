"""Read-only input and result-writing helpers."""
from datetime import date
from pathlib import Path
import subprocess
import tempfile
import zipfile

import numpy as np
import xarray as xr


UNRAR = Path(r"D:\WinRAR\UnRAR.exe")


def source_member(year: int, month: int, day: int, pollutant: str):
    tag = date(year, month, day).strftime("%Y%m%d")
    if pollutant == "O3":
        return f"CHAP_O3_D1K_{tag}_V3.nc"
    if pollutant == "PM25":
        return f"CHAP_PM2.5_D1K_{tag}_V4.nc"
    raise ValueError(pollutant)


def _archive_path(root: Path, year: int, pollutant: str) -> Path:
    if pollutant == "O3":
        return root / (f"CHAP_O3_D1K_{year}_V3" if year == 2025 else f"CHAP_O3_D1K_{year}_V3.zip")
    return root / f"CHAP_PM2.5_D1K_{year}_V4.rar"


def open_daily_dataset(root: Path, year: int, month: int, day: int, pollutant: str, temp_dir: Path):
    member = source_member(year, month, day, pollutant)
    archive = _archive_path(root, year, pollutant)
    if pollutant == "O3" and archive.is_dir():
        return xr.open_dataset(archive / member, mask_and_scale=True)
    extracted = temp_dir / member
    existing = next(temp_dir.rglob(member), None)
    if existing is not None:
        extracted = existing
    if not extracted.exists():
        if pollutant == "O3":
            with zipfile.ZipFile(archive) as zf:
                matches = [n for n in zf.namelist() if Path(n).name == member]
                if len(matches) != 1:
                    raise FileNotFoundError(f"Expected one O3 member named {member}, found {matches[:5]}")
                zf.extract(matches[0], temp_dir)
        else:
            if not UNRAR.exists():
                raise FileNotFoundError(f"UnRAR not found: {UNRAR}")
            subprocess.run([str(UNRAR), "e", "-y", str(archive), f"*{member}", str(temp_dir)], check=True,
                           capture_output=True)
        extracted = next(temp_dir.rglob(member), None)
        if extracted is None:
            raise FileNotFoundError(f"Extraction did not produce {member}")
    return xr.open_dataset(extracted, mask_and_scale=True)


def block_mean(values: np.ndarray, lat: np.ndarray, lon: np.ndarray, block: int = 25):
    """Aggregate 0.01 degree arrays to 0.25 degree blocks, trimming edges."""
    a = np.asarray(values, dtype="float32")
    nlat = (a.shape[0] // block) * block
    nlon = (a.shape[1] // block) * block
    a = a[:nlat, :nlon]
    reshaped = a.reshape(nlat // block, block, nlon // block, block)
    valid = np.isfinite(reshaped)
    count = valid.sum(axis=(1, 3)).astype("int16")
    total = np.nansum(reshaped, axis=(1, 3), dtype="float64")
    mean = np.divide(total, count, out=np.full(total.shape, np.nan), where=count > 0).astype("float32")
    lat2 = lat[:nlat].reshape(nlat // block, block).mean(axis=1)
    lon2 = lon[:nlon].reshape(nlon // block, block).mean(axis=1)
    return mean, count, lat2, lon2
