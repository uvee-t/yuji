import unittest
import httpx
from yuji.railway import RailRadar, journey_date, number

class RailTests(unittest.TestCase):
    def test_endpoints(self):
        seen=[]
        def handler(req):
            self.assertEqual(req.headers['Authorization'],'Bearer test')
            seen.append(req.url.path)
            return httpx.Response(200,json={'success':True,'data':[]})
        with RailRadar('test',httpx.MockTransport(handler)) as api:
            api.stations('Delhi'); api.stations('Delhi'); api.trains('Malwa'); api.between('PGW','NDLS','2026-12-01'); api.schedule('12919'); api.live('12919'); api.board('PGW')
        self.assertEqual(seen,['/v1/lookup/search/stations','/v1/lookup/search/trains','/v1/trains/between/PGW/NDLS','/v1/trains/12919','/v1/trains/12919/live','/v1/stations/PGW/live'])
    def test_errors(self):
        with RailRadar('test',httpx.MockTransport(lambda r:httpx.Response(429))) as api:
            with self.assertRaisesRegex(RuntimeError,'quota'): api.live('12919')
    def test_validation(self):
        with self.assertRaises(ValueError): number('../x')
        with self.assertRaises(ValueError): journey_date('2026-02-30')
