import unittest
from decimal import Decimal
from yuji.payment import bill_from_text

class BillTests(unittest.TestCase):
    def test_observed_cart(self):
        text='Bill details\nItems total\n₹76\nDelivery charge\n₹35\nHandling charge\n₹6\nGrand total\n₹117\nTOTAL\nProceed'
        self.assertEqual(bill_from_text(text)['Grand total'], Decimal('117'))
    def test_ambiguous_total(self):
        self.assertNotIn('Grand total',bill_from_text('Grand total\n₹117\nGrand total\n₹103'))
