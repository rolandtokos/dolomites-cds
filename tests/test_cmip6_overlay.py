"""A CMIP6 Folium-térképréteg alapvető tesztjei."""

import unittest
from pathlib import Path

import folium
import pandas as pd

from dashboard.cmip6_overlay import add_cmip6_layer


ROOT = Path(__file__).resolve().parents[1]

DATA_FILE = (
    ROOT
    / "vertex_ai/cmip6/ensemble_results_10_models"
    / "cmip6_ensemble_2027_2031.csv"
)


class TestCMIP6Overlay(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = pd.read_csv(DATA_FILE)

    def test_dataset_size(self):
        self.assertEqual(len(self.data), 500)

        counts = self.data.groupby(
            ["scenario", "year"]
        ).size()

        self.assertEqual(len(counts), 10)
        self.assertTrue((counts == 50).all())

    def test_folium_layer_contains_50_points(self):
        map_object = folium.Map(
            location=[46.2, 11.2],
            zoom_start=8,
        )

        add_cmip6_layer(
            map_object=map_object,
            data=self.data,
            scenario="ssp245",
            year=2027,
            metric_label="Éves átlaghőmérséklet",
        )

        groups = [
            child
            for child in map_object._children.values()
            if isinstance(child, folium.FeatureGroup)
        ]

        self.assertEqual(len(groups), 1)

        markers = [
            child
            for child in groups[0]._children.values()
            if isinstance(child, folium.CircleMarker)
        ]

        self.assertEqual(len(markers), 50)

        # A Folium a terkepek HTML/JavaScript
        # reprezentaciojat is elo tudja allitani.
        html_output = map_object.get_root().render()

        self.assertIn("CMIP6", html_output)

    def test_invalid_scenario_is_rejected(self):
        map_object = folium.Map(
            location=[46.2, 11.2],
            zoom_start=8,
        )

        with self.assertRaises(ValueError):
            add_cmip6_layer(
                map_object=map_object,
                data=self.data,
                scenario="invalid",
                year=2027,
                metric_label="Éves átlaghőmérséklet",
            )


if __name__ == "__main__":
    unittest.main()