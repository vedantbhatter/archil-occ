import unittest

from shop.cart import Cart


class CartTest(unittest.TestCase):
    def test_single_item(self):
        cart = Cart()
        cart.add("apple", 100)
        self.assertEqual(cart.subtotal(), 100)


if __name__ == "__main__":
    unittest.main()
