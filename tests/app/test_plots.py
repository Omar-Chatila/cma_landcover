import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from matplotlib.figure import Figure
from rasterio.transform import from_bounds
from shapely.geometry import Point

from app.plots import create_cover_plots
from environmentcma import RangeType


class CoverPlotTests(unittest.TestCase):
    def test_both_modes_render_classes_and_preserve_nodata(self):
        cases = (
            (RangeType.LONG_RANGE, "land_water", [1, 0], [10, 80]),
            (RangeType.LOCAL, "landcover",
             [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100],
             [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100]),
        )
        fixes = gpd.GeoDataFrame(
            geometry=[Point(10, 50), Point(11, 51)], crs="EPSG:4326",
            index=pd.to_datetime(["2026-01-01", "2026-01-03"], utc=True)
        ).to_crs("EPSG:3857")
        collection = SimpleNamespace(trajectories=[SimpleNamespace(id="animal", df=fixes)])
        savefig = Figure.savefig

        for mode, kind, values, codes in cases:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                fixes["terrain"] = [codes[0], codes[-1]]
                root = Path(tmp)
                (root / "landcover").mkdir()
                # Extra cells exercise nodata and unrecognized class handling.
                pixels = np.array([values + [255, 254]], dtype=np.uint8)
                path = root / "landcover" / f"{kind}_animal_10.00_50.00_11.00_51.00.tif"
                with rasterio.open(
                    path, "w", driver="GTiff", width=pixels.shape[1], height=1,
                    count=1, dtype="uint8", crs="EPSG:4326", nodata=255,
                    transform=from_bounds(9.9, 49.9, 11.1, 51.1, pixels.shape[1], 1),
                ) as raster:
                    raster.write(pixels, 1)

                def check_and_save(figure, *args, **kwargs):
                    axes = figure.axes[0]
                    image = axes.images[0]
                    rendered = image.get_array()
                    # Check the data actually passed to Matplotlib: a PNG with
                    # only fixes and a colored legend is insufficient.
                    self.assertEqual(len(values), rendered.count())
                    np.testing.assert_array_equal(rendered.compressed(), np.arange(len(codes)))
                    np.testing.assert_array_equal(np.ma.getmaskarray(rendered)[0, -2:], True)
                    self.assertTrue(np.all(image.to_rgba(rendered)[0, :len(values), 3] == 1))
                    np.testing.assert_allclose(axes.collections[0].get_offsets(), [[10, 50], [11, 51]])
                    timeline = figure.axes[1]
                    segments = timeline.collections[0].get_segments()
                    self.assertEqual(1, len(segments))
                    self.assertEqual(2, segments[0][1, 0] - segments[0][0, 0])
                    np.testing.assert_allclose(
                        timeline.collections[0].get_colors()[0], image.cmap(0)
                    )
                    return savefig(figure, *args, **kwargs)

                with patch.object(Figure, "savefig", autospec=True, side_effect=check_and_save) as save:
                    directory = create_cover_plots(collection, root, mode)
                save.assert_called_once()
                self.assertGreater((directory / "0000_animal.png").stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
