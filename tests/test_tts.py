import base64
import io
import os
import unittest
import wave
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import server
from yuji.tts import synthesize, TTSError


def sample():
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b'\x00\x00'*240)
    return buf.getvalue()


class TTSTests(unittest.TestCase):
    def response(self, data, status=200):
        return httpx.Response(status,json=data,request=httpx.Request('POST','https://api.sarvam.ai/text-to-speech'))

    @patch.dict(os.environ, {'SARVAM_API_KEY':'test','YUJI_TTS_PROVIDER':'sarvam','SARVAM_TTS_SPEAKER':'aparna_hi_kyc','SARVAM_TTS_MODEL':'bulbul:v4-flash','SARVAM_TTS_PACE':'1','SARVAM_TTS_SAMPLE_RATE':'24000'})
    def test_exact_requested_voice(self):
        audio=sample()
        with patch('yuji.tts.tts_client') as client:
            client.return_value.post.return_value=self.response({'audios':[base64.b64encode(audio).decode()]})
            for lang,text in [('en-IN','Your order is ready.'),('hi-IN','आपका order तैयार है।')]:
                self.assertEqual(synthesize(text,lang),audio)
                client.return_value.post.assert_called_with('https://api.sarvam.ai/text-to-speech',headers={'api-subscription-key':'test'},json={'text':text,'language_code':lang,'model':'bulbul:v4-flash','speaker':'aparna_hi_kyc','pace':1.0,'speech_sample_rate':24000,'output_audio_codec':'wav','enable_preprocessing':True})

    @patch.dict(os.environ, {'SARVAM_API_KEY':'test','YUJI_TTS_PROVIDER':'sarvam'})
    def test_invalid_response_and_sanitized_http_error(self):
        with patch('yuji.tts.tts_client') as client:
            client.return_value.post.return_value=self.response({'audios':['bm90IGF1ZGlv']})
            with self.assertRaisesRegex(TTSError,'^invalid_audio_response$'): synthesize('Hello')
            client.return_value.post.return_value=self.response({'message':'secret response'},429)
            with self.assertRaisesRegex(TTSError,'^sarvam_http_429$'): synthesize('Hello')
            client.return_value.post.side_effect=httpx.ReadTimeout('private text')
            with self.assertRaisesRegex(TTSError,'^sarvam_timeout$'): synthesize('Hello')

    @patch.dict(os.environ, {'SARVAM_API_KEY':'','YUJI_TTS_PROVIDER':'sarvam'})
    def test_missing_key_no_upload(self):
        with patch('yuji.tts.tts_client') as client:
            with self.assertRaisesRegex(TTSError,'missing_sarvam_key'): synthesize('Hello')
            client.assert_not_called()

    @patch.dict(os.environ, {'SARVAM_API_KEY':'test','YUJI_TTS_PROVIDER':'browser'})
    def test_browser_only_no_upload(self):
        with patch('yuji.tts.tts_client') as client:
            with self.assertRaisesRegex(TTSError,'disabled'): synthesize('Hello')
            client.assert_not_called()

    def test_endpoint_only_same_origin_active_session(self):
        client=TestClient(server.app,base_url='http://localhost:8008')
        with patch('server.synthesize',return_value=sample()) as synth:
            payload={'text':'Hello','language':'en-IN'}
            self.assertEqual(client.post('/speech',json=payload,headers={'origin':'http://localhost:8008'}).status_code,403)
            with patch('server.lock') as lock:
                lock.locked.return_value=True
                self.assertEqual(client.post('/speech',json=payload,headers={'origin':'https://evil.example'}).status_code,403)
                self.assertEqual(client.post('/speech',json=payload).status_code,403)
                synth.assert_not_called()
                r=client.post('/speech',json=payload,headers={'origin':'http://localhost:8008'})
                self.assertEqual(r.status_code,200); self.assertEqual(r.content,sample()); self.assertEqual(r.headers['cache-control'],'no-store'); self.assertEqual(r.headers['content-type'],'audio/wav')
                synth.assert_called_once_with('Hello','en-IN')
                self.assertEqual(client.post('/speech',json={'text':'x'*2501},headers={'origin':'http://localhost:8008'}).status_code,422)
                synth.side_effect=TTSError('sarvam_timeout')
                r=client.post('/speech',json=payload,headers={'origin':'http://localhost:8008'})
                self.assertEqual(r.status_code,503); self.assertEqual(r.content,b'')
