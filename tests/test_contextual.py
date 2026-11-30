"""Context transitions and safe edits; no live credentials or purchases."""
from decimal import Decimal
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch
from yuji.voice_flow import VoiceFlow
from yuji.state import Journal
from yuji.contextual import interrupt, edit_decision
from yuji.voice_agent import route
from yuji.voice_io import command
from server import Session, Paused, Cancelled


def plan(name):
    return {'question':None,'items':[{'query':name,'requirement':name,'packs':1}]}

class ContextualTests(TestCase):
    def flow(self):
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:'); f.page=MagicMock(); f.s.closed.is_set.return_value=False
        self.addCleanup(f.close); return f

    def run_as(self,f,text,decision):
        with patch('yuji.voice_flow.route',return_value=decision),patch('yuji.voice_flow.ack',return_value='One moment.'):
            f.run(text)

    def test_public_prompt_switch_does_not_return_as_payment_approval(self):
        s=Session(MagicMock()); s.emit=MagicMock(); s.interrupt_handler=MagicMock(return_value=True)
        def emit(event_type,**fields):
            if event_type=='prompt': s.answers.put((fields['id'],'Track train 12345 instead'))
        s.emit.side_effect=emit
        with self.assertRaises(Paused): s.ask('Total 90 rupees. Proceed?',kind='yesno')
        self.assertEqual(s.next_request,'Track train 12345 instead'); self.assertIsNone(s.pending)

    def test_private_digits_do_not_reach_context_classifier(self):
        s=Session(MagicMock()); s.emit=MagicMock(); s.interrupt_handler=MagicMock(return_value=True)
        s.emit.side_effect=lambda event_type,**f:s.answers.put((f['id'],'one two three four')) if event_type=='prompt' else None
        self.assertEqual(s.ask('Private code',kind='digits',private=True),'one two three four'); s.interrupt_handler.assert_not_called()

    def test_approval_and_choice_are_not_task_switches(self):
        with patch('yuji.contextual.decide') as model:
            self.assertFalse(interrupt('yes','yesno','Total 90','bill')); self.assertFalse(interrupt('no','yesno','Total 90','bill'))
            self.assertFalse(interrupt('option 2','choice','Choose','address')); model.assert_not_called()

    def test_semantic_switch_and_provider_failure(self):
        with patch('yuji.contextual.decide',return_value={'switch':True}):
            self.assertTrue(interrupt('Find a train to Delhi instead','text','Which delivery area?','location'))
        with patch('yuji.contextual.decide',side_effect=TimeoutError):
            self.assertFalse(interrupt('Example locality','text','Which delivery area?','location'))

    def test_pause_is_distinct_from_cancel(self):
        self.assertEqual(command('pause'),'pause'); self.assertEqual(command('stop'),'cancel')
        s=Session(MagicMock()); s.pause_requested.set()
        with self.assertRaises(Paused): s.check()
        s.cancelled.set()
        with self.assertRaises(Cancelled): s.check()

    def test_grocery_plan_survives_railway_and_resume(self):
        f=self.flow(); original={'goal':'Order bread','plan':plan('bread'),'add_only':False}; f.pending_shopping=original; f.awaiting_delivery=True
        f.railway=MagicMock(side_effect=lambda i:f.mark('completed'))
        self.run_as(f,'track train 12345',{'tool':'railway','rail_action':'live','train':'12345'})
        self.assertEqual(f.pending_shopping,original); self.assertEqual(f.service_context['railway']['train'],'12345')
        f.shopping=MagicMock(); self.run_as(f,'continue my order',{'tool':'resume_shopping','delivery_location':'Example locality'})
        f.shopping.assert_called_once_with('Order bread',original['plan'],'Example locality',False)

    def test_cancel_railway_does_not_discard_grocery_plan(self):
        f=self.flow(); f.pending_shopping={'goal':'Order bread','plan':plan('bread')}; f.awaiting_delivery=True
        f.railway=MagicMock(side_effect=Cancelled)
        with self.assertRaises(Cancelled): self.run_as(f,'track train 12345',{'tool':'railway','rail_action':'live','train':'12345'})
        self.assertTrue(f.awaiting_delivery); self.assertIsNotNone(f.pending_shopping); self.assertNotIn('railway',f.paused_services)

    def test_pause_railway_persists_and_resumes(self):
        f=self.flow(); f.railway=MagicMock(side_effect=Paused)
        with self.assertRaises(Paused): self.run_as(f,'train timetable',{'tool':'railway','rail_action':'schedule','train':'12345'})
        self.assertEqual(f.journal.context()[0]['status'],'paused'); self.assertEqual(f.journal.flag('paused_services')['railway']['train'],'12345')
        f.railway=MagicMock(side_effect=lambda i:f.mark('completed')); self.run_as(f,'resume my train search',{'tool':'resume_service','resume_service':'railway'})
        self.assertEqual(f.railway.call_args.args[0]['train'],'12345'); self.assertNotIn('railway',f.paused_services)

    def test_cancel_shopping_keeps_uncertain_mutation_guard(self):
        f=self.flow(); f.shopping=MagicMock(side_effect=Cancelled); f.cart_uncertain=True
        with self.assertRaises(Cancelled): self.run_as(f,'order bread',{'tool':'shopping','shopping_plan':plan('bread')})
        self.assertIsNone(f.pending_shopping); self.assertTrue(f.cart_uncertain)

    def test_append_merges_pending_items_and_does_not_replace(self):
        f=self.flow(); f.pending_shopping={'goal':'order bread','plan':plan('bread'),'add_only':False}; f.shopping=MagicMock()
        self.run_as(f,'add apples too',{'tool':'shopping','shopping_plan':plan('apples'),'append_to_order':True,'add_only':True})
        call=f.shopping.call_args.args; self.assertEqual([x['query'] for x in call[1]['items']],['bread','apples']); self.assertFalse(call[3])

    def test_fresh_unrelated_shopping_does_not_overwrite_pending(self):
        f=self.flow(); f.pending_shopping={'goal':'order bread','plan':plan('bread')}; f.shopping=MagicMock()
        self.run_as(f,'order apples',{'tool':'shopping','shopping_plan':plan('apples')})
        f.shopping.assert_not_called(); self.assertEqual(f.pending_shopping['goal'],'order bread')

    def test_context_reconnect_preserves_service_records(self):
        with tempfile.TemporaryDirectory() as d,patch.dict('os.environ',{'YUJI_STATE_DB':str(Path(d)/'context.sqlite3')}):
            f=VoiceFlow(MagicMock()); f.attach_journal(); f.service_context={'railway':{'train':'12345','rail_action':'live'}}; f.paused_services={'uber':{'tool':'uber','destination':'Airport'}}; f.flags(); f.close()
            g=VoiceFlow(MagicMock()); g.attach_journal(); self.assertEqual(g.service_context['railway']['train'],'12345'); self.assertEqual(g.paused_services['uber']['destination'],'Airport'); g.close()

    def test_model_cart_edit_rejects_unverified_target_or_quantity(self):
        rows=[('Bread','400 g',2,Decimal('50'))]
        for response in ({'id':5,'quantity':0},{'id':0,'quantity':True},{'id':0,'quantity':11}):
            with patch('yuji.contextual.decide',return_value=response): self.assertIsNone(edit_decision('remove bread',rows))
        with patch('yuji.contextual.decide',side_effect=[{'id':0,'quantity':0},{'matches':False}]): self.assertIsNone(edit_decision('remove bread',rows))
        with patch('yuji.contextual.decide',side_effect=[{'id':0,'quantity':1},{'matches':True}]): self.assertEqual(edit_decision('remove one pack of bread',rows),('Bread','400 g',2,1))

    def test_edit_verifies_full_cart_and_reopens_checkout(self):
        f=self.flow(); f.auth_state=MagicMock(return_value='bill'); f.delivery_area=('Area','Area'); f.checkout_pending=True; f.resume_expected=(('Bread','400 g',2),('Juice','1 l',1)); f.finish_cart=MagicMock()
        before=[('Bread','400 g',2,Decimal('50')),('Juice','1 l',1,Decimal('80'))]; after=[('Bread','400 g',1,Decimal('25')),('Juice','1 l',1,Decimal('80'))]
        with patch('yuji.voice_flow.DeliveryLocation') as location,patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',side_effect=[before,after]),patch('yuji.voice_flow.edit_decision',return_value=('Bread','400 g',2,1)),patch('yuji.voice_flow.Blinkit') as browser:
            location.return_value.verified.return_value=True; browser.return_value.quantity.return_value=True
            f.edit_cart('remove one bread')
            self.assertEqual(browser.return_value.quantity.call_args.kwargs,{'expected_current':2}); self.assertEqual(f.resume_expected,(('Bread','400 g',1),('Juice','1 l',1))); self.assertFalse(f.cart_uncertain); f.finish_cart.assert_called_once_with(f.resume_expected)

    def test_edit_uncertain_or_payment_blocks_retry(self):
        f=self.flow(); f.browser=MagicMock(); f.payment_pending=True; f.edit_cart('remove bread'); f.browser.assert_not_called()
        f.payment_pending=False; f.cart_uncertain=True; f.edit_cart('remove bread'); f.browser.assert_not_called()

    def test_route_cart_edit_and_resume_service(self):
        with patch('yuji.voice_agent.decide',return_value={'tool':'cart_edit'}): self.assertEqual(route('remove bread')['tool'],'cart_edit')
        with patch('yuji.voice_agent.decide',return_value={'tool':'resume_service','resume_service':'uber'}): self.assertEqual(route('resume my ride')['resume_service'],'uber')

    def test_pause_before_planning_is_explicitly_resumable(self):
        f=self.flow()
        with patch('yuji.voice_flow.ack',return_value='One moment.'),patch.object(f,'execute',side_effect=Paused):
            with self.assertRaises(Paused): f.run('find trains to Delhi')
        self.assertEqual(f.journal.flag('paused_unrouted'),'find trains to Delhi')
        f.railway=MagicMock(side_effect=lambda i:f.mark('completed'))
        with patch('yuji.voice_flow.ack',return_value='One moment.'),patch('yuji.voice_flow.route',side_effect=[{'tool':'resume_unrouted'},{'tool':'railway','rail_action':'between','destination':'Delhi'}]):
            f.run('continue the last request')
        f.railway.assert_called_once(); self.assertIsNone(f.paused_unrouted)

    def test_explicit_pickup_is_not_replaced_on_resume(self):
        f=self.flow(); f.paused_services={'uber':{'tool':'uber','destination':'Airport','pickup_required':True}}
        with patch('yuji.voice_flow.ask',side_effect=Paused) as ask:
            with self.assertRaises(Paused): self.run_as(f,'resume ride',{'tool':'resume_service','resume_service':'uber'})
            ask.assert_called_once_with('Where should the ride pick you up?')
        self.assertTrue(f.paused_services['uber']['pickup_required'])
