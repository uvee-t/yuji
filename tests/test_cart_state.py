import unittest
from yuji.cart_state import cart_items, matches_cart

class CartTests(unittest.TestCase):
    def test_observed(self):
        text='My Cart\nShipment of 1 item\nAmul Gold Full Cream Milk\n1 ltr\n₹76\nU\n1\n5\nBill details'
        rows=cart_items(text)
        self.assertTrue(matches_cart(rows,[('Amul Gold Full Cream Milk','1 ltr',1)]))
        self.assertFalse(matches_cart(rows,[('Amul Gold Full Cream Milk','1 ltr',2)]))
    def test_unknown(self):
        with self.assertRaises(ValueError): cart_items('My Cart\nBill details')
    def test_extra(self):
        text='My Cart\nShipment of 2 items\nMilk\n1 ltr\n₹76\nU\n1\n5\nBread\n1 pc\n₹40\nU\n1\n5\nBill details'
        self.assertFalse(matches_cart(cart_items(text),[('Milk','1 ltr',1)]))
