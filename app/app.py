from sdk.moveapps_spec import hook_impl
from movingpandas import TrajectoryCollection
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from environmentcma import annotate_study_pickle, RangeType
from app.plots import create_cover_plots
from app.move_apps_patch import (
    apply_moveapps_id_dtype_patch,
    restore_original_dtypes_inplace,
)


apply_moveapps_id_dtype_patch()


class App(object):

    def __init__(self, moveapps_io):
        self.moveapps_io = moveapps_io

    @hook_impl
    def execute(self, data: TrajectoryCollection, config: dict) -> TrajectoryCollection:
        range_type = RangeType(config.get("range_type", "long_range"))
        keep_tiffs = _checkbox(config.get("keepGeoTiffs", False))
        plot = _checkbox(config.get("plot", True))
        with tempfile.TemporaryDirectory(dir=".") as tmp_dir:
            annotated_tcol = annotate_study_pickle(
                trajectories=data,
                output_directory=tmp_dir,
                range_type=range_type,
                resolution=1000,
                add_utm=True,
            )

            if plot:
                plots_directory = create_cover_plots(annotated_tcol, Path(tmp_dir), range_type)
                self._archive(plots_directory, "plots.zip", {".png"})

            if keep_tiffs:
                self._archive(Path(tmp_dir), "tiffs.zip", {".tif", ".tiff"})

            restore_original_dtypes_inplace(data, annotated_tcol)
            return annotated_tcol

    def _archive(self, directory, name, suffixes):
        artifact_path = Path(self.moveapps_io.create_artifacts_file(name))
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(artifact_path, "w", compression=ZIP_DEFLATED) as archive:
            for path in sorted(directory.rglob("*")):
                if path.is_file() and path.suffix.lower() in suffixes:
                    archive.write(path, arcname=path.relative_to(directory))


def _checkbox(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    raise ValueError(f"Expected a checkbox boolean, got {value!r}")
