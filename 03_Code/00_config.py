"""Central configuration loader. This module does not execute analysis."""
from pathlib import Path
import yaml


CODE_ROOT = Path(__file__).resolve().parent


def load_config(path: str | Path = CODE_ROOT / "config.yaml") -> dict:
    with Path(path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def project_paths(config: dict) -> dict[str, Path]:
    return {
        "o3_root": Path(config["paths"]["o3_root"]),
        "pm25_root": Path(config["paths"]["pm25_root"]),
        "results_root": (CODE_ROOT / config["paths"]["results_root"]).resolve(),
        "figures_root": (CODE_ROOT / config["paths"]["figures_root"]).resolve(),
    }
