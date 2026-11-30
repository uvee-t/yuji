import unittest
from unittest.mock import patch
import httpx
from yuji.railway import RailRadar, RailRadarError

class RailHttpTests(unittest.TestCase):
    def test_nonretryable_statuses(self):
        for status,code in [(401,'UNAUTHORIZED'),(403,'FORBIDDEN'),(404,'TRAIN_NOT_FOUND'),(404,'LIVE_DATA_UNAVAILABLE'),(422,'TRAIN_NOT_RUNNING'),(429,'TOO_MANY_REQUESTS'),(500,'DB_SCHEMA_ERROR')]:
            with self.subTest(status=status,code=code):
                calls=[]
                def handler(req):
                    calls.append(req)
                    return httpx.Response(status,json={'error':{'code':code,'message':'private raw message'}})
                with RailRadar('test',httpx.MockTransport(handler)) as api, self.assertLogs('uvicorn.error',level='WARNING') as logs:
                    with self.assertRaises(RailRadarError) as ctx: api.live('14617')
                self.assertEqual(len(calls),1)
                self.assertEqual(ctx.exception.code,code)
                self.assertNotIn('private raw message',str(logs.output)+str(ctx.exception))
    def test_monthly_quota(self):
        with RailRadar('test',httpx.MockTransport(lambda r:httpx.Response(429,headers={'X-RateLimit-Remaining-Month':'0'}))) as api:
            with self.assertRaises(RailRadarError) as ctx: api.live('14617')
        self.assertIn('month',ctx.exception.spoken())
    @patch('yuji.railway.time.sleep')
    def test_transient_retry_then_success(self,sleep):
        calls=[]
        def handler(req):
            calls.append(req)
            return httpx.Response(503) if len(calls)==1 else httpx.Response(200,json={'success':True,'data':{'isLive':True}})
        with RailRadar('test',httpx.MockTransport(handler)) as api: self.assertTrue(api.live('14617')['isLive'])
        self.assertEqual(len(calls),2); sleep.assert_called_once_with(1)
    @patch('yuji.railway.time.sleep')
    def test_bounded_retry(self,sleep):
        calls=[]
        def handler(req):
            calls.append(req); return httpx.Response(503)
        with RailRadar('test',httpx.MockTransport(handler)) as api:
            with self.assertRaises(RailRadarError): api.live('14617')
        self.assertEqual(len(calls),2)
    def test_unknown_code_does_not_leak(self):
        with RailRadar('test',httpx.MockTransport(lambda r:httpx.Response(404,json={'error':{'code':'SECRET_VALUE'}}))) as api, self.assertLogs('uvicorn.error',level='WARNING') as logs:
            with self.assertRaises(RailRadarError) as ctx: api.live('14617')
        self.assertEqual(ctx.exception.code,'UNKNOWN'); self.assertNotIn('SECRET_VALUE',str(logs.output))
