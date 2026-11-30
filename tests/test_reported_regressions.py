import unittest
from unittest.mock import MagicMock, patch
from decimal import Decimal
from yuji.location import clean_location, matching_header, preferred_locality
from yuji.voice_io import normalize
from yuji.voice_flow import VoiceFlow
from yuji.blinkit import Product

class ReportedRegressions(unittest.TestCase):
    def test_invalid_pin_not_geocoded(self):
        for t in ('My pin code is 4008.','My pin code is 40000008.'):
            with self.assertRaisesRegex(ValueError,'six digits'): clean_location(t)
        self.assertEqual(clean_location('My PIN code is four zero zero zero zero eight'),'400008')
    def test_location_label_and_duplicate_matches(self):
        rows=['Mumbai Central Mumbai, Maharashtra, India','Mumbai Central Mumbai Central, Mumbai, Maharashtra, India','Mumbai Central railway station building Mumbai Central, Mumbai, Maharashtra, India']
        self.assertEqual(preferred_locality(rows,'Mumbai Central'),rows[0])
        self.assertTrue(matching_header('Mumbai Central, Mumbai',rows[0],'Mumbai Central'))
        self.assertFalse(matching_header('Mumbai, Maharashtra',rows[0],'Mumbai Central'))
        self.assertEqual(normalize('Go with option 1.','choice'),'1')
    def test_checkout_from_verified_cart_no_new_search(self):
        f=VoiceFlow(MagicMock()); f.page=MagicMock(); f.delivery_area=('Mumbai Central','Mumbai Central'); f.resume_expected=(("Whole Wheat Bread",'400 g',1),); f.finish_cart=MagicMock(); f.yes=MagicMock()
        with patch('yuji.voice_flow.DeliveryLocation') as loc, patch('yuji.voice_flow.open_cart'), patch('yuji.voice_flow.cart_items',return_value=[("Whole Wheat Bread",'400 g',1,Decimal('20'))]):
            loc.return_value.verified.return_value=True; f.cart_command('checkout'); f.finish_cart.assert_called_once_with(f.resume_expected); f.yes.assert_not_called()
    def test_payment_pending_blocks_checkout(self):
        f=VoiceFlow(MagicMock()); f.payment_pending=True; f.browser=MagicMock(); f.cart_command('checkout'); f.browser.assert_not_called()
