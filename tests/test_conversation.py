"""v0.9: persistent preferences, safe language changes and fact preservation."""
import asyncio
import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

from server import Session
from yuji.conversation import MODES, ONBOARD, preference, fallback_ack, render
from yuji.friendly import live_summary
from yuji.intelligence import Acknowledgement, ack
from yuji.state import Journal
from yuji.voice_agent import route
from yuji.voice_flow import VoiceFlow
from yuji.voice_io import normalize


class ConversationTests(TestCase):
    def flow(self):
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:'); self.addCleanup(f.close); return f

    def test_language_commands_never_match_task_substrings(self):
        for text,mode in [('Hinglish mein baat karo','hinglish'),('हिंदी में बात करो','hi-IN'),('Please speak in English','en-IN'),('switch to auto','auto'),('I prefer speaking in Hinglish','hinglish')]:
            self.assertEqual(preference(text),mode,text)
        for task in ('Order Hindi books','Find an English speaking driver','Track train 14617','milk','Hindi English school'):
            self.assertIsNone(preference(task),task)
        self.assertEqual(preference('Hindi',onboarding=True),'hi-IN')
        self.assertIsNone(preference('Hindi'))

    def test_preference_survives_restart_and_onboarding_not_repeated(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'YUJI_STATE_DB':str(Path(tmp)/'state.db')}):
            f=VoiceFlow(MagicMock()); f.s.ask.return_value='Hinglish mein baat karo'
            self.assertIsNone(f.onboard()); f.s.ask.assert_called_once_with(ONBOARD)
            self.assertEqual(f.journal.flag('voice_language'),'hinglish'); f.close()
            g=VoiceFlow(MagicMock()); self.assertIsNone(g.onboard()); g.s.ask.assert_not_called()
            self.assertEqual(g.language_mode,'hinglish'); self.assertEqual(g.preferred_language,'hinglish'); g.close()

    def test_first_task_is_forwarded_not_lost_during_onboarding(self):
        f=self.flow(); f.s.ask.return_value='Track train number 14617'
        self.assertEqual(f.onboard(),'Track train number 14617')
        self.assertEqual(f.journal.flag('voice_language'),'auto')
        self.assertEqual(f.journal.context(),[])

    def test_language_change_preserves_pending_cart_and_location(self):
        f=self.flow(); f.pending_shopping={'goal':'order milk','plan':{'items':[{'query':'milk'}]}}; f.awaiting_delivery=True; f.checkout_pending=True; f.resume_expected=(('Milk','1 ltr',1),); f.flags()
        with patch('yuji.voice_flow.route') as router,patch('yuji.voice_flow.ack') as acknowledgement:
            f.run('Hindi mein baat karo'); router.assert_not_called(); acknowledgement.assert_not_called()
        self.assertEqual(f.language_mode,'hi-IN'); self.assertTrue(f.awaiting_delivery); self.assertTrue(f.checkout_pending)
        self.assertEqual(f.pending_shopping['goal'],'order milk'); self.assertEqual(f.resume_expected,(('Milk','1 ltr',1),)); self.assertEqual(f.journal.context(),[])

    def test_auto_adapts_and_explicit_preference_is_stable(self):
        f=self.flow()
        with patch('yuji.voice_flow.ack',return_value=Acknowledgement('Train check karti hoon.','hinglish')),patch('yuji.voice_flow.route',return_value={'tool':'clarify','language':'hinglish','question':'Kaunsi train?'}) as router:
            f.run('Meri train kahan hai?'); self.assertEqual(f.language_mode,'hinglish'); self.assertEqual(router.call_args.args[1]['preferred_language'],'auto')
        f.set_preference('hi-IN')
        with patch('yuji.voice_flow.ack',return_value=Acknowledgement('Checking.','en-IN')),patch('yuji.voice_flow.route',return_value={'tool':'clarify','language':'en-IN','question':'Which train?'}):
            f.run('Track a train')
        self.assertEqual(f.language_mode,'hi-IN'); self.assertEqual(f.journal.flag('voice_language'),'hi-IN'); f.s.say.assert_any_call(fallback_ack('hi-IN'))

    def test_railway_between_safe_shopping_checkpoints(self):
        f=self.flow(); plan={'question':None,'items':[{'query':'milk','requirement':'one litre milk','packs':1}]}; f.pending_shopping={'goal':'order milk','plan':plan,'add_only':False}; f.awaiting_delivery=True; f.railway=MagicMock(); f.shopping=MagicMock(); f.flags()
        with patch('yuji.voice_flow.ack',return_value=Acknowledgement('Ek pal.','hinglish')),patch('yuji.voice_flow.route',side_effect=[{'tool':'railway','rail_action':'live','train':'14617','language':'hinglish'},{'tool':'resume_shopping','delivery_location':'Example locality'}]):
            f.run('Track train 14617'); f.railway.assert_called_once(); f.shopping.assert_not_called(); self.assertEqual(f.journal.flag('pending_shopping')['plan'],plan)
            f.run('Continue my order in Example locality'); f.shopping.assert_called_once_with('order milk',plan,'Example locality',False)

    def test_router_accepts_and_validates_settings_only_tool(self):
        with patch('yuji.voice_agent.decide',return_value={'tool':'language_preference','preference':'hinglish'}): self.assertEqual(route('Can we talk in mixed Hindi and English?')['preference'],'hinglish')
        with patch('yuji.voice_agent.decide',return_value={'tool':'language_preference','preference':'invalid'}):
            with self.assertRaises(ValueError): route('Change language')

    def test_ack_model_is_separate_bounded_and_low_effort(self):
        client=MagicMock(); client.with_options.return_value=client; client.chat.completions.create.return_value.choices[0].message.content=json.dumps({'speech':'Let me check your train.','language':'en-IN'})
        with patch('yuji.intelligence.cloud',return_value=client),patch.dict('os.environ',{'GROQ_MODEL':'existing-reasoning-model','GROQ_ACK_MODEL':''}):
            reply=ack('Track train 14617',{'preferred_language':'auto'}); self.assertEqual(reply.language,'en-IN')
        client.with_options.assert_called_once_with(timeout=1.5,max_retries=0)
        args=client.chat.completions.create.call_args.kwargs; self.assertEqual(args['model'],'openai/gpt-oss-20b'); self.assertEqual(args['extra_body'],{'reasoning_effort':'low'}); self.assertEqual(args['max_completion_tokens'],256)

    def test_payment_confirmation_preserves_every_dynamic_fact(self):
        text='Your order is 2 of Amul Milk, 1 ltr; 1 of Bread, 400 g. Delivering to Home, Flat 12, Example Rd.\nMumbai 400001. The total including charges is 145.50 rupees. Shall I get the payment ready?'
        for mode in ('hi-IN','hinglish'):
            t=render(text,mode); self.assertNotEqual(t,text)
            for fact in ('2 of Amul Milk, 1 ltr; 1 of Bread, 400 g','Delivering to Home, Flat 12, Example Rd.\nMumbai 400001','145.50'): self.assertIn(fact,t)
            payee=render('Payment request shows payee Example Merchant and 145.50 rupees. Verify both in your trusted UPI app. Never speak your PIN.',mode)
            self.assertIn('Example Merchant',payee); self.assertIn('145.50',payee); self.assertIn('PIN',payee)
        self.assertEqual(normalize('हाँ जी','yesno'),'yes'); self.assertEqual(normalize('haan ji','yesno'),'yes')
        for text in ('haan but wait','nahi','हाँ नहीं','Hinglish mein baat karo','no'):
            self.assertEqual(normalize(text,'yesno'),'no')

    def test_private_prompts_do_not_require_hindi_digits(self):
        for mode in ('hi-IN','hinglish'):
            for prompt in ('Your 10-digit mobile number (say digits individually, or say cancel): ','Enter the 4-digit OTP (say digits individually, or say cancel): '):
                out=render(prompt,mode,private=True); self.assertNotEqual(out,prompt); self.assertTrue('English' in out or 'अंग्रेज़ी' in out); self.assertIn('cancel',out)

    def test_live_summary_keeps_estimate_and_signed_delay(self):
        data={'isLive':False,'currentLocation':{'stationName':'Example Junction','status':'departed'},'delayMinutes':-12,'nextHalt':{'stationName':'Next Station'}}
        for mode in ('hi-IN','hinglish'):
            out=live_summary(data,mode); self.assertIn('Example Junction',out); self.assertIn('Next Station',out); self.assertIn('12',out)
            self.assertTrue('लाइव अपडेट नहीं' in out or 'live update nahi' in out)
            self.assertTrue('पहले' in out or 'early' in out)

    def test_prompt_language_switch_requires_a_fresh_approval(self):
        s=Session(MagicMock()); s.emit=MagicMock(); s.preference_handler=lambda mode:setattr(s,'language_mode',mode)
        token='a'*32; s.answers.put((token,'Hinglish mein baat karo')); s.answers.put((token,'no'))
        prompt='Your order is 1 of Milk, 1 ltr. Delivering to Home, Example Road. The total including charges is 60 rupees. Shall I get the payment ready?'
        with patch('server.uuid.uuid4',return_value=MagicMock(hex=token)):
            self.assertEqual(s.ask(prompt,kind='yesno'),'no')
        calls=s.emit.call_args_list; self.assertEqual([c.args[0] for c in calls],['prompt','retry']); self.assertEqual(calls[1].kwargs['id'],token); self.assertIn('60 rupees',calls[1].kwargs['text']); self.assertIn('Haan ya nahi',calls[1].kwargs['text'])

    def test_websocket_event_has_language_at_emission_not_playback(self):
        s=Session(MagicMock()); s.language_mode='hinglish'; s.say('Payment link ready. Payment is not yet confirmed.')
        payload=s.loop.call_soon_threadsafe.call_args.args[1]; self.assertEqual(payload['language'],'hi-IN'); self.assertIn('confirm nahi',payload['text'])

    def test_slow_ack_cannot_hold_up_routing_or_speak_late(self):
        import threading, time
        f=self.flow(); gate=threading.Event()
        def slow(*args):
            gate.wait(5); return 'Late acknowledgement.'
        try:
            start=time.monotonic()
            with patch('yuji.voice_flow.ack',side_effect=slow),patch('yuji.voice_flow.route',return_value={'tool':'clarify','question':'Which train?'}) as router:
                f.run('Track a train'); router.assert_called_once()
            self.assertLess(time.monotonic()-start,3.0); f.s.say.assert_any_call(fallback_ack('en-IN'))
        finally: gate.set()
        f.ack_future.result(timeout=2); self.assertNotIn('Late acknowledgement.',[c.args[0] for c in f.s.say.call_args_list])


