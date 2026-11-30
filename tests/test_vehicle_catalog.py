import unittest

from vehicle_catalog import find_vehicle, list_categories, list_makes, list_models


class VehicleCatalogTests(unittest.TestCase):
    def test_categories_exist(self):
        self.assertIn("two_wheeler", list_categories())
        self.assertIn("passenger_car", list_categories())

    def test_bajaj_model_list_contains_requested_examples(self):
        models = list_models("Bajaj", "two_wheeler")
        for expected in ("Pulsar 150", "Pulsar NS200", "Platina 100"):
            self.assertIn(expected, models)

    def test_vehicle_lookup(self):
        result = find_vehicle("Bajaj", "Pulsar NS200", "two_wheeler")
        self.assertEqual(result["make"], "Bajaj")
        self.assertEqual(result["model"], "Pulsar NS200")

    def test_unknown_model_is_not_invented(self):
        self.assertIsNone(find_vehicle("Bajaj", "Pulsar Unknown", "two_wheeler"))


if __name__ == "__main__":
    unittest.main()
