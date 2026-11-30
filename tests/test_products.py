import unittest
from yuji.blinkit import parse_products

class TestProducts(unittest.TestCase):
    def test_snapshot(self):
        snapshot = '''- button "Amul milk":
- button "Showing results for \\"amul milk\\""
- button "17% OFF Milky Mist Pro+ 25 g High Protein Milk 250 ml ₹82 ₹99 ADD":
  - button "ADD"
- button "Amul Gold Full Cream Milk 1 ltr ₹76 ADD":
  - button "ADD"
- button "Amul Gold Full Cream Milk 1 ltr ₹76 ADD":
- button "Amul Shakti Standardised Milk 1 ltr ₹69 ADD":
'''
        items = parse_products(snapshot)
        self.assertEqual(len(items), 3)
        self.assertEqual((items[0].price, items[0].size), ('82', '250 ml'))
        self.assertEqual(items[1].name, 'Amul Gold Full Cream Milk')
        self.assertEqual(items[2].id, 3)

if __name__ == '__main__': unittest.main()
