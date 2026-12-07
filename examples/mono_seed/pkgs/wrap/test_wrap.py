import unittest

from wrap import wrap


class WrapTest(unittest.TestCase):
    def test_short_text_is_one_line(self):
        self.assertEqual(wrap("a b c", 20), ["a b c"])


if __name__ == "__main__":
    unittest.main()
