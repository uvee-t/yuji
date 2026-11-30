import os, tempfile, unittest, json
from pathlib import Path
from unittest.mock import MagicMock, patch
from yuji.state import Journal
from yuji.voice_agent import route
from yuji.voice_flow import VoiceFlow
from yuji.blinkit import Product
from yuji.agent import select_product

class GenericTests(unittest.TestCase):
    def test_registry_and_multiple_unrelated_products(self):
        for query in ('oat milk','whole wheat bread','orange juice','washing powder'):
            obj={'tool':'shopping','shopping_items':[{'query':query,'requirement':query,'packs':1,'alternatives':['alternate '+query]}]}
            with patch('yuji.voice_agent.decide',return_value=obj) as model:
                result=route('add '+query); self.assertEqual(result['shopping_plan']['items'][0]['query'],query); model.assert_called_once()
        with patch('yuji.voice_agent.decide',return_value={'tool':'arbitrary_shell'}):
            with self.assertRaises(ValueError): route('anything')
    def test_checkout_is_model_decision(self):
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:'); f.cart_command=MagicMock()
        with patch('yuji.voice_flow.ack',return_value='Let me look at your cart.'),patch('yuji.voice_flow.route',return_value={'tool':'checkout','site':'blinkit'}) as model:
            f.run('Please check out with the items I already added.'); f.cart_command.assert_called_once_with('checkout'); model.assert_called_once()
        self.assertEqual(f.journal.context()[0]['plan']['tool'],'checkout'); f.close()
    def test_ack_before_planning_and_history(self):
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:'); i=f.journal.start('find train 12919'); f.journal.event(i,'verified_result',{'summary':'historical result'}); f.journal.update(i,status='completed')
        def planner(text,ctx):
            f.s.say.assert_called_once_with('I can check that.'); self.assertEqual(ctx['history'][0]['id'],i); return {'tool':'history','site':'history'}
        with patch('yuji.voice_flow.ack',return_value='I can check that.'),patch('yuji.voice_flow.route',side_effect=planner),patch('yuji.voice_flow.history_answer',return_value='Historical result, not live.'):
            f.run('what was that train update?')
        self.assertEqual(f.journal.context()[0]['status'],'completed'); f.close()
    def test_journal_restart_and_private_data(self):
        with tempfile.TemporaryDirectory() as d:
            p=str(Path(d)/'state.db'); j=Journal(p); i=j.start('order bread'); j.event(i,'decision',{'product':'bread','otp':'1234','url':'upi://pay?secret=abc'}); j.flag('cart_uncertain',True); j.close()
            j=Journal(p); self.assertEqual(j.context()[0]['status'],'interrupted'); self.assertTrue(j.flag('cart_uncertain')); self.assertNotIn('1234',json.dumps(j.context())); self.assertNotIn('upi://',json.dumps(j.context())); j.close()
    def test_invalid_plan_retried_once(self):
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:')
        with patch('yuji.voice_flow.ack',return_value=''),patch('yuji.voice_flow.route',side_effect=[ValueError('bad'),{'tool':'clarify','site':'clarify','question':'Which city?'}]) as model:
            f.run('unclear'); self.assertEqual(model.call_count,2)
        self.assertEqual(f.journal.context()[0]['status'],'needs_input'); f.close()
    def test_product_verifier_rejects_wrong_constraint(self):
        p=Product(1,'Plain salted crackers','100 g','20','card'); c=MagicMock(); c.chat.completions.create.return_value.choices[0].message.content='{"id":1,"reason":"matches"}'
        with patch.dict(os.environ,{'GROQ_MODEL':'mock','GROQ_API_KEY':'mock'}),patch('yuji.agent.cloud',return_value=c),patch('yuji.intelligence.decide',return_value={'matches':False,'reason':'not sugar-free'}):
            self.assertIsNone(select_product('sugar-free crackers',[p])['id'])
    def test_resume_pending_location_with_model(self):
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:'); f.awaiting_delivery=True; plan={'items':[{'query':'bread','requirement':'bread','packs':1}],'question':None}; f.pending_shopping={'site':'blinkit','goal':'Add bread','plan':plan,'add_only':True}; f.shopping=MagicMock()
        with patch('yuji.voice_flow.ack',return_value=''),patch('yuji.voice_flow.route',return_value={'tool':'shopping','site':'blinkit','delivery_location':'Pune'}): f.run('Pune')
        f.shopping.assert_called_once_with('Add bread',plan,'Pune',True); f.close()
    def test_mutation_flag_survives_restart(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'YUJI_STATE_DB':str(Path(d)/'state.db')}):
            f=VoiceFlow(MagicMock()); f.attach_journal(); f.payment_pending=True; f.flags(); f.close()
            g=VoiceFlow(MagicMock()); g.attach_journal(); self.assertTrue(g.payment_pending); g.browser=MagicMock(); g.cart_command('checkout'); g.browser.assert_not_called(); g.close()
    def test_no_brand_special_cases_in_runtime(self):
        root=Path(__file__).resolve().parents[1]/'yuji'; text=' '.join(p.read_text().casefold() for p in root.glob('*.py'))
        for name in ('magic masala','lays_plan','repair_grocery','eligible_products','new delhi'): self.assertNotIn(name,text)
