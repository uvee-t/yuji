import unittest
import json
from urllib.parse import urlsplit, parse_qs
from yuji.uber import Place, ride_link

class TestUber(unittest.TestCase):
    def test_explicit_pickup(self):
        a = Place(31.2, 75.6, 'A & B')
        b = Place(31.3, 75.7, 'Station')
        u = urlsplit(ride_link('test', b, a))
        self.assertEqual((u.scheme,u.netloc,u.path), ('https','m.uber.com','/looking'))
        q = parse_qs(u.query)
        self.assertEqual(json.loads(q['pickup'][0])['addressLine1'], 'A & B')
        self.assertEqual(json.loads(q['drop[0]'][0])['latitude'], 31.3)
    def test_current_pickup(self):
        self.assertNotIn('pickup', parse_qs(urlsplit(ride_link('test', Place(1,2,'Station'))).query))
    def test_invalid(self):
        with self.assertRaises(ValueError): Place(91,2,'Station')
        with self.assertRaises(ValueError): ride_link('', Place(1,2,'Station'))
