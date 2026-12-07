import unittest

from shop import pricing


class PricingTest(unittest.TestCase):
    def test_with_tax_adds_tax(self):
        self.assertEqual(pricing.with_tax(1000), round(1000 * (1 + pricing.tax_rate())))


if __name__ == "__main__":
    unittest.main()
