import unittest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace
from yuji.autonomy import exact_place, no_speech, unsupported_script, exact_product, supported_speech_language
from yuji.blinkit import Product, parse_products, query_url_matches
from yuji.voice_flow import VoiceFlow
from yuji.voice_agent import station_options
from yuji.uber import Place

class AutonomyTests(unittest.TestCase):
    def test_location(self):
        rows=['Mumbai Central Mumbai, Maharashtra, India','Mumbai North Central Mumbai, Maharashtra']
        self.assertEqual(exact_place(rows,'deliver it to central Mumbai',str),rows[0])
        self.assertIsNone(exact_place(rows,'Mumbai',str))
    def test_noise_gate(self):
        self.assertTrue(unsupported_script('Продолжение следует...'))
        self.assertFalse(unsupported_script('हाँ भाई'))
        self.assertFalse(supported_speech_language(SimpleNamespace(language='german')))
        self.assertTrue(supported_speech_language(SimpleNamespace(language='hindi')))
        self.assertTrue(no_speech(SimpleNamespace(segments=[{'no_speech_prob':.9,'avg_logprob':-1.2}])))
        self.assertFalse(no_speech(SimpleNamespace(segments=[{'no_speech_prob':.9,'avg_logprob':-0.1}])))
    def test_search_evidence(self):
        self.assertTrue(query_url_matches('https://blinkit.com/s/?q=Lay%27s','Lay’s'))
        self.assertFalse(query_url_matches('https://blinkit.com/s/?q=milk','chips'))
        self.assertFalse(query_url_matches('https://evil.example/s/?q=milk','milk'))
        self.assertEqual(len(parse_products('  - button "Lay’s Magic Masala 50 g ₹20 ADD":')),1)
    def test_exact_product(self):
        a=Product(1,'Amul Gold Milk','500 ml','35','x'); b=Product(2,'Amul Gold Milk','1 ltr','70','y')
        self.assertEqual(exact_product('Amul Gold Milk','Amul Gold Milk',[a,b]),a)
        self.assertIsNone(exact_product('Amul Gold Milk 1 ltr','Amul Gold Milk',[a,b]))
    def test_railway_default_no_question(self):
        f=VoiceFlow(MagicMock()); f.rail=MagicMock(); f.rail.stations.side_effect=lambda q:[{'code':'PGW','name':'Phagwara Jn'}] if q=='Phagwara' else [{'code':'NDLS','name':'New Delhi'},{'code':'DLI','name':'Delhi Jn'}]; f.rail.between.return_value={'trains':[]}; f.previous={'site':'railway'}
        with patch('yuji.voice_flow.ask') as ask, patch('yuji.voice_flow.choose_entity',return_value=0):
            f.railway({'rail_action':'between','origin':'Phagwara','destination':'Delhi'})
            ask.assert_not_called(); self.assertEqual(f.rail.between.call_args.args[:2],('PGW','NDLS'))
    def test_uber_link_without_optional_pickup_confirmation(self):
        f=VoiceFlow(MagicMock()); f.http=MagicMock()
        with patch('yuji.voice_flow.choose_entity',return_value=0),patch('yuji.voice_flow.geocode',return_value=[Place(31.2,75.7,'Station')]),patch('yuji.voice_flow.ask') as ask,patch.dict('os.environ',{'UBER_CLIENT_ID':'demo'}):
            f.uber({'destination':'Station'}); ask.assert_not_called(); f.s.emit.assert_called_once()
    def test_cart_add_does_not_ask_optional_questions(self):
        f=VoiceFlow(MagicMock()); f.page=MagicMock(); f.delivery_area=('Mumbai Central','Mumbai Central')
        item=Product(1,'Lay’s India’s Magic Masala Chips','50 g','20','card')
        plan={'question':None,'items':[{'query':'Lays Magic Masala','requirement':'Lays Magic Masala chips','packs':1}]}
        from decimal import Decimal
        with patch('yuji.voice_flow.DeliveryLocation') as loc, patch('yuji.voice_flow.Blinkit') as blink, patch('yuji.voice_flow.select_product',return_value={'id':1}),patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[(item.name,item.size,1,Decimal('20'))]),patch('yuji.voice_flow.ask') as ask:
            loc.return_value.verified.return_value=True; loc.return_value.header.return_value='Mumbai Central'; blink.return_value.search.return_value=[item]; blink.return_value.add.return_value=True
            f.shopping('add chips',plan,add_only=True)
            ask.assert_not_called(); blink.return_value.add.assert_called_once_with(item); self.assertFalse(f.cart_uncertain); self.assertEqual(f.resume_expected,((item.name,item.size,1),)); self.assertIsNone(f.pending_shopping)
    def test_no_duplicate_when_cart_already_verified(self):
        f=VoiceFlow(MagicMock()); f.page=MagicMock(); f.delivery_area=('Mumbai Central','Mumbai Central')
        item=Product(1,'Lay’s India’s Magic Masala Chips','50 g','20','card'); f.resume_expected=((item.name,item.size,1),)
        plan={'question':None,'items':[{'query':'Lays Magic Masala','requirement':'Lays Magic Masala chips','packs':1}]}
        from decimal import Decimal
        with patch('yuji.voice_flow.DeliveryLocation') as loc, patch('yuji.voice_flow.Blinkit') as blink, patch('yuji.voice_flow.select_product',return_value={'id':1}),patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[(item.name,item.size,1,Decimal('20'))]),patch('yuji.voice_flow.ask') as ask:
            loc.return_value.verified.return_value=True; loc.return_value.header.return_value='Mumbai Central'; blink.return_value.search.return_value=[item]
            f.shopping('add chips',plan,add_only=True); blink.return_value.add.assert_not_called(); ask.assert_not_called()
