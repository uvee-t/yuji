import unittest
from yuji.qr import validate_uri

class QRTests(unittest.TestCase):
    uri='upi://pay?pa=test@example&pn=Test&am=96.00&cu=INR&tr=abc'
    def test_valid(self): self.assertEqual(validate_uri(self.uri,96)['am'],'96.00')
    def test_wrong_amount(self):
        with self.assertRaises(ValueError): validate_uri(self.uri,97)
    def test_duplicate(self):
        with self.assertRaises(ValueError): validate_uri(self.uri+'&am=96',96)
    def test_no_reference(self):
        with self.assertRaises(ValueError): validate_uri(self.uri.replace('&tr=abc',''),96)
    def test_other_scheme(self):
        with self.assertRaises(ValueError): validate_uri(self.uri.replace('upi:','https:'),96)
