import unittest

from shop.inventory import Inventory


class InventoryTest(unittest.TestCase):
    def test_remove(self):
        inv = Inventory({"apple": 3})
        inv.remove("apple", 2)
        self.assertEqual(inv.available("apple"), 1)

    def test_remove_too_many(self):
        with self.assertRaises(ValueError):
            Inventory({"apple": 1}).remove("apple", 2)


if __name__ == "__main__":
    unittest.main()
