import unittest
from hollow_watch import checkin
from hollow_watch.detector import POWER, HEAT, classify, minutes_to_limit, slope


class DetectorTests(unittest.TestCase):
    def test_slope_of_line(self):
        self.assertAlmostEqual(slope([10, 8, 6, 4]), -2.0)

    def test_flat_is_stable(self):
        self.assertEqual(classify([90] * 12, POWER), "Stable")

    def test_falling_power_gives_eta(self):
        vals = [90 - 2 * i for i in range(12)]          # 90 down to 68
        self.assertAlmostEqual(minutes_to_limit(vals, POWER), 14.0)
        self.assertEqual(classify(vals, POWER), "Imminent")

    def test_below_limit_is_failed(self):
        self.assertEqual(classify([60, 50, 39], POWER), "Failed")

    def test_rising_heat(self):
        vals = [30 + 0.2 * i for i in range(12)]
        self.assertIn(classify(vals, HEAT), ("Watch", "Warning", "Imminent"))

    def test_rising_power_is_not_a_threat(self):
        self.assertEqual(classify([50 + i for i in range(12)], POWER), "Stable")


class CheckinTests(unittest.TestCase):
    def test_roundtrip(self):
        people = [{"name": "Mum", "level": 2, "state": "safe", "minute": 5}]
        self.assertEqual(checkin.import_code(checkin.export_code(people)), people)

    def test_import_drops_unknown_fields(self):
        code = checkin.export_code([{"name": "A", "level": 1, "evil": "x", "state": "bogus"}])
        self.assertEqual(checkin.import_code(code)[0]["state"], "unknown")
        self.assertNotIn("evil", checkin.import_code(code)[0])


if __name__ == "__main__":
    unittest.main()
