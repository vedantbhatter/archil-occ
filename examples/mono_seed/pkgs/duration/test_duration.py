import unittest

from duration import parse_duration


class DurationTest(unittest.TestCase):
    def test_hours_and_seconds(self):
        self.assertEqual(parse_duration("2h"), 7200)
        self.assertEqual(parse_duration("45s"), 45)


if __name__ == "__main__":
    unittest.main()
