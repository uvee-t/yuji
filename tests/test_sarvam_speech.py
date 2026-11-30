import io, os, wave, unittest
from unittest.mock import patch, MagicMock
import httpx
from yuji.speech import transcribe, SpeechError, sarvam_transcribe
from yuji.voice_agent import route


def wav(quiet=False):
    b=io.BytesIO()
    with wave.open(b,'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((b'\0\0' if quiet else b'\x00\x04\x00\xfc')*3200)
    return b.getvalue()

class SarvamTests(unittest.TestCase):
    def response(self,body,status=200):
        return httpx.Response(status,json=body,request=httpx.Request('POST','https://api.sarvam.ai/speech-to-text'))
    @patch.dict(os.environ,{'SARVAM_API_KEY':'test-key','YUJI_STT_FALLBACK':'false','SARVAM_STT_MODEL':'saaras:v4','SARVAM_STT_LANGUAGE':'unknown'})
    def test_primary_codemix_and_native_script(self):
        with patch('yuji.speech.sarvam_client') as client,patch('yuji.speech.cloud') as groq:
            client.return_value.post.return_value=self.response({'transcript':'एक litre दूध','language_code':'hi-IN','language_probability':.92})
            self.assertEqual(transcribe(wav()),'एक litre दूध')
            args,kw=client.return_value.post.call_args
            self.assertEqual(args[0],'https://api.sarvam.ai/speech-to-text')
            self.assertEqual(kw['data'],{'model':'saaras:v4','mode':'codemix','language_code':'unknown'})
            self.assertEqual(kw['files']['file'][2],'audio/wav'); groq.assert_not_called()
    def test_quiet_capture_never_uploads(self):
        with patch('yuji.speech.sarvam_transcribe') as stt:
            self.assertEqual(transcribe(wav(True)),''); stt.assert_not_called()
    @patch.dict(os.environ,{'SARVAM_API_KEY':'test-key','YUJI_STT_FALLBACK':'false'})
    def test_empty_is_not_failure_or_fallback(self):
        with patch('yuji.speech.sarvam_client') as client,patch('yuji.speech.groq_transcribe') as fallback:
            client.return_value.post.return_value=self.response({'transcript':'','language_code':'hi-IN'})
            self.assertEqual(transcribe(wav()),''); fallback.assert_not_called()
    @patch.dict(os.environ,{'SARVAM_API_KEY':'test-key','YUJI_STT_FALLBACK':'false'})
    def test_http_failure_has_safe_reason(self):
        with patch('yuji.speech.sarvam_client') as client,patch('yuji.speech.groq_transcribe') as fallback:
            client.return_value.post.return_value=self.response({'message':'private payload'},429)
            with self.assertRaisesRegex(SpeechError,'^sarvam_http_429$'): transcribe(wav())
            fallback.assert_not_called()
    @patch.dict(os.environ,{'SARVAM_API_KEY':'test-key','YUJI_STT_FALLBACK':'true'})
    def test_opt_in_fallback_once(self):
        with patch('yuji.speech.sarvam_client') as client,patch('yuji.speech.groq_transcribe',return_value='hello') as fallback:
            client.return_value.post.side_effect=httpx.ReadTimeout('hidden payload')
            self.assertEqual(transcribe(wav()),'hello'); fallback.assert_called_once()
    @patch.dict(os.environ,{'SARVAM_API_KEY':'','YUJI_STT_FALLBACK':'false'})
    def test_missing_key(self):
        with self.assertRaisesRegex(SpeechError,'missing_sarvam_key'): transcribe(wav())
    def test_private_and_control_never_use_new_provider(self):
        with patch('yuji.speech.sarvam_transcribe') as stt,patch('yuji.speech.groq_transcribe') as fallback,patch('yuji.speech.local_model',side_effect=RuntimeError('no model')):
            for private,control in [(True,False),(False,True)]:
                with self.assertRaises(Exception): transcribe(wav(),private,control)
            stt.assert_not_called(); fallback.assert_not_called()
    def test_pending_location_does_not_enter_cart_router(self):
        with patch('yuji.voice_agent.decide',return_value={'kind':'locality','delivery_location':'Phagwara Punjab'}) as model:
            result=route('فگوارہ پنجاب',{'awaiting_delivery':True,'pending_shopping':{'goal':'order milk'}})
            self.assertEqual(result['tool'],'resume_shopping'); self.assertEqual(result['delivery_location'],'Phagwara Punjab'); model.assert_called_once()
    def test_clarification_reconsidered_into_shopping_plan(self):
        with patch('yuji.voice_agent.decide',side_effect=[{'tool':'clarify','question':'Where to deliver?'},{'tool':'shopping','shopping_items':[{'query':'milk','requirement':'one litre milk','packs':1}]}]) as model:
            result=route('order one litre milk'); self.assertEqual(result['tool'],'shopping'); self.assertEqual(result['shopping_plan']['items'][0]['query'],'milk'); self.assertEqual(model.call_count,2)
