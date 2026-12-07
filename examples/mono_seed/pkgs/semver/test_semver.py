import unittest

from semver import compare, parse


class SemverTest(unittest.TestCase):
    def test_parse_and_compare(self):
        self.assertEqual(parse("1.2.3"), (1, 2, 3))
        self.assertEqual(compare("1.2.3", "1.10.0"), -1)


if __name__ == "__main__":
    unittest.main()
