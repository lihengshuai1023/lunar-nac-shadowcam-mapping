"""Shared paths for the lunar NAC/ShadowCam experiment programs."""
from __future__ import annotations

import os
from pathlib import Path
import tomllib


class ProjectPaths:
    """Resolve paths relative to the TOML file, without importing imaging libraries."""

    def __init__(self, config: str | Path | None = None):
        location = config or os.environ.get("LUNAR_PROJECT_CONFIG")
        if location is None:
            location = Path(__file__).resolve().parent / "config.toml"
        self.config_file = Path(location).expanduser().resolve()
        if not self.config_file.is_file():
            raise FileNotFoundError(
                f"Configuration not found: {self.config_file}\n"
                "Copy config.example.toml to config.toml and edit its paths."
            )
        with self.config_file.open("rb") as stream:
            data = tomllib.load(stream)
        values = data.get("paths", {})

        def path(name, default):
            value = Path(values.get(name, default)).expanduser()
            if not value.is_absolute():
                value = self.config_file.parent / value
            return value.resolve()

        self.workspace = path("workspace", "workspace")
        self.seed_workspace = path("seed_workspace", "inputs/seed_workspace")
        self.seed_camera_project = path("seed_camera_project", "inputs/seed_camera_project")
        self.raw_cubes = path("raw_cubes", "inputs/calibrated_cubes")
        self.seed_doms = path("seed_doms", "inputs/seed_doms_10m")
        self.nac_dom = path("nac_dom", "inputs/region10km_DOM_1m_float32.tif")
        self.isis_root = path("isis_root", "environment")
        self.isis_data = path("isis_data", "isisdata")
        self.proj_data = self.isis_root / "share/proj"
        self.publish_dir = path("publish_dir", "workspace/published")
        self.export_dir = path("export_dir", "workspace/exports")
        self.rim_screenshot = path("rim_screenshot", "inputs/rim.png")
        self.detail_screenshot = path("detail_screenshot", "inputs/detail.png")
        self.catalog = path("catalog", "inputs/shadowcam_observations.csv")
        self.boundary = path("boundary", "inputs/study_boundary.shp")
        self.data_volume = path("data_volume", "inputs")
        default_font = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
        self.font = str(path("font", default_font))
        runtime = data.get("runtime", {})
        self.projection_workers = int(runtime.get("projection_workers", 2))
        self.profile_input_scenes = int(runtime.get("profile_input_scenes", 8))
        if self.projection_workers < 1 or self.profile_input_scenes < 1:
            raise ValueError("Worker and input-scene counts must be positive.")


_cached = None


def get_paths():
    global _cached
    if _cached is None:
        _cached = ProjectPaths()
    return _cached
