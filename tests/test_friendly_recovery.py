import unittest
from unittest.mock import MagicMock, patch
from yuji.friendly import live_summary, clock, STAGE_MESSAGES
from yuji.location import matching_header
from yuji.voice_flow import VoiceFlow
from yuji.voice_io import note, session

class FriendlyTests(unittest.TestCase):
    def test_live_example(self):
        data={'isLive':True,'currentLocation':{'stationName':'North Lakhimpur','status':'at-station'},'delayMinutes':0,'nextHalt':{'stationName':'Harmuti'}}
        self.assertEqual(live_summary(data),'Your train is at North Lakhimpur station. It’s running on time. The next stop is Harmuti.')
    def test_no_live_does_not_claim_live(self):
        text=live_summary({'isLive':False,'currentLocation':{'stationName':'Ajhai','status':'departed'},'delayMinutes':29})
        self.assertIn('29 minutes late',text); self.assertIn('not a live update',text)
        self.assertIn('don’t have a delay update',live_summary({}))
    def test_clock(self):
        self.assertEqual(clock('00:10'),'12:10 AM'); self.assertEqual(clock('15:44'),'3:44 PM')
    def test_location_does_not_accept_city_only(self):
        self.assertFalse(matching_header('Delivery in 9 minutes Mumbai Maharashtra India','Mumbai Central','Mumbai'))
    def test_notes_not_spoken(self):
        s=MagicMock(); token=session.set(s)
        try:
            note('internal selector'); s.say.assert_not_called()
            note('internal selector','Friendly update'); s.say.assert_called_once_with('Friendly update')
        finally: session.reset(token)
    def test_no_generic_error(self):
        self.assertIn('product results',STAGE_MESSAGES['search']); self.assertIn('delivery area',STAGE_MESSAGES['location'])
    def test_safe_search_retry(self):
        s=MagicMock(); flow=VoiceFlow(s); flow.page=MagicMock(); flow.delivery_area=('Mumbai Central','Mumbai Central')
        plan={'question':None,'items':[{'query':'milk','requirement':'milk','packs':1}]}
        with patch('yuji.voice_flow.DeliveryLocation') as loc, patch('yuji.voice_flow.Blinkit') as blink,patch('yuji.voice_flow.queries',return_value=['fresh milk']):
            loc.return_value.verified.return_value=True; loc.return_value.header.return_value='Mumbai Central'
            blink.return_value.search.side_effect=[AssertionError('selector'),[],[]]
            flow.shopping('milk',plan)
            self.assertEqual(blink.return_value.search.call_count,3)
            blink.return_value.add.assert_not_called(); self.assertEqual(flow.page.goto.call_count,3)
    def test_failed_add_is_not_retried(self):
        s=MagicMock(); flow=VoiceFlow(s); flow.page=MagicMock(); flow.delivery_area=('Mumbai Central','Mumbai Central'); flow.yes=MagicMock(return_value=True)
        plan={'question':None,'items':[{'query':'milk','requirement':'milk','packs':1}]}
        item=MagicMock(id=1,name='milk',size='1 ltr',price='60')
        with patch('yuji.voice_flow.DeliveryLocation') as loc, patch('yuji.voice_flow.Blinkit') as blink, patch('yuji.voice_flow.select_product',return_value={'id':1}):
            loc.return_value.verified.return_value=True; loc.return_value.header.return_value='Mumbai Central'
            blink.return_value.search.return_value=[item]; blink.return_value.add.return_value=False
            with self.assertRaises(ValueError): flow.shopping('milk',plan)
            blink.return_value.add.assert_called_once(); self.assertTrue(flow.cart_uncertain); self.assertEqual(flow.stage,'add')
    def test_resume_without_cart_plan_checks_live_cart_not_product_search(self):
        flow=VoiceFlow(MagicMock()); flow.page=MagicMock()
        with patch('yuji.voice_flow.DeliveryLocation') as loc, patch('yuji.voice_flow.open_cart') as open_cart:
            loc.return_value.current.return_value=None
            flow.cart_command('checkout'); open_cart.assert_not_called(); self.assertEqual(flow.stage,'location')
