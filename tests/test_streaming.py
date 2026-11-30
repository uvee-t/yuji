import asyncio, base64, json, os, sys, types, unittest
from unittest.mock import patch
from contextlib import asynccontextmanager
from fastapi.testclient import TestClient
import httpx
import server
from yuji.streaming import StreamingTurn, final_text
from yuji.speech import SpeechError
from yuji.tts import stream_pcm, TTSError
from test_voice_socket import FakeFlow
import test_voice_socket


class FakeSocket:
    def __init__(self): self.sent=[]; self.messages=asyncio.Queue(); self.audio=asyncio.Event(); self.closed=False
    async def send(self,raw):
        msg=json.loads(raw); self.sent.append(msg)
        if msg['event']=='audio_input':
            self.audio.set(); self.messages.put_nowait(json.dumps({'event':'transcript.partial','text':'buy wrong item','utterance_idx':0}))
        if msg['event']=='speech_end': self.messages.put_nowait(json.dumps({'event':'transcript.final','utterance_idx':0,'text':'Track train 14617','language':'en-IN'}))
    async def recv(self): return await self.messages.get()


class StreamingSTTTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ,{'SARVAM_API_KEY':'test','SARVAM_STT_LANGUAGE':'unknown'})
    async def test_audio_sent_before_end_and_only_final_returned(self):
        sock=FakeSocket(); calls=[]
        @asynccontextmanager
        async def connect(url,**kwargs):
            calls.append((url,kwargs)); yield sock; sock.closed=True
        with patch('yuji.streaming.connect',connect):
            turn=StreamingTurn(('a',False,'text'),lambda:True)
            self.assertTrue(turn.feed(b'\x01\x00'*3200))
            await asyncio.wait_for(sock.audio.wait(),1)
            self.assertFalse(turn.task.done()); self.assertFalse(turn.end_sent)
            self.assertEqual(await turn.result(),'Track train 14617')
        self.assertTrue(sock.closed)
        self.assertIn('language_code=auto',calls[0][0]); self.assertIn('endpointing=manual',calls[0][0]); self.assertIn('mode=codemix',calls[0][0])
        self.assertEqual(calls[0][1]['additional_headers'],{'api-subscription-key':'test'})
        self.assertEqual([x['event'] for x in sock.sent],['speech_start','audio_input','speech_end'])
        self.assertEqual(base64.b64decode(sock.sent[1]['audio']),b'\x01\x00'*3200)

    @patch.dict(os.environ,{'SARVAM_API_KEY':'test'})
    async def test_abort_closes_socket_and_discards_frames(self):
        sock=FakeSocket()
        @asynccontextmanager
        async def connect(*a,**k):
            try: yield sock
            finally: sock.closed=True
        with patch('yuji.streaming.connect',connect):
            turn=StreamingTurn(('a',False,'text'),lambda:True)
            turn.feed(b'\x01\x00'*3200); await asyncio.wait_for(sock.audio.wait(),1)
            turn.dispose(); await asyncio.gather(turn.task,return_exceptions=True)
            self.assertTrue(sock.closed); self.assertTrue(turn.frames.empty())
            self.assertFalse(turn.feed(b'\x01\x00'))

    async def test_filters(self):
        self.assertEqual(final_text({'text':'noise','language':'de-DE','language_confidence':'0.95'}),'')
        self.assertEqual(final_text({'text':'फगवाड़ा पंजाब','language':'hi-IN'}),'फगवाड़ा पंजाब')
        with self.assertRaises(SpeechError): final_text({'text':None})


class StreamingSocketTests(unittest.TestCase):
    def setUp(self): test_voice_socket.SocketTests.setUp(self)
    def exercise(self,fail=False):
        fake=types.ModuleType('yuji.voice_flow'); fake.VoiceFlow=FakeFlow
        turns=[]; calls=[]
        class Turn:
            def __init__(self,pending,valid): self.pending=pending; self.frames=[]; turns.append(self)
            def feed(self,chunk): self.frames.append(chunk)
            def dispose(self): pass
            async def result(self):
                if fail: raise SpeechError('stream_test_failure')
                return 'track train 14617'
        def transcribe(data,private): calls.append((data,private)); return 'one two three four' if private else 'track train 14617'
        with patch.dict(sys.modules,{'yuji.voice_flow':fake}),patch('server.StreamingTurn',Turn),patch('server.transcribe',transcribe),patch('server.streaming_enabled',return_value=True):
            with TestClient(server.app,base_url='http://localhost:8008').websocket_connect('/voice',headers={'origin':'http://localhost:8008','host':'localhost:8008'}) as ws:
                prompt=ws.receive_json(); token=prompt['id']; ws.send_json({'type':'stream_start','id':token}); ws.send_bytes(b'pcm:'+token.encode()+b'\x01\x00'*320)
                ws.send_bytes(token.encode()+b'full ordinary wav')
                events=[]
                while True:
                    msg=ws.receive_json(); events.append(msg)
                    if msg['type']=='prompt': break
                self.assertTrue(msg['private']); private=msg['id']; self.assertEqual(len(turns),1)
                # Attempted forged stream_start for a private prompt must never open a cloud socket.
                ws.send_json({'type':'stream_start','id':private}); ws.send_bytes(b'pcm:'+private.encode()+b'private audio')
                ws.send_bytes(private.encode()+b'private wav')
                while True:
                    msg=ws.receive_json(); events.append(msg)
                    if msg['type']=='prompt': break
                self.assertEqual(len(turns),1); self.assertEqual(len(turns[0].frames),1)
                self.assertEqual(calls,([(b'full ordinary wav',False)] if fail else [])+[(b'private wav',True)])
                self.assertNotIn('one two three four',str(events)); self.assertIn('Private step complete.',str(events))
    def test_stream_and_private_boundary(self): self.exercise()
    def test_stream_failure_rest_fallback(self): self.exercise(True)


class AudioStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'\x01'; yield b'\x00\x02\x00'


class StreamingTTSTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ,{'SARVAM_API_KEY':'test','YUJI_TTS_PROVIDER':'sarvam','SARVAM_TTS_SAMPLE_RATE':'24000'})
    async def test_pcm_request_and_chunks(self):
        requests=[]; real=httpx.AsyncClient
        def handler(req):
            requests.append(req); return httpx.Response(200,headers={'content-type':'audio/pcm'},stream=AudioStream())
        with patch('yuji.tts.httpx.AsyncClient',side_effect=lambda **kw:real(transport=httpx.MockTransport(handler),**kw)):
            gen=stream_pcm('Hello','hi-IN'); self.assertEqual(await anext(gen),b'\x01'); self.assertEqual(await anext(gen),b'\x00\x02\x00')
            with self.assertRaises(StopAsyncIteration): await anext(gen)
        req=requests[0]; payload=json.loads(req.content)
        self.assertEqual(str(req.url),'https://api.sarvam.ai/text-to-speech/stream')
        self.assertEqual(payload['speaker'],'aparna_hi_kyc'); self.assertEqual(payload['model'],'bulbul:v4-flash'); self.assertEqual(payload['speech_sample_rate'],24000); self.assertEqual(payload['output_audio_codec'],'linear16')

    @patch.dict(os.environ,{'SARVAM_API_KEY':'test','YUJI_TTS_PROVIDER':'sarvam'})
    async def test_http_error_sanitized(self):
        real=httpx.AsyncClient
        with patch('yuji.tts.httpx.AsyncClient',side_effect=lambda **kw:real(transport=httpx.MockTransport(lambda r:httpx.Response(429,json={'secret':'private'})),**kw)):
            with self.assertRaisesRegex(TTSError,'^sarvam_http_429$'): await anext(stream_pcm('Hello'))


class StreamEndpointTests(unittest.TestCase):
    def test_same_origin_and_raw_pcm_headers(self):
        async def audio(*args): yield b'\x01'; yield b'\x00'
        c=TestClient(server.app,base_url='http://localhost:8008')
        payload={'text':'Hello','language':'en-IN'}
        self.assertEqual(c.post('/speech/stream',json=payload,headers={'origin':'https://evil.example'}).status_code,403)
        with patch('server.lock') as lock,patch('server.stream_pcm',audio),patch.dict(os.environ,{'YUJI_STREAM_TTS':'true','SARVAM_TTS_SAMPLE_RATE':'24000'}):
            lock.locked.return_value=True
            r=c.post('/speech/stream',json=payload,headers={'origin':'http://localhost:8008'})
            self.assertEqual(r.status_code,200); self.assertEqual(r.content,b'\x01\x00'); self.assertEqual(r.headers['X-Yuji-Sample-Rate'],'24000'); self.assertEqual(r.headers['content-type'],'audio/pcm')

class RetryTokenTests(unittest.TestCase):
    def setUp(self): test_voice_socket.SocketTests.setUp(self)
    def test_retry_same_token_after_language_change(self):
        class Flow:
            def __init__(self,s): self.s=s; s.preference_handler=lambda mode:setattr(s,'language_mode',mode)
            def run(self,text): self.s.say('Task received.')
            def close(self): pass
        module=types.ModuleType('yuji.voice_flow'); module.VoiceFlow=Flow
        with patch.dict(sys.modules,{'yuji.voice_flow':module}),patch('server.transcribe',side_effect=['Hindi mein baat karo','test railway']):
            with TestClient(server.app,base_url='http://localhost:8008').websocket_connect('/voice',headers={'origin':'http://localhost:8008','host':'localhost:8008'}) as ws:
                first=ws.receive_json(); token=first['id']; ws.send_bytes(token.encode()+b'audio')
                while True:
                    e=ws.receive_json()
                    if e['type']=='retry': break
                self.assertEqual(e['id'],token); ws.send_bytes(token.encode()+b'audio2')
                # Final output is localized if known, but the worker must receive the second reply.
                for _ in range(8):
                    e=ws.receive_json()
                    if e['type']=='prompt': break
                self.assertEqual(e['type'],'prompt'); self.assertNotEqual(e['id'],token)
