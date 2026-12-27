"""Render CMA cover rasters and observed fixes without a display server."""

import re

import numpy as np
import rasterio
from matplotlib import dates as mdates
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from rasterio.plot import plotting_extent

from environmentcma import RangeType
from environmentcma.landcover import landcover_classes, land_water_classes


def create_cover_plots(collection, output_directory, range_type):
    plots_directory = output_directory / "plots"
    plots_directory.mkdir(parents=True, exist_ok=True)
    long_range = range_type == RangeType.LONG_RANGE
    classes = land_water_classes if long_range else landcover_classes
    colors = (["#d9cf9c", "#3279b7"] if long_range else
              ["#006400", "#ffbb22", "#ffff4c", "#f096ff", "#fa0000",
               "#b4b4b4", "#f0f0f0", "#0064c8", "#0096a0", "#00cf75", "#fae6a0"])
    codes = list(classes)
    cmap = ListedColormap(colors)
    norm = BoundaryNorm(np.arange(len(codes) + 1) - 0.5, len(codes))

    for index, trajectory in enumerate(collection.trajectories):
        # CMA names each raster using the sanitized ID and geographic bounds.
        identifier = re.sub(r"[^A-Za-z0-9._-]+", "_", str(trajectory.id)).strip("._") or "trajectory"
        bounds = trajectory.df.to_crs("EPSG:4326").total_bounds
        kind = "land_water" if long_range else "landcover"
        name = f"{kind}_{identifier}_" + "_".join(f"{v:.2f}" for v in bounds)
        with rasterio.open(output_directory / "landcover" / f"{name}.tif") as raster:
            scale = min(1, 1500 / max(raster.width, raster.height))
            values = raster.read(1, masked=True, out_shape=(max(1, int(raster.height * scale)), max(1, int(raster.width * scale))))
            # Natural Earth rasters store 0=water, 1=land before CMA remapping.
            if long_range:
                values = np.ma.where(values == 1, 10, np.ma.where(values == 0, 80, values))
            classified = np.ma.masked_all(values.shape, dtype=np.uint8)
            # Masked boolean indexing propagates the target's existing mask,
            # leaving even matched cells invisible. Use ordinary boolean
            # indices and exclude source nodata explicitly.
            valid = ~np.ma.getmaskarray(values)
            for category, code in enumerate(codes):
                classified[valid & (values.data == code)] = category
            fixes = trajectory.df.to_crs(raster.crs)
            figure = Figure(figsize=(10, 9), layout="constrained")
            FigureCanvasAgg(figure)
            axes, timeline = figure.subplots(2, 1, gridspec_kw={"height_ratios": [5, 1]})
            axes.imshow(classified, extent=plotting_extent(raster), cmap=cmap, norm=norm, interpolation="nearest")
            axes.scatter(fixes.geometry.x, fixes.geometry.y, s=6, c="black", label="Observed fixes")
            axes.set(title=str(trajectory.id), xlabel=f"X ({raster.crs})", ylabel=f"Y ({raster.crs})")
            handles = [Patch(color=color, label=classes[code]) for code, color in zip(codes, colors)]
            handles += [axes.collections[-1]]
            axes.legend(handles=handles, loc="upper left", bbox_to_anchor=(1, 1))
            _draw_cover_timeline(timeline, trajectory.df, dict(zip(codes, colors)))
            figure.savefig(plots_directory / f"{index:04d}_{identifier}.png", dpi=150)
            figure.clear()
    return plots_directory


def _draw_cover_timeline(axes, fixes, colors):
    fixes = fixes.sort_index()
    times = mdates.date2num(fixes.index.to_pydatetime())
    # CMA annotations use the common terrain column in both range modes.
    point_colors = [colors.get(code, "#888888") for code in fixes["terrain"]]
    segments = [((start, 0), (end, 0)) for start, end in zip(times[:-1], times[1:])]
    axes.add_collection(LineCollection(segments, colors=point_colors[:-1], linewidths=14))
    axes.scatter(times, np.zeros(len(times)), c=point_colors, edgecolors="black",
                 linewidths=0.4, s=12, zorder=3)
    locator = mdates.AutoDateLocator(tz=fixes.index.tz)
    axes.xaxis.set_major_locator(locator)
    axes.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, tz=fixes.index.tz))
    axes.autoscale_view()
    axes.set_ylim(-1, 1)
    axes.set_yticks([])
    zone = str(fixes.index.tz) if fixes.index.tz is not None else "input timestamps"
    axes.set(xlabel=f"Time ({zone})", title="Land cover between fixes (class of preceding fix)")
    axes.grid(axis="x", alpha=0.2)
