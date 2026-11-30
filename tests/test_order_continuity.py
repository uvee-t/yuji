"""Regression coverage for a location answer interrupting an original order."""
from decimal import Decimal
from unittest import TestCase
from unittest.mock import MagicMock, patch
from yuji.voice_flow import VoiceFlow
from yuji.state import Journal
from yuji.blinkit import Product
from yuji.location import DeliveryLocation
from yuji.checkout import OTP_SELECTOR

class ContinuityTests(TestCase):
    def flow(self):
        f=VoiceFlow(MagicMock()); f.page=MagicMock(); f.journal=Journal(':memory:'); f.s.request_location.return_value=None
        self.addCleanup(f.close); return f
    def plan(self):
        return {'question':None,'items':[{'query':'milk','requirement':'one litre milk','packs':1}]}
    def test_original_order_survives_location_answer_and_continues_to_checkout(self):
        f=self.flow(); plan=self.plan(); item=Product(1,'Milk','1 ltr','60','card'); events=[]
        def answer(prompt):
            self.assertTrue(f.awaiting_delivery); self.assertEqual(f.journal.flag('pending_shopping')['plan'],plan)
            events.append('location reply'); return 'Example locality'
        f.finish_cart=MagicMock(side_effect=lambda expected:events.append('checkout'))
        with patch('yuji.voice_flow.DeliveryLocation') as location,patch('yuji.voice_flow.Blinkit') as browser,patch('yuji.voice_flow.ask',side_effect=answer) as ask,patch('yuji.voice_flow.select_product',return_value={'id':1}),patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[(item.name,item.size,1,Decimal('60'))]),patch('yuji.voice_flow.shopping_plan') as replan:
            location.return_value.current.return_value=None; location.return_value.set.side_effect=lambda q:(events.append('location set') or ('Example locality',q)); location.return_value.header.return_value='Example locality'; browser.return_value.search.side_effect=lambda q:(events.append(q) or [item]); browser.return_value.add.side_effect=lambda p:(events.append('add') or True)
            f.shopping('order one litre milk',plan)
            self.assertEqual(events,['location reply','location set','milk','add','checkout']); ask.assert_called_once(); replan.assert_not_called(); self.assertFalse(f.awaiting_delivery); self.assertIsNone(f.pending_shopping)
    def test_failed_location_keeps_original_plan_and_resume_does_not_replan(self):
        f=self.flow(); plan=self.plan()
        with patch('yuji.voice_flow.DeliveryLocation') as loc,patch('yuji.voice_flow.ask',return_value='Example locality'),patch('yuji.voice_flow.Blinkit'):
            loc.return_value.current.return_value=None; loc.return_value.set.side_effect=ValueError('failed')
            with self.assertRaises(ValueError): f.shopping('order one litre milk',plan)
        self.assertTrue(f.awaiting_delivery); self.assertEqual(f.journal.flag('pending_shopping')['plan'],plan)
        f.shopping=MagicMock()
        with patch('yuji.voice_flow.ack',return_value='One moment.'),patch('yuji.voice_flow.route',return_value={'tool':'location','delivery_location':'Other locality'}): f.run('Other locality')
        f.shopping.assert_called_once_with('order one litre milk',plan,'Other locality',False)
    def test_resume_ignores_accidental_replacement_plan(self):
        f=self.flow(); plan=self.plan(); f.awaiting_delivery=True; f.pending_shopping={'goal':'order milk','plan':plan,'add_only':False}; f.shopping=MagicMock()
        with patch('yuji.voice_flow.ack',return_value='One moment.'),patch('yuji.voice_flow.route',return_value={'tool':'shopping','delivery_location':'Locality','shopping_plan':{'items':[]},'add_only':True}): f.run('Locality')
        f.shopping.assert_called_once_with('order milk',plan,'Locality',False)
    def test_ack_fallback_is_before_planning(self):
        f=self.flow()
        def route(*args):
            f.s.say.assert_called_once_with('I’m on it. Please give me a moment.'); return {'tool':'clarify','question':'Which product?'}
        with patch('yuji.voice_flow.ack',side_effect=TimeoutError),patch('yuji.voice_flow.route',side_effect=route): f.run('order something')
    def test_unique_saved_address_in_verified_area(self):
        f=self.flow(); f.delivery_area=('Example locality','Example locality'); a=('Home','123 Example locality, City'); b=('Office','123 Different locality, City')
        with patch.object(f,'pick') as pick:
            self.assertEqual(f.select_delivery_address([a,b]),a); pick.assert_not_called()
    def test_checkout_login_address_and_one_approval(self):
        f=self.flow(); expected=[('Milk','1 ltr',1)]; p=f.page; steps=[]; phase={'v':'login'}
        address='House A, Example locality'; rows=[('Home',address)]; bill={'Items total':Decimal('60'),'Delivery charge':Decimal('0'),'Handling charge':Decimal('0'),'Grand total':Decimal('60')}
        def exact(page,label):
            x=MagicMock(); x.is_visible.return_value=(label=={'login':'Login to Proceed','otp':'OTP Verification','address':'Proceed','bill':'Proceed To Pay'}[phase['v']]); return x
        def login(*args,**kw): self.assertFalse(kw['confirm']); steps.append('phone'); phase['v']='otp'
        p.locator.return_value.count.side_effect=lambda: 4 if phase['v']=='otp' else 0
        def otp(*args,**kw): self.assertFalse(kw['confirm']); steps.append('otp'); phase['v']='address'
        def click(*args): steps.append('address'); phase['v']='bill'
        def approve(text): steps.append('approval'); self.assertIn('60 rupees',text); self.assertIn(address,text); return True
        f.yes=MagicMock(side_effect=approve); p.locator.return_value.inner_text.return_value=f'Delivering to Home, {address}\nProceed To Pay'
        with patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[('Milk','1 ltr',1,Decimal('60'))]),patch('yuji.voice_flow.exact',side_effect=exact),patch('yuji.voice_flow.Checkout') as checkout,patch('yuji.voice_flow.login',side_effect=login),patch('yuji.voice_flow.otp',side_effect=otp),patch('yuji.voice_flow.expect'),patch('yuji.payment.saved_addresses',return_value=rows),patch('yuji.voice_flow.unique_click',side_effect=click),patch.dict('os.environ',{'YUJI_ENABLE_PAYMENT':'false'}):
            checkout.return_value.bill.return_value=bill; f.finish_cart(expected)
        self.assertEqual(steps,['phone','otp','address','approval']); f.yes.assert_called_once(); self.assertEqual(f.outcome,'cart_verified')
    def test_noninteractive_location_failure_does_not_ask_again(self):
        loc=DeliveryLocation(MagicMock(),MagicMock(),MagicMock(),MagicMock(),MagicMock()); loc.open=MagicMock(); loc.field=MagicMock(); loc.field.return_value.count.return_value=1; loc.wait=MagicMock(return_value=None); loc.allow_reprompt=False; loc.replan=MagicMock(return_value=['Area city','Area landmark'])
        with self.assertRaises(ValueError): loc.set('Area')
        loc.ask.assert_not_called(); self.assertEqual(loc.field.return_value.fill.call_count,6)