class OnboardingSocketTests(TestCase):
    def test_voice_onboarding_actual_session_and_reconnect(self):
        import time
        from fastapi.testclient import TestClient
        import server
        def wait_lock():
            deadline=time.monotonic()+2
            while server.lock.locked() and time.monotonic()<deadline: time.sleep(.02)
            self.assertFalse(server.lock.locked())
        def prompt(ws):
            while True:
                event=ws.receive_json()
                if event['type']=='prompt': return event
        wait_lock()
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'YUJI_STATE_DB':str(Path(tmp)/'state.db')}),patch('server.transcribe',return_value='Hinglish mein baat karo'):
            client=TestClient(server.app,base_url='http://localhost:8008'); headers={'origin':'http://localhost:8008','host':'localhost:8008'}
            with client.websocket_connect('/voice',headers=headers) as ws:
                first=prompt(ws); self.assertEqual(first['text'],ONBOARD)
                ws.send_bytes(first['id'].encode()+b'mock audio'); second=prompt(ws)
                self.assertEqual(second['language'],'hi-IN'); self.assertIn('Bataiye',second['text'])
            wait_lock()
            with client.websocket_connect('/voice',headers=headers) as ws:
                first=prompt(ws); self.assertNotEqual(first['text'],ONBOARD); self.assertEqual(first['language'],'hi-IN'); self.assertIn('Bataiye',first['text'])
            wait_lock()
