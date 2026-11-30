"""Regression coverage for new railway requests versus saved-list pagination."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from yuji.railway import RailRadar
from yuji.state import Journal
from yuji.voice_agent import route
from yuji.voice_flow import VoiceFlow


class RailwayRoutingTests(unittest.TestCase):
    def test_new_tracking_replaces_wrong_pagination_and_preserves_number(self):
        for n in ('14617', '12919', '01234'):
            with patch('yuji.voice_agent.decide', side_effect=[
                {'tool':'railway_more'},
                {'tool':'railway','rail_action':'live','train':'99999'},
            ]) as model:
                result=route('Track the train number '+n, {'has_more_rail':True})
            self.assertEqual((result['tool'], result['rail_action'], result['train']), ('railway','live',n))
            self.assertEqual(model.call_count,2)

    def test_even_confirmed_pagination_cannot_override_numbered_request(self):
        with patch('yuji.voice_agent.decide',return_value={'tool':'railway_more','pagination_confirmed':True}):
            with self.assertRaisesRegex(ValueError,'Unverified railway pagination'):
                route('Track the train number 14617')

    def test_named_train_and_schedule_recovered_semantically(self):
        for text,action,train in [('Where is Malwa Express now?','live','Malwa Express'),('Read the timetable for train number 12919','schedule','12919')]:
            with patch('yuji.voice_agent.decide',side_effect=[{'tool':'railway_more'},{'tool':'railway','rail_action':action,'train':train}]):
                result=route(text)
            self.assertEqual((result['rail_action'],result['train']),(action,train))

    def test_true_pagination_reads_remaining_results(self):
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:'); f.more_rail=['Train A','Train B','Train C','Train D']; f.railway=MagicMock()
        with patch('yuji.voice_flow.ack',return_value='Sure.'),patch('yuji.voice_agent.decide',side_effect=[{'tool':'railway_more'},{'tool':'railway_more','pagination_confirmed':True}]):
            f.run('Tell me the next three trains.')
        self.assertEqual(f.more_rail,['Train D']); f.railway.assert_not_called(); f.s.say.assert_any_call('Train A'); f.close()

    def test_incomplete_number_then_full_number_reaches_fresh_live_endpoint(self):
        calls=[]
        def handler(req):
            calls.append(req.url.path)
            return httpx.Response(200,json={'success':True,'data':{'isLive':True,'currentLocation':{'stationName':'Example Junction','status':'at-station'},'delayMinutes':12}})
        f=VoiceFlow(MagicMock()); f.journal=Journal(':memory:'); f.rail=RailRadar('test',httpx.MockTransport(handler)); f.more_rail=['Stale result']
        with patch('yuji.voice_flow.ack',return_value='Sure.'),patch('yuji.voice_agent.decide',side_effect=[
            {'tool':'railway_more'}, {'tool':'railway','rail_action':'live','train':'146'},
            {'tool':'railway_more'}, {'tool':'railway','rail_action':'live','train':'14617'},
        ]):
            f.run('Track the train number 146.')
            self.assertEqual(calls,[]); self.assertTrue(f.previous['awaiting_train_number']); self.assertEqual(f.journal.context()[0]['status'],'needs_input')
            f.run('Track the train number 14617.')
        self.assertEqual(calls,['/v1/trains/14617/live']); self.assertFalse(f.previous.get('awaiting_train_number')); self.assertEqual(f.journal.context()[0]['status'],'completed')
        f.s.say.assert_any_call('Your train is at Example Junction station. It’s running 12 minutes late.'); self.assertEqual(f.more_rail,[]); f.close()

    def test_number_slot_survives_restart_and_accepts_digits_only(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'YUJI_STATE_DB':str(Path(tmp)/'state.sqlite3')}):
            f=VoiceFlow(MagicMock())
            with patch('yuji.voice_flow.ack',return_value='Sure.'),patch('yuji.voice_agent.decide',return_value={'tool':'railway','rail_action':'live','train':'146'}):
                f.run('Track the train number 146')
            f.close()
            g=VoiceFlow(MagicMock()); g.attach_journal(); g.rail=MagicMock(); g.rail.live.return_value={'isLive':True,'currentLocation':{},'delayMinutes':None}
            with patch('yuji.voice_flow.ack',return_value='Sure.'),patch('yuji.voice_agent.decide') as model:
                g.run('one four six one seven')
            model.assert_not_called(); g.rail.live.assert_called_once_with('14617'); g.close()

    def test_invalid_railway_action_is_rejected(self):
        with patch('yuji.voice_agent.decide',return_value={'tool':'railway','rail_action':'more'}):
            with self.assertRaisesRegex(ValueError,'Invalid railway action'): route('Where is my train?')
