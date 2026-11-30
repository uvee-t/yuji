import asyncio, os, unittest, threading, time, json
from decimal import Decimal
from unittest.mock import MagicMock, patch
from yuji.device_location import Fix, reverse, saved_match
from yuji.voice_flow import VoiceFlow
from yuji.uber import Place
from server import Session

@patch.dict(os.environ,{"YUJI_DEVICE_LOCATION":"true"})
class DeviceTests(unittest.TestCase):
    def test_fix_validation(self):
        self.assertEqual(Fix.parse({'latitude':19,'longitude':72,'accuracy':20}),Fix(19,72,20))
        for data in (None,{}, {'latitude':True,'longitude':72,'accuracy':20}, {'latitude':91,'longitude':72,'accuracy':20}, {'latitude':19,'longitude':float('nan'),'accuracy':20}, {'latitude':19,'longitude':72,'accuracy':501}):
            self.assertIsNone(Fix.parse(data))
    def test_reverse_uses_actual_coordinates(self):
        c=MagicMock(); c.get.return_value.json.return_value={'results':[{'country_code':'in','suburb':'Example locality','city':'Example city','postcode':'123456','state':'Example state','formatted':'Example address'}]}
        with patch.dict(os.environ,{'GEOAPIFY_API_KEY':'test'}):
            result=reverse(Fix(19,72,20),c)
        self.assertIn('Example locality',result['query']); self.assertEqual(c.get.call_args.kwargs['params']['lat'],19)
    def test_saved_address_unique_and_precise(self):
        c=MagicMock(); a=('Home','Building A, city'); b=('Work','Building B, city')
        def row(lat): return {'results':[{'lat':lat,'lon':72,'country_code':'in','result_type':'building','rank':{'confidence':.95}}]}
        c.get.return_value.json.side_effect=[row(19.0001),row(19.1)]
        with patch.dict(os.environ,{'GEOAPIFY_API_KEY':'test'}):
            self.assertEqual(saved_match([a,b],Fix(19,72,20),c),a)
            c.get.return_value.json.side_effect=[row(19),row(19)]
            self.assertIsNone(saved_match([a,b],Fix(19,72,20),c))
            self.assertIsNone(saved_match([a,b],Fix(19,72,120),c))
    def test_location_token_and_expiry(self):
        s=Session(asyncio.new_event_loop()); s.emit=MagicMock(); out=[]
        worker=threading.Thread(target=lambda:out.append(s.request_location())); worker.start()
        until=time.monotonic()+2
        while not s.location_id and time.monotonic()<until: time.sleep(.005)
        tok=s.location_id; self.assertTrue(tok)
        pos={'latitude':19,'longitude':72,'accuracy':20}
        s.accept_location({'id':'wrong','position':pos}); self.assertTrue(worker.is_alive())
        s.accept_location({'id':tok,'position':pos}); worker.join(1)
        self.assertEqual(out,[Fix(19,72,20)]); self.assertIsNone(s.location_id)
        s.accept_location({'id':tok,'position':pos}); self.assertTrue(s.location_answers.empty()); s.loop.close()
    def test_denied_location_falls_back(self):
        s=MagicMock(); s.request_location.return_value=None; f=VoiceFlow(s)
        self.assertIsNone(f.device_location()); self.assertIsNone(f.device_location()); s.request_location.assert_called_once()
    def test_blinkit_receives_location_only_in_its_origin(self):
        f=VoiceFlow(MagicMock()); f.fix=Fix(19,72,20); f.context=MagicMock(); f.share_blinkit_fix()
        f.context.grant_permissions.assert_called_once_with(['geolocation'],origin='https://blinkit.com')
        f.context.set_geolocation.assert_called_once_with({'latitude':19,'longitude':72,'accuracy':20})
        f.clear_blinkit_fix(); f.context.clear_permissions.assert_called_once(); f.context.set_geolocation.assert_called_with(None)
    def test_uber_current_uses_fix_and_explicit_pickup_does_not(self):
        s=MagicMock(); s.request_location.return_value=Fix(19,72,20); f=VoiceFlow(s); f.http=MagicMock()
        with patch('yuji.voice_flow.reverse',return_value={'label':'Current position','query':'Area','city':'City'}),patch('yuji.voice_flow.geocode',return_value=[Place(20,73,'Destination')]),patch('yuji.voice_flow.choose_entity',return_value=0),patch.dict(os.environ,{'UBER_CLIENT_ID':'demo'}):
            f.uber({'destination':'Destination'}); url=s.emit.call_args.kwargs['url']; self.assertIn('pickup=',url); self.assertIn('Current+position',url)
        g=VoiceFlow(MagicMock()); g.http=MagicMock()
        with patch('yuji.voice_flow.geocode',return_value=[Place(20,73,'Place')]),patch('yuji.voice_flow.choose_entity',return_value=0),patch.dict(os.environ,{'UBER_CLIENT_ID':'demo'}):
            g.uber({'destination':'Destination','pickup':'Explicit place'}); g.s.request_location.assert_not_called()
    def test_checkout_single_approval_and_recheck(self):
        f=VoiceFlow(MagicMock()); p=f.page=MagicMock(); text='Delivering to Home, building A\nProceed To Pay'; p.locator.return_value.inner_text.return_value=text
        expected=[('Bread','400 g',1)]; bill={'Items total':Decimal('20'),'Delivery charge':Decimal('0'),'Handling charge':Decimal('0'),'Grand total':Decimal('20')}; f.yes=MagicMock(return_value=True)
        def exact(_,label):
            x=MagicMock(); x.is_visible.return_value=(label=='Proceed To Pay'); return x
        with patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[('Bread','400 g',1,Decimal('20'))]),patch('yuji.voice_flow.exact',side_effect=exact),patch('yuji.voice_flow.Checkout') as checkout,patch('yuji.voice_flow.unique_click') as click,patch.dict(os.environ,{'YUJI_ENABLE_PAYMENT':'false'}):
            checkout.return_value.bill.return_value=bill; f.finish_cart(expected)
            f.yes.assert_called_once(); self.assertIn('20 rupees',f.yes.call_args.args[0]); self.assertEqual(checkout.return_value.bill.call_count,2); click.assert_not_called(); self.assertEqual(f.outcome,'cart_verified')
            checkout.return_value.bill.side_effect=[bill,dict(bill, **{'Items total':Decimal('21'),'Grand total':Decimal('21')})]; f.outcome='incomplete'; f.finish_cart(expected); click.assert_not_called(); self.assertEqual(f.outcome,'incomplete')
    def test_gps_sets_location_before_search_without_voice_question(self):
        from yuji.blinkit import Product
        f=VoiceFlow(MagicMock()); f.page=MagicMock(); f.context=MagicMock(); f.http=MagicMock()
        f.s.request_location.return_value=Fix(19,72,20)
        plan={'question':None,'items':[{'query':'bread','requirement':'bread','packs':1}]}
        item=Product(1,'Bread','400 g','20','card')
        with patch('yuji.voice_flow.reverse',return_value={'query':'Example area, Example city','label':'Example address','city':'Example city'}),patch('yuji.voice_flow.DeliveryLocation') as loc,patch('yuji.voice_flow.Blinkit') as blink,patch('yuji.voice_flow.ask') as ask,patch('yuji.voice_flow.select_product',return_value={'id':1}),patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[('Bread','400 g',1,Decimal('20'))]):
            loc.return_value.current.return_value=None; loc.return_value.set.return_value=('Example area','Example area, Example city'); loc.return_value.header.return_value='Example area'; blink.return_value.search.return_value=[item]; blink.return_value.add.return_value=True
            f.shopping('add bread',plan,add_only=True); loc.return_value.set.assert_called_once_with('Example area, Example city'); ask.assert_not_called(); blink.return_value.add.assert_called_once_with(item); f.context.clear_permissions.assert_called_once(); self.assertEqual(f.outcome,'cart_verified')
    def test_login_no_redundant_confirmation(self):
        from yuji.checkout import login, otp
        page=MagicMock(); page.locator.return_value.is_visible.return_value=True
        page.locator.return_value.count.return_value=4
        with patch('yuji.checkout.getpass',side_effect=['9876543210','1234']),patch('yuji.checkout.expect'),patch('yuji.checkout.input') as confirm,patch('yuji.checkout.note'):
            login(page,confirm=False); otp(page,confirm=False); confirm.assert_not_called()
